#!/usr/bin/env python3
"""
Teste automático do pacote · Painel de Saldos dos Programas (v2, sem foto diária)

O que faz
  1. Cria tabelas de origem de teste (src_*) num PostgreSQL vazio.
  2. Monta o extrato a partir de um histórico semanal (dados/exemplo, fictício, ou outra pasta em DADOS_DIR):
     cada diferença entre leituras vira lançamento (crédito, resgate ou transferência).
  3. Aplica sql/01_views_origem.sql trocando os <marcadores> pelas tabelas de teste.
  4. Roda as consultas de sql/03 e sql/04 e confere com os mesmos números calculados em Python, direto do CSV.
  5. Acrescenta dois programas de QA com todos os tipos de lançamento e confere cada regra.
  6. Mede o tempo das consultas com 500 mil lançamentos.

Uso:  PGHOST=... PGDATABASE=... python3 testes/teste_automatico.py [--sem-desempenho]
      ATENÇÃO: apaga e recria os schemas "teste" e "teste_perf". Usar só em banco de teste.
Saída na tela. Código de saída 1 se algo falhar.
"""
import csv, datetime as dt, os, random, re, sys, time
from collections import defaultdict
from decimal import Decimal
import psycopg2, psycopg2.extras

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SQL = os.path.join(BASE, "sql")
DADOS = os.environ.get("DADOS_DIR") or os.path.join(BASE, "dados", "exemplo")
CSV = os.path.join(DADOS, "historico_planilha.csv")
CATALOGO = os.path.join(DADOS, "catalogo_programas.csv")

falhas = []
def log(msg=""): print(msg)
def confere(nome, obtido, esperado):
    ok = obtido == esperado
    log(f"  [{'OK' if ok else 'FALHOU'}] {nome}: {obtido}" + ("" if ok else f" (esperado {esperado})"))
    if not ok: falhas.append(nome)

MAPA = {  # marcador do 01 -> objeto de teste
    "<tabela_programas>": "src_programa", "<tabela_areas>": "src_area", "<tabela_saldos>": "src_saldo",
    "<tabela_extrato>": "src_extrato", "<id>": "id", "<nome>": "nome", "<vertical>": "vertical",
    "<url>": "url", "<ativo>": "ativo", "<programa_id>": "programa_id", "<saldo>": "saldo",
    "<saldo_conta_principal>": "s.saldo_principal",
    "<soma_saldo_areas>": "(SELECT SUM(x.saldo) FROM src_area x WHERE x.programa_id = h.id)",
    "<data_hora_local>": "data_hora", "<area_id>": "area_id", "<codigo_tipo>": "codigo_tipo",
    "<valor_com_sinal>": "valor", "<descricao>": "descricao", "<pedido_id>": "pedido_id",
    "<destino_resgate>": "destino", "<origem>": "origem", "<usuario>": "usuario",
}

def consultas(arquivo, prefixo):
    """Separa o arquivo em consultas pelos cabeçalhos '-- 3.1', '-- 4.2' etc."""
    txt = open(os.path.join(SQL, arquivo), encoding="utf-8").read()
    partes = re.split(rf"^-- ({prefixo}\.\d) ", txt, flags=re.M)
    out = {}
    for i in range(1, len(partes), 2):
        corpo = "\n".join(l for l in partes[i + 1].splitlines()[1:] if not l.strip().startswith("--"))
        out[partes[i]] = corpo.strip().rstrip(";")
    return out

def roda(cur, sql, **params):
    if "programa_ids" in params:
        sql = sql.replace(":programa_ids", ",".join(str(int(x)) for x in params.pop("programa_ids")))
    sql = re.sub(r"(?<![:\w]):([a-z_]+)", r"%(\1)s", sql)
    cur.execute(sql, params)
    return cur.fetchall()

PADRAO = dict(escopo="TODOS", escopo_dias=180, vertical=None, busca=None, programa_id=None)

TABELAS = """
  CREATE TABLE src_programa (id BIGINT PRIMARY KEY, nome VARCHAR(200), vertical VARCHAR(200), url VARCHAR(300), ativo BOOLEAN);
  CREATE TABLE src_area (id BIGINT PRIMARY KEY, programa_id BIGINT, nome VARCHAR(200), saldo NUMERIC(18,2));
  CREATE TABLE src_saldo (programa_id BIGINT PRIMARY KEY, saldo_principal NUMERIC(18,2));
  CREATE TABLE src_extrato (id BIGSERIAL PRIMARY KEY, programa_id BIGINT, data_hora TIMESTAMP, area_id BIGINT,
    codigo_tipo VARCHAR(20), valor NUMERIC(18,2), descricao VARCHAR(200), pedido_id BIGINT,
    destino VARCHAR(30), origem VARCHAR(20), usuario VARCHAR(60));
"""
def criar_tabelas(cur, schema):
    cur.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE; CREATE SCHEMA {schema}; SET search_path TO {schema};")
    cur.execute(TABELAS)

def criar_views(cur):
    ddl = open(os.path.join(SQL, "01_views_origem.sql"), encoding="utf-8").read()
    for k, v in MAPA.items(): ddl = ddl.replace(k, v)
    cur.execute(ddl)
    cur.execute("""INSERT INTO tipo_movimento_mapa VALUES
      ('CRED','Crédito de pontos','CREDITO'), ('RESG','Resgate','RESGATE'), ('TRANSF','Distribuição entre contas','TRANSFERENCIA'),
      ('ESTR','Cancelamento de pedido','ESTORNO_RESGATE'), ('ESTC','Devolução de crédito','ESTORNO_CREDITO'),
      ('EXPI','Expiração de pontos','EXPIRACAO'), ('AJUS','Ajuste manual','AJUSTE')""")

def referencia(leituras, datas, de, ate):
    """Segunda conta, só em Python: o que a consulta 3.1 deve devolver para cada programa com movimento."""
    out = {}
    for url, por_data in leituras.items():
        ant, ini, fim, ent, sai, ultimo = (Decimal(0), Decimal(0)), Decimal(0), Decimal(0), Decimal(0), Decimal(0), None
        for d in datas:
            if d not in por_data: continue
            dif = [por_data[d][0] - ant[0], por_data[d][1] - ant[1]]; ant = por_data[d]
            if any(dif) and sum(dif) != 0:            # soma zero = transferência, não é movimento
                ultimo = dt.date.fromisoformat(d)
                if d > de: ent += sum(x for x in dif if x > 0); sai -= sum(x for x in dif if x < 0)
            fim = sum(ant)
            if d <= de: ini = fim
        if ultimo is None: continue                    # nunca movimentou: não aparece no painel
        out[url] = dict(saldo_final=fim, saldo_inicial=ini, variacao=fim - ini, entradas=ent, saidas=sai, ultimo_movimento=ultimo,
            escopo="ATIVO" if (dt.date.fromisoformat(ate) - ultimo).days <= 180 else "FORA",
            situacao="SUBIU" if fim > ini else "CAIU" if fim < ini else "COMPENSADO" if ent else "SEM_ALTERACAO")
    return out

def desempenho(cur, Q, C):
    log("E. Desempenho com 500 mil lançamentos (200 programas, 3 anos)")
    random.seed(7)
    criar_tabelas(cur, "teste_perf"); criar_views(cur)   # base separada: o schema teste fica para a demonstração
    for i in range(1, 201):
        cur.execute("INSERT INTO src_programa VALUES (%s,%s,'Segmento A',%s,true)", (i, f"Programa {i}", f"h{i}.example.com"))
    lote, saldo = [], defaultdict(Decimal)
    inicio = dt.datetime(2023, 12, 1)
    for _ in range(500000):
        hid = random.randint(1, 200)
        v = Decimal(random.choice([random.randint(1000, 50000), -random.randint(10, 800)]))
        lote.append((hid, inicio + dt.timedelta(minutes=random.randint(0, 3 * 525600)), None, "CRED" if v > 0 else "RESG", v))
        saldo[hid] += v
    psycopg2.extras.execute_values(cur, "INSERT INTO src_extrato (programa_id,data_hora,area_id,codigo_tipo,valor) VALUES %s", lote, page_size=10000)
    for hid in range(1, 201):
        cur.execute("INSERT INTO src_saldo VALUES (%s,%s)", (hid, saldo[hid]))
    cur.execute("CREATE INDEX ON src_extrato (programa_id, data_hora); CREATE INDEX ON src_extrato (data_hora); ANALYZE;")
    medidas = [("3.1 programas (7 dias)", Q["3.1"], dict(PADRAO, escopo="ATIVO", de="2026-11-16", ate="2026-11-23")),
               ("3.1 programas (90 dias)", Q["3.1"], dict(PADRAO, escopo="ATIVO", de="2026-08-25", ate="2026-11-23")),
               ("3.2 cascata (30 dias)", Q["3.2"], dict(PADRAO, escopo="ATIVO", de="2026-10-24", ate="2026-11-23")),
               ("3.3 série semanal (1 ano)", Q["3.3"], dict(PADRAO, escopo="ATIVO", de="2025-11-23", ate="2026-11-23", agrupar="week")),
               ("3.5 extrato de 1 programa (90 dias)", Q["3.5"], dict(de="2026-08-25", ate="2026-11-23", programa_id=5, limite=50, offset=0)),
               ("3.7 movimentações (30 dias, 1ª página)", Q["3.7"], dict(PADRAO, escopo="ATIVO", de="2026-10-24", ate="2026-11-23", tipo=None, conta=None, origem=None, valor_min=None, limite=50, offset=0)),
               ("4.1 conferência saldo × extrato", C["4.1"], {})]
    for nome, sql, prm in medidas:
        roda(cur, sql, **prm)
        t = time.perf_counter(); roda(cur, sql, **prm); ms = (time.perf_counter() - t) * 1000
        log(f"  {nome}: {round(ms)} ms")
    log()

def main():
    con = psycopg2.connect("")
    con.autocommit = True
    cur = con.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    criar_tabelas(cur, "teste")

    # ---------- histórico -> cadastro, saldos e extrato ----------
    vert = {r["URL"]: r["Vertical"] for r in csv.DictReader(open(CATALOGO, encoding="utf-8"), delimiter=";")}
    leituras = defaultdict(dict)  # url -> {data: (principal, areas)}
    nomes = {}
    for r in csv.DictReader(open(CSV, encoding="utf-8"), delimiter=";"):
        leituras[r["url"]][r["data_ref"]] = (Decimal(r["saldo_principal"] or 0), Decimal(r["saldo_areas"] or 0))
        nomes[r["url"]] = r["nome"]
    datas = sorted({d for v in leituras.values() for d in v})
    extrato, esperado_por_data = [], defaultdict(Decimal)
    for i, url in enumerate(sorted(leituras), start=1):
        hid, aid = i, 100000 + i
        cur.execute("INSERT INTO src_programa VALUES (%s,%s,%s,%s,true)", (hid, nomes[url], vert.get(url, "Segmento A"), url))
        prev, atual = (Decimal(0), Decimal(0)), None
        for d in datas:
            if d in leituras[url]:
                atual = leituras[url][d]
                dp, da = atual[0] - prev[0], atual[1] - prev[1]
                quando = f"{d} 12:00"
                if dp + da == 0 and dp != 0:      # só redistribuiu: transferência
                    extrato += [(hid, quando, None, "TRANSF", dp), (hid, quando, aid, "TRANSF", da)]
                else:
                    for valor, area in ((dp, None), (da, aid)):
                        if valor > 0: extrato.append((hid, quando, area, "CRED", valor))
                        elif valor < 0: extrato.append((hid, quando, area, "RESG", valor))
                prev = atual
            if prev != (0, 0) or atual is not None:
                esperado_por_data[d] += prev[0] + prev[1]
        cur.execute("INSERT INTO src_saldo VALUES (%s,%s)", (hid, prev[0]))
        cur.execute("INSERT INTO src_area VALUES (%s,%s,'Área geral',%s)", (aid, hid, prev[1]))
    psycopg2.extras.execute_batch(cur, "INSERT INTO src_extrato (programa_id,data_hora,area_id,codigo_tipo,valor,origem) VALUES (%s,%s,%s,%s,%s,'SISTEMA')", extrato)

    # ---------- 01 com os marcadores trocados ----------
    criar_views(cur)
    Q, C = consultas("03_consultas_painel.sql", "3"), consultas("04_conferencia.sql", "4")

    log("TESTE AUTOMÁTICO · Painel de Saldos dos Programas v2 (sem foto diária)")
    log(f"Executado em {dt.datetime.now():%d/%m/%Y %H:%M} · PostgreSQL {con.server_version // 10000}")
    log(f"Base: {len(leituras)} programas, {len(datas)} leituras da planilha, {len(extrato)} lançamentos gerados")
    log()

    # ---------- A. referência: última leitura x anterior ----------
    ate, de = datas[-1], datas[-2]
    ref = referencia(leituras, datas, de, ate)
    log(f"A. Números de referência ({ate} × {de}), calculados do CSV sem passar pelo SQL")
    per = dict(PADRAO, de=de, ate=ate)
    h = roda(cur, Q["3.1"], **per)
    soma = lambda rows, k: int(sum(r[k] for r in rows))
    for campo in ("saldo_final", "saldo_inicial", "variacao", "entradas", "saidas"):
        confere(campo, soma(h, campo), int(sum(r[campo] for r in ref.values())))
    confere("programas que só aparecem num dos lados", sorted({r["url"] for r in h} ^ set(ref)), [])
    difs = [r["url"] for r in h if any(r[c] != ref[r["url"]][c] for c in
            ("saldo_final", "saldo_inicial", "entradas", "saidas", "ultimo_movimento", "escopo", "situacao"))]
    confere("programas com algum número diferente da referência", difs, [])
    at = roda(cur, Q["3.1"], **dict(per, escopo="ATIVO"))
    fo = roda(cur, Q["3.1"], **dict(per, escopo="FORA"))
    for esc, linhas in (("ATIVO", at), ("FORA", fo)):
        e = [r for r in ref.values() if r["escopo"] == esc]
        confere(f"escopo {esc}: programas / saldo", (len(linhas), soma(linhas, "saldo_final")), (len(e), int(sum(r["saldo_final"] for r in e))))
    cas = roda(cur, Q["3.2"], **per)
    confere("cascata fecha: inicial + Σ tipos = final", soma(h, "saldo_inicial") + soma(cas, "valor"), soma(h, "saldo_final"))
    maior = h[0]
    log()

    # ---------- B. saldo histórico em todas as leituras ----------
    log("B. Saldo calculado pelo extrato em cada uma das leituras da planilha")
    erradas = []
    for d in datas:
        r = roda(cur, Q["3.1"], **dict(PADRAO, de=d, ate=d))
        if sum(x["saldo_final"] for x in r) != esperado_por_data[d]:
            erradas.append(d)
    confere(f"datas com saldo igual à planilha ({len(datas)} leituras)", len(datas) - len(erradas), len(datas))
    d_ate = dt.date.fromisoformat(ate)
    def no_dia(d):   # saldo total na última leitura até o dia d
        return int(esperado_por_data[max(x for x in datas if x <= str(d))])
    for agrupar, inicio in (("day", d_ate - dt.timedelta(days=14)), ("week", d_ate - dt.timedelta(days=84)), ("month", dt.date(2026, 5, 31))):
        serie = roda(cur, Q["3.3"], **dict(PADRAO, de=inicio, ate=ate, agrupar=agrupar))
        confere(f"série por {agrupar}: pontos com saldo errado", [str(r["fim"]) for r in serie if int(r["saldo_fim"]) != no_dia(r["fim"])], [])
        confere(f"série por {agrupar}: saldo inicial + entradas − saídas = final",
                no_dia(inicio) + soma(serie, "entradas") - soma(serie, "saidas"), no_dia(d_ate))
    mini = roda(cur, Q["3.4"], ate=ate, programa_ids=[maior["programa_id"]])
    confere("minigráfico: 12 pontos, último = saldo no fim do período", (len(mini), mini[-1]["saldo"]), (12, maior["saldo_final"]))
    log()

    # ---------- C. conferência ----------
    log("C. Conferência (sql/04) com a base inteira")
    for q in ("4.1", "4.2", "4.3", "4.4", "4.5"):
        confere(f"{q} volta vazia", len(roda(cur, C[q])), 0)
    log()

    # ---------- D. programas de QA com todos os tipos ----------
    log("D. Programa de QA com os 7 tipos + código não mapeado + lançamento depois do período")
    cur.execute("""
      INSERT INTO src_programa VALUES (990001,'Programa de teste (todos os tipos)','Segmento A','qa.example.com',true),
                                     (990002,'QA desativado','Segmento A','qa2.example.com',false);
      INSERT INTO src_area VALUES (990101,990001,'Área A',2000),(990102,990001,'Área B',0),(990201,990002,'Área geral',0);
      INSERT INTO src_saldo VALUES (990001,7625),(990002,300);
      INSERT INTO src_extrato (programa_id,data_hora,area_id,codigo_tipo,valor,descricao,pedido_id,destino,origem,usuario) VALUES
        (990001,'2026-01-10 09:00',NULL,'CRED',10000,'Compra de pontos',NULL,NULL,'ADMIN','fin'),
        (990001,'2026-11-17 10:00',NULL,'TRANSF',-3000,'Distribuição',NULL,NULL,'ADMIN','gestor'),
        (990001,'2026-11-17 10:00',990101,'TRANSF',3000,'Distribuição',NULL,NULL,'ADMIN','gestor'),
        (990001,'2026-11-18 14:00',990101,'RESG',-1200,'Pedido 5001',5001,'VOUCHER','SISTEMA',NULL),
        (990001,'2026-11-19 08:00',990101,'ESTR',200,'Cancelamento parcial 5001',5001,NULL,'SISTEMA',NULL),
        (990001,'2026-11-20 00:05',NULL,'EXPI',-500,'Pontos vencidos',NULL,NULL,'SISTEMA',NULL),
        (990001,'2026-11-21 16:00',NULL,'ESTC',-1000,'Devolução ao cliente',NULL,NULL,'ADMIN','fin'),
        (990001,'2026-11-22 11:00',NULL,'AJUS',150,'Correção',NULL,NULL,'ADMIN','ana'),
        (990001,'2026-11-22 11:30',NULL,'AJUS',-50,'Correção',NULL,NULL,'ADMIN','ana'),
        (990001,'2026-11-23 18:00',NULL,'XYZ',25,'Código novo',NULL,NULL,'API',NULL),
        (990001,'2026-11-28 09:00',NULL,'CRED',2000,'Compra de pontos',NULL,NULL,'ADMIN','fin'),
        (990002,'2025-01-05 09:00',NULL,'CRED',300,'Compra de pontos',NULL,NULL,'ADMIN','fin');
    """)
    qa = dict(per, programa_id=990001)
    r = roda(cur, Q["3.1"], **qa)[0]
    confere("saldo inicial / final", (int(r["saldo_inicial"]), int(r["saldo_final"])), (10000, 7625))
    confere("principal / áreas no fim do período", (int(r["saldo_principal_final"]), int(r["saldo_areas_final"])), (5625, 2000))
    confere("entradas / saídas (transferência fora)", (int(r["entradas"]), int(r["saidas"])), (375, 2750))
    confere("por tipo: crédito, est.resgate, resgate, est.crédito, expiração, ajuste, não mapeado",
            tuple(int(r[k]) for k in ("creditos", "estornos_resgate", "resgates", "estornos_credito", "expiracoes", "ajustes", "nao_mapeados")),
            (0, 200, -1200, -1000, -500, 100, 25))
    confere("lançamentos / transferências", (r["lancamentos"], r["transferencias"]), (7, 2))
    confere("último movimento / tipo", (str(r["ultimo_movimento"]), r["ultimo_tipo"]), ("2026-11-23", "NAO_MAPEADO"))
    confere("situação / escopo", (r["situacao"], r["escopo"]), ("CAIU", "ATIVO"))
    confere("ritmo diário / cobertura (dias)", (round(float(r["ritmo_diario"]), 2), round(float(r["cobertura_dias"]), 1)), (30.56, 249.5))
    cas = {(x["tipo"], x["sentido"]): int(x["valor"]) for x in roda(cur, Q["3.2"], **qa)}
    confere("cascata separa ajuste + e −", (cas.get(("AJUSTE", "ENTRADA")), cas.get(("AJUSTE", "SAIDA"))), (150, -50))
    confere("cascata fecha no programa", 10000 + sum(cas.values()), 7625)
    ext = roda(cur, Q["3.5"], de="2026-11-16", ate="2026-11-23", programa_id=990001, limite=50, offset=0)
    confere("extrato: 9 linhas no período (inclui as 2 de transferência)", len(ext), 9)
    confere("extrato: saldo depois (1º, 2º, os 2 lados da transferência)", (int(ext[0]["saldo_depois"]), int(ext[1]["saldo_depois"]), int(ext[-1]["saldo_depois"]), int(ext[-2]["saldo_depois"])), (7625, 7600, 10000, 10000))
    confere("extrato: nome da área e pedido", (ext[6]["area_nome"], ext[6]["pedido_id"], ext[6]["destino"]), ("Área A", 5001, "VOUCHER"))
    ar = {x["nome"]: x for x in roda(cur, Q["3.6"], de="2026-11-16", ate="2026-11-23", programa_id=990001)}
    p_, a_ = ar["Conta principal"], ar["Área A"]
    confere("áreas: principal inicial/final/transf. enviada", (int(p_["saldo_inicial"]), int(p_["saldo_final"]), int(p_["transf_enviada"])), (10000, 5625, 3000))
    confere("áreas: Área A inicial/final/recebida/entradas/saídas",
            tuple(int(a_[k]) for k in ("saldo_inicial", "saldo_final", "transf_recebida", "entradas", "saidas")), (0, 2000, 3000, 200, 1200))
    mv = roda(cur, Q["3.7"], **dict(qa, tipo=None, conta=None, origem="ADMIN", valor_min=None, limite=50, offset=0))
    confere("movimentações: filtro origem ADMIN (2 transf., est. crédito, 2 ajustes)", len(mv), 5)
    mv = roda(cur, Q["3.7"], **dict(per, tipo="RESGATE", conta="AREAS", origem=None, valor_min=1000, limite=50, offset=0))
    confere("movimentações: resgate em área ≥ 1.000 (QA + base)", sum(1 for x in mv if x["programa_id"] == 990001), 1)
    fl = roda(cur, Q["3.8"], **per)
    confere("fluxo: resgate do QA com destino VOUCHER", [int(x["valor"]) for x in fl if x["origem"] == "Programa de teste (todos os tipos)"], [1200])
    confere("4.2 aponta o código não mapeado", [x["codigo_origem"] for x in roda(cur, C["4.2"])], ["XYZ"])
    confere("4.4 aponta o programa desativado com saldo", [x["nome"] for x in roda(cur, C["4.4"])], ["QA desativado"])
    confere("4.1 e 4.3 continuam vazias", (len(roda(cur, C["4.1"])), len(roda(cur, C["4.3"]))), (0, 0))
    fo = roda(cur, Q["3.1"], **dict(per, escopo="FORA"))
    confere("QA desativado cai em FORA do escopo", "QA desativado" in [x["nome"] for x in fo], True)
    log()

    if "--sem-desempenho" not in sys.argv: desempenho(cur, Q, C)
    log("RESULTADO: " + ("TODOS OS TESTES PASSARAM" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
    sys.exit(1 if falhas else 0)

if __name__ == "__main__":
    main()
