#!/usr/bin/env python3
"""
Implementação de referência da API · Saldos dos programas (v2)

Serve para o dev ver, rodando, como cada endpoint usa as consultas do pacote.
Não é para produção: portar a lógica para a stack do admin (as regras estão em
api/regras_endpoint.md e o contrato em api/openapi.yaml).

  Rodar a API e a tela: PGHOST=... PGDATABASE=... python3 api/referencia/servidor.py --porta 8090
                       (search_path = schema onde estão as views; padrão "teste", criado por testes/teste_automatico.py)
                       HOJE=AAAA-MM-DD fixa a data de hoje (os dados de exemplo terminam em 23/11/2026)
  Gerar a demonstração: python3 api/referencia/servidor.py --gerar-demo  ->  front/mock/demo-api.js

NÃO TEM LOGIN: por isso escuta só em 127.0.0.1. O controle de permissão é do admin.

Usa biblioteca padrão + psycopg2 (e openpyxl na exportação em Excel).
"""
import argparse, csv, datetime as dt, io, json, os, re, sys, traceback
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from zoneinfo import ZoneInfo
import psycopg2, psycopg2.extras

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PREFIXO = "/admin/api/relatorios/saldos-programas"
ESCOPO_DIAS = 180
MAX_EXPORTAR = 100_000
TIPOS = ("CREDITO", "ESTORNO_RESGATE", "RESGATE", "ESTORNO_CREDITO", "EXPIRACAO", "AJUSTE", "TRANSFERENCIA", "NAO_MAPEADO")
SITUACOES = ("SUBIU", "CAIU", "COMPENSADO", "SEM_ALTERACAO")

def data_de_hoje():
    """Hoje em Brasília, ou a data fixa da variável HOJE."""
    fixa = os.environ.get("HOJE")
    return dt.date.fromisoformat(fixa) if fixa else dt.datetime.now(ZoneInfo("America/Sao_Paulo")).date()

# ------------------------------------------------------------------ SQL do pacote
def _consultas(arquivo, prefixo):
    txt = open(os.path.join(BASE, "sql", arquivo), encoding="utf-8").read()
    partes = re.split(rf"^-- ({prefixo}\.\d) ", txt, flags=re.M)
    return {partes[i]: "\n".join(l for l in partes[i + 1].splitlines()[1:] if not l.strip().startswith("--")).strip().rstrip(";")
            for i in range(1, len(partes), 2)}
Q, C = _consultas("03_consultas_painel.sql", "3"), _consultas("04_conferencia.sql", "4")

class Banco:
    def __init__(self, schema):
        self.con = psycopg2.connect(""); self.con.autocommit = True
        with self.con.cursor() as c: c.execute("SELECT set_config('search_path', %s, false)", (schema,))
    def rodar(self, sql, **p):
        if "programa_ids" in p:
            ids = p.pop("programa_ids") or [0]
            sql = sql.replace(":programa_ids", ",".join(str(int(x)) for x in ids))
        sql = re.sub(r"(?<![:\w]):([a-z_]+)", r"%(\1)s", sql)
        with self.con.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as c:
            c.execute(sql, p); return [dict(r) for r in c.fetchall()]

def _json(o):
    if isinstance(o, Decimal): return float(o)
    if isinstance(o, (dt.date, dt.datetime)): return o.isoformat()
    raise TypeError(type(o))

class ErroParametro(Exception): pass
class LinhasDemais(Exception): pass

# ------------------------------------------------------------------ leitura dos parâmetros
def _um(q, k):
    v = (q.get(k) or [None])[0] or None
    if v and "\x00" in v: raise ErroParametro(f"{k} tem caractere inválido")
    return v

def _data(q, k, padrao):
    try: return dt.date.fromisoformat(_um(q, k)) if _um(q, k) else padrao
    except ValueError: raise ErroParametro(f"{k} precisa ser uma data AAAA-MM-DD")

def _inteiro(q, k, padrao, minimo=0, maximo=2**63 - 1):
    try: v = int(_um(q, k)) if _um(q, k) else padrao
    except ValueError: raise ErroParametro(f"{k} precisa ser um número inteiro")
    if v is not None and not minimo <= v <= maximo: raise ErroParametro(f"{k} fora do intervalo permitido")
    return v

def _opcao(q, k, opcoes, padrao=None):
    v = _um(q, k)
    if v is None: return padrao
    if v not in opcoes: raise ErroParametro(f"{k} inválido: use {', '.join(opcoes)}")
    return v

def _pagina(q): return _inteiro(q, "limite", 50, 1, 500), _inteiro(q, "offset", 0)

# ------------------------------------------------------------------ regras
def parametros(q):
    hoje = data_de_hoje()
    ate = _data(q, "ate", hoje)
    if ate.year < 2000: raise ErroParametro("ate anterior a 2000")
    de = _data(q, "de", ate - dt.timedelta(days=7))
    if ate > hoje: raise ErroParametro("ate no futuro")
    if de.year < 2000: raise ErroParametro("de anterior a 2000")
    if de >= ate: raise ErroParametro("de precisa ser menor que ate")
    if (ate - de).days > 1096: raise ErroParametro("período maior que 3 anos")
    return dict(de=de, ate=ate, escopo=_opcao(q, "escopo", ("ATIVO", "FORA", "TODOS"), "ATIVO"), escopo_dias=ESCOPO_DIAS,
                vertical=_um(q, "vertical"), busca=_um(q, "busca"), programa_id=_inteiro(q, "programa_id", None))

def agrega(linhas):
    s = lambda k: sum(Decimal(r[k] or 0) for r in linhas)
    k = dict(saldo_final=s("saldo_final"), saldo_inicial=s("saldo_inicial"), entradas=s("entradas"),
             saidas=s("saidas"), lancamentos=int(s("lancamentos")), programas=len(linhas),
             programas_com_movimento=sum(1 for r in linhas if r["lancamentos"] > 0),
             subiram=sum(1 for r in linhas if r["situacao"] == "SUBIU"),
             cairam=sum(1 for r in linhas if r["situacao"] == "CAIU"),
             compensados=sum(1 for r in linhas if r["situacao"] == "COMPENSADO"),
             sem_alteracao=sum(1 for r in linhas if r["situacao"] == "SEM_ALTERACAO"),
             ritmo_diario=s("ritmo_diario"))
    k["liquido"] = k["entradas"] - k["saidas"]
    if k["liquido"] != k["saldo_final"] - k["saldo_inicial"]:
        print("ERRO: líquido diferente da variação", k, file=sys.stderr)
    k["variacao_pct"] = (k["saldo_final"] - k["saldo_inicial"]) / k["saldo_inicial"] if k["saldo_inicial"] else None
    k["utilizacao_pct"] = k["saidas"] / k["entradas"] if k["entradas"] else None
    top5 = sum(sorted((Decimal(r["saldo_final"]) for r in linhas), reverse=True)[:5])
    k["concentracao_top5_pct"] = top5 / k["saldo_final"] if k["saldo_final"] else None
    k["cobertura_dias"] = k["saldo_final"] / k["ritmo_diario"] if k["ritmo_diario"] else None
    return k

fmt = lambda n: f"{abs(n):,.0f}".replace(",", ".")
def qt(n, singular, plural): return f"{n} {singular if n == 1 else plural}"
def dias_txt(d): return "menos de 1 dia" if d < 1 else qt(round(d), "dia", "dias")

def alertas(db, p, linhas, fora):
    a = []
    conf = conferencia(db)
    def add(tipo, prio, titulo, acao, ids=(), detalhe=""):
        a.append(dict(tipo=tipo, prioridade=prio, titulo=titulo, detalhe=detalhe, acao=acao, programa_ids=list(ids)))
    if conf["divergencias"]:
        add("DIVERGENCIA", "ALTA", qt(len(conf["divergencias"]), "programa", "programas") + " com saldo diferente do extrato",
            "Conferir lançamentos do programa com o TI", [r["programa_id"] for r in conf["divergencias"]])
    if conf["nao_mapeados"]:
        add("NAO_MAPEADO", "ALTA", qt(len(conf["nao_mapeados"]), "código", "códigos") + " de lançamento sem tipo",
            "Incluir o código em tipo_movimento_mapa", detalhe=", ".join(r["codigo_origem"] for r in conf["nao_mapeados"]))
    if conf["transferencias_incompletas"]:
        add("TRANSFERENCIA_INCOMPLETA", "ALTA", qt(len(conf["transferencias_incompletas"]), "transferência", "transferências") + " sem os dois lados",
            "Conferir a transferência com o TI", [r["programa_id"] for r in conf["transferencias_incompletas"]])
    esg = sorted((r for r in linhas if r["escopo"] == "ATIVO" and r["saldo_final"] > 0 and r["cobertura_dias"] is not None
                  and r["cobertura_dias"] < 30), key=lambda r: r["cobertura_dias"])
    if esg:
        add("ESGOTA_EM_BREVE", "ALTA", qt(len(esg), "programa zera", "programas zeram") + " em até 30 dias", "Avisar a conta para recarga",
            [r["programa_id"] for r in esg], "; ".join(f"{r['nome']} ({dias_txt(r['cobertura_dias'])})" for r in esg[:3]))
    par = sorted((r for r in linhas if r["escopo"] == "ATIVO" and r["saldo_final"] > 0 and (r["dias_sem_movimento"] or 0) >= 56),
                 key=lambda r: -r["saldo_final"])
    if par:
        add("SALDO_PARADO", "MEDIA", qt(len(par), "programa", "programas") + " com saldo parado há 8 semanas ou mais",
            "Confirmar com a conta se o saldo será usado", [r["programa_id"] for r in par],
            f"{fmt(sum(r['saldo_final'] for r in par))} de saldo; maior: {par[0]['nome']}")
    fcs = [r for r in fora if r["saldo_final"] > 0]
    if fcs:
        add("FORA_ESCOPO_COM_SALDO", "MEDIA", qt(len(fcs), "programa", "programas") + f" fora do escopo com {fmt(sum(r['saldo_final'] for r in fcs))} de saldo",
            "Confirmar uso ou devolução do saldo", [r["programa_id"] for r in fcs])
    if conf["desativados_com_saldo"]:
        add("DESATIVADO_COM_SALDO", "MEDIA", qt(len(conf["desativados_com_saldo"]), "programa desativado", "programas desativados") + " com saldo",
            "Definir destino do saldo", [r["programa_id"] for r in conf["desativados_com_saldo"]])
    if linhas:
        mc = max(linhas, key=lambda r: r["saidas"])
        if mc["saidas"] > 0:
            add("MAIOR_CONSUMO", "INFO", f"Maior consumo: {mc['nome']} −{fmt(mc['saidas'])}", "Conferir ritmo e recarga prevista", [mc["programa_id"]])
        mcr = max(linhas, key=lambda r: r["creditos"])
        if mcr["creditos"] > 0:
            add("MAIOR_CREDITO", "INFO", f"Maior crédito: {mcr['nome']} +{fmt(mcr['creditos'])}", "Conferir com o pedido ou NF", [mcr["programa_id"]])
    return a

def conferencia(db):
    return dict(divergencias=db.rodar(C["4.1"]), nao_mapeados=db.rodar(C["4.2"]),
                transferencias_incompletas=db.rodar(C["4.3"]), desativados_com_saldo=db.rodar(C["4.4"]), areas=db.rodar(C["4.5"]))

# ------------------------------------------------------------------ endpoints
def ep_resumo(db, q):
    p = parametros(q)
    span = p["ate"] - p["de"]
    pa = dict(p, de=p["de"] - span, ate=p["de"])
    linhas, linhas_ant = db.rodar(Q["3.1"], **p), db.rodar(Q["3.1"], **pa)
    fora = db.rodar(Q["3.1"], **dict(p, escopo="FORA"))
    k, ka = agrega(linhas), agrega(linhas_ant)
    delta = {c: ((v - ka[c]) / abs(ka[c]) if isinstance(v, (int, Decimal)) and ka.get(c) else None) for c, v in k.items()}
    return dict(periodo=dict(de=p["de"], ate=p["ate"]), periodo_anterior=dict(de=pa["de"], ate=pa["ate"]),
                kpis=k, kpis_anterior=ka, delta_pct=delta, cascata=db.rodar(Q["3.2"], **p),
                fora_escopo=dict(programas=len(fora), saldo=sum(r["saldo_final"] for r in fora)),
                alertas=alertas(db, p, linhas, fora))

def _agrupar(q, p):
    g = _opcao(q, "agrupar", ("dia", "semana", "mes"))
    if not g: g = "dia" if (p["ate"] - p["de"]).days <= 31 else "semana" if (p["ate"] - p["de"]).days <= 366 else "mes"
    return g, {"dia": "day", "semana": "week", "mes": "month"}[g]

def ep_serie(db, q):
    p = parametros(q); g, pg = _agrupar(q, p)
    return dict(agrupar=g, pontos=db.rodar(Q["3.3"], **p, agrupar=pg))

def _linhas_programas(db, q):
    linhas = db.rodar(Q["3.1"], **parametros(q))
    sit = _opcao(q, "situacao", SITUACOES)
    if sit: linhas = [r for r in linhas if r["situacao"] == sit]
    ordem = _um(q, "ordenar") or "-saldo_final"
    campo = ordem.removeprefix("-")
    if linhas and campo not in linhas[0]: raise ErroParametro("ordenar: campo desconhecido")
    com, sem = [r for r in linhas if r[campo] is not None], [r for r in linhas if r[campo] is None]
    com.sort(key=lambda r: r[campo], reverse=ordem.startswith("-"))
    return com + sem                       # vazios sempre no fim

def ep_programas(db, q):
    p = parametros(q); limite, offset = _pagina(q)
    linhas = _linhas_programas(db, q)
    pagina = linhas[offset:offset + limite]
    mini = {}
    for m in db.rodar(Q["3.4"], ate=p["ate"], programa_ids=[r["programa_id"] for r in pagina]):
        mini.setdefault(m["programa_id"], []).append(m["saldo"])
    for r in pagina: r["mini"] = mini.get(r["programa_id"], [])
    return dict(total=len(linhas), totais=agrega(linhas), itens=pagina)

def ep_programa(db, q, hid):
    p = dict(parametros(q), escopo="TODOS", programa_id=hid)
    h = db.rodar(Q["3.1"], **p)
    if not h: return None
    return dict(programa=h[0], cascata=db.rodar(Q["3.2"], **p),
                serie=db.rodar(Q["3.3"], **dict(p, de=p["ate"] - dt.timedelta(days=364), agrupar="week")),
                areas=db.rodar(Q["3.6"], de=p["de"], ate=p["ate"], programa_id=hid))

def _contagem(sql):
    """Mesma consulta, trocando as colunas por COUNT(*) e tirando a paginação."""
    corpo = sql.rsplit("ORDER BY l.data_hora", 1)[0]
    return re.sub(r"SELECT l\.lancamento_id.*?FROM lanc l", "SELECT COUNT(*) AS n FROM lanc l", corpo, count=1, flags=re.S)

def _filtro_extrato(q, hid):
    p = parametros(q)
    return dict(de=p["de"], ate=p["ate"], programa_id=hid)

def _filtro_movimentacoes(q):
    try: valor_min = Decimal(_um(q, "valor_min")) if _um(q, "valor_min") else None
    except InvalidOperation: raise ErroParametro("valor_min precisa ser um número")
    if valor_min is not None and not (valor_min.is_finite() and abs(valor_min) < Decimal(10) ** 15): raise ErroParametro("valor_min precisa ser um número")
    return dict(parametros(q), tipo=_opcao(q, "tipo", TIPOS), conta=_opcao(q, "conta", ("PRINCIPAL", "AREAS")),
                origem=_um(q, "origem"), valor_min=valor_min)

def ep_extrato(db, q, hid):
    f = _filtro_extrato(q, hid); limite, offset = _pagina(q)
    if not db.rodar("SELECT 1 AS ok FROM vw_programa WHERE programa_id = :programa_id", programa_id=hid): return None
    return dict(total=db.rodar(_contagem(Q["3.5"]), **f)[0]["n"], itens=db.rodar(Q["3.5"], **f, limite=limite, offset=offset))

def ep_movimentacoes(db, q):
    f = _filtro_movimentacoes(q); limite, offset = _pagina(q)
    return dict(total=db.rodar(_contagem(Q["3.7"]), **f)[0]["n"], itens=db.rodar(Q["3.7"], **f, limite=limite, offset=offset))

def ep_fluxo(db, q): return db.rodar(Q["3.8"], **parametros(q))

# ------------------------------------------------------------------ exportação
COLUNAS = {
    "programas": [("Programa", "nome"), ("Vertical", "vertical"), ("Conta principal", "saldo_principal_final"), ("Áreas", "saldo_areas_final"),
        ("Saldo final", "saldo_final"), ("Saldo inicial", "saldo_inicial"), ("Variação", "variacao"), ("Variação %", "variacao_pct"),
        ("Entradas", "entradas"), ("Saídas", "saidas"), ("Créditos", "creditos"), ("Estornos de resgate", "estornos_resgate"),
        ("Resgates", "resgates"), ("Estornos de crédito", "estornos_credito"), ("Expirações", "expiracoes"), ("Ajustes", "ajustes"),
        ("Não mapeado", "nao_mapeados"), ("Lançamentos", "lancamentos"), ("Último movimento", "ultimo_movimento"),
        ("Dias sem movimento", "dias_sem_movimento"), ("Ritmo diário", "ritmo_diario"), ("Cobertura (dias)", "cobertura_dias"),
        ("Situação", "situacao"), ("Escopo", "escopo")],
    "movimentacoes": [("Data e hora", "data_hora"), ("Programa", "programa_nome"), ("Tipo", "tipo"), ("Código", "codigo_origem"), ("Conta", "conta"),
        ("Área", "area_nome"), ("Valor", "valor"), ("Saldo do programa depois", "saldo_programa_depois"), ("Descrição", "descricao"),
        ("Pedido", "pedido_id"), ("Destino", "destino"), ("Origem", "origem"), ("Usuário", "usuario")],
    "extrato": [("Data e hora", "data_hora"), ("Tipo", "tipo"), ("Código", "codigo_origem"), ("Conta", "conta"), ("Área", "area_nome"),
        ("Valor", "valor"), ("Saldo depois", "saldo_depois"), ("Descrição", "descricao"), ("Pedido", "pedido_id"), ("Destino", "destino"),
        ("Origem", "origem"), ("Usuário", "usuario")],
}

def _texto_seguro(v):
    """Texto que começa como fórmula ganha apóstrofo, para o Excel não executar."""
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v

def _celula_csv(k, v):
    if v is None: return ""
    if isinstance(v, Decimal):
        if k == "variacao_pct": v *= 100
        return f"{v:.2f}".replace(".", ",")
    if isinstance(v, dt.datetime): return v.strftime("%d/%m/%Y %H:%M")
    if isinstance(v, dt.date): return v.strftime("%d/%m/%Y")
    return _texto_seguro(v) if isinstance(v, str) else str(v)

def ep_exportar(db, q):
    """Devolve (nome do arquivo, tipo, bytes). Mesmos filtros da tela, sem paginação."""
    visao = _opcao(q, "visao", tuple(COLUNAS), "programas"); formato = _opcao(q, "formato", ("csv", "xlsx"), "csv")
    p = parametros(q)
    if visao == "programas": linhas = _linhas_programas(db, q)
    else:
        if visao == "extrato":
            if p["programa_id"] is None: raise ErroParametro("programa_id é obrigatório na exportação do extrato")
            sql, f = Q["3.5"], _filtro_extrato(q, p["programa_id"])
        else: sql, f = Q["3.7"], _filtro_movimentacoes(q)
        if db.rodar(_contagem(sql), **f)[0]["n"] > MAX_EXPORTAR: raise LinhasDemais()
        linhas = db.rodar(sql, **f, limite=MAX_EXPORTAR, offset=0)
    colunas = COLUNAS[visao]
    nome = f"saldos-{visao}-{p['de']:%Y%m%d}-{p['ate']:%Y%m%d}.{formato}"
    if formato == "csv":
        buf = io.StringIO(); w = csv.writer(buf, delimiter=";")
        w.writerow([c for c, _ in colunas]); w.writerows([_celula_csv(k, r.get(k)) for _, k in colunas] for r in linhas)
        return nome, "text/csv; charset=utf-8", ("\ufeff" + buf.getvalue()).encode("utf-8")
    from openpyxl import Workbook
    wb = Workbook(write_only=True); ws = wb.create_sheet(visao.capitalize()); ws.freeze_panes = "A2"
    ws.append([c for c, _ in colunas])
    for r in linhas: ws.append([_texto_seguro(r[k]) if isinstance(r.get(k), str) else r.get(k) for _, k in colunas])
    buf = io.BytesIO(); wb.save(buf)
    return nome, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", buf.getvalue()

ROTAS = [
    (r"^/resumo$", lambda db, q: ep_resumo(db, q)),
    (r"^/serie$", lambda db, q: ep_serie(db, q)),
    (r"^/programas$", lambda db, q: ep_programas(db, q)),
    (r"^/programas/(\d{1,18})$", lambda db, q, i: ep_programa(db, q, int(i))),
    (r"^/programas/(\d{1,18})/extrato$", lambda db, q, i: ep_extrato(db, q, int(i))),
    (r"^/movimentacoes$", lambda db, q: ep_movimentacoes(db, q)),
    (r"^/fluxo$", lambda db, q: ep_fluxo(db, q)),
    (r"^/conferencia$", lambda db, q: conferencia(db)),
]

class RotaInexistente(Exception): pass

def despachar(db, caminho, q):
    for padrao, fn in ROTAS:
        m = re.match(padrao, caminho)
        if m: return fn(db, q, *m.groups())
    raise RotaInexistente(caminho)

# ------------------------------------------------------------------ servidor local
ESTATICOS = {   # só estes arquivos da tela são servidos
    "/": ("painel-saldos-programas.html", "text/html; charset=utf-8"),
    "/vendor/echarts.min.js": ("vendor/echarts.min.js", "text/javascript; charset=utf-8"),
}

def responder(db, caminho_url, q):
    """(status, tipo, corpo, nome do arquivo ou None)"""
    J = "application/json; charset=utf-8"
    erro = lambda st, cod, msg: (st, J, json.dumps({"codigo": cod, "mensagem": msg}, ensure_ascii=False).encode("utf-8"), None)
    if caminho_url in ESTATICOS:
        arquivo, tipo = ESTATICOS[caminho_url]
        with open(os.path.join(BASE, "front", arquivo), "rb") as f: return 200, tipo, f.read(), None
    if caminho_url == "/mock/demo-api.js":      # servida pela API, a tela usa a API de verdade, não a demonstração
        return 200, "text/javascript; charset=utf-8", f'window.SALDOS_HOJE="{data_de_hoje()}";'.encode(), None
    if not caminho_url.startswith(PREFIXO + "/"): return erro(404, "NAO_ENCONTRADO", "Endereço não encontrado")
    caminho = caminho_url[len(PREFIXO):]
    try:
        if caminho == "/exportar":
            nome, tipo, corpo = ep_exportar(db, q)
            return 200, tipo, corpo, nome
        r = despachar(db, caminho, q)
        if r is None: return erro(404, "NAO_ENCONTRADO", "Programa não encontrado")
        return 200, J, json.dumps(r, default=_json, ensure_ascii=False).encode("utf-8"), None
    except ErroParametro as e: return erro(400, "PARAMETRO", str(e))
    except LinhasDemais: return erro(413, "LINHAS_DEMAIS", "Mais de 100 mil linhas; reduza o período")
    except RotaInexistente: return erro(404, "NAO_ENCONTRADO", "Endereço não encontrado")
    except Exception:
        traceback.print_exc()
        return erro(500, "INTERNO", "Erro interno")

def servir(db, porta, host="127.0.0.1"):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            u = urlparse(self.path)
            status, tipo, corpo, nome = responder(db, u.path, parse_qs(u.query))
            self.send_response(status); self.send_header("Content-Type", tipo); self.send_header("Content-Length", str(len(corpo)))
            self.send_header("X-Content-Type-Options", "nosniff"); self.send_header("Cache-Control", "no-store")
            if nome: self.send_header("Content-Disposition", f'attachment; filename="{nome}"')
            self.end_headers(); self.wfile.write(corpo)
    s = ThreadingHTTPServer((host, porta), H)
    print(f"Tela: http://localhost:{s.server_port}/\nAPI:  http://localhost:{s.server_port}{PREFIXO}", flush=True)
    s.serve_forever()

# ------------------------------------------------------------------ demonstração
def gerar_demo(db, ate="2026-11-23"):
    """Gera front/mock/demo-api.js: respostas da API de referência para 7, 30 e 90 dias até 23/11/2026."""
    fim = dt.date.fromisoformat(ate)
    resp = {}
    def chave(caminho, **q):
        return caminho + "?" + "&".join(f"{k}={v}" for k, v in sorted(q.items()) if v not in (None, ""))
    for dias in (7, 30, 90):
        de = (fim - dt.timedelta(days=dias)).isoformat()
        base = dict(de=de, ate=ate)
        for esc in ("ATIVO", "FORA", "TODOS"):
            qq = {k: [v] for k, v in dict(base, escopo=esc).items()}
            resp[chave("/resumo", **base, escopo=esc)] = ep_resumo(db, qq)
            resp[chave("/serie", **base, escopo=esc)] = ep_serie(db, qq)
            resp[chave("/programas", **base, escopo=esc)] = ep_programas(db, dict(qq, limite=["500"]))
            resp[chave("/movimentacoes", **base, escopo=esc)] = ep_movimentacoes(db, dict(qq, limite=["500"]))
        for h in db.rodar("SELECT programa_id FROM vw_programa"):
            hid = h["programa_id"]; qq = {k: [v] for k, v in base.items()}
            d = ep_programa(db, qq, hid)
            if d and d["programa"]["escopo"] != "NUNCA":
                resp[chave(f"/programas/{hid}", **base)] = d
                resp[chave(f"/programas/{hid}/extrato", **base)] = ep_extrato(db, dict(qq, limite=["200"]), hid)
    destino = os.path.join(BASE, "front", "mock", "demo-api.js")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "w", encoding="utf-8") as f:
        f.write("/* Demonstração com DADOS FICTÍCIOS: respostas da API de referência (api/referencia/servidor.py)\n"
                "   sobre dados/exemplo + 2 programas de teste. Arquivo gerado; remover em produção. */\n")
        f.write("window.DEMO_API=" + json.dumps(dict(hoje=ate, respostas=resp), default=_json, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(f"{len(resp)} respostas gravadas em {destino} ({os.path.getsize(destino) / 1e6:.1f} MB)")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--porta", type=int, default=8090)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 só dentro de contêiner: a API não tem login")
    ap.add_argument("--schema", default="teste")
    ap.add_argument("--gerar-demo", action="store_true")
    a = ap.parse_args()
    db = Banco(a.schema)
    gerar_demo(db) if a.gerar_demo else servir(db, a.porta, a.host)
