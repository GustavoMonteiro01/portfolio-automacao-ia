#!/usr/bin/env python3
"""
Teste da API de referência: sobe o servidor e confere cada endpoint por HTTP,
inclusive se a resposta segue api/openapi.yaml.

Rodar depois de testes/teste_automatico.py (que cria o schema "teste"):
  PGHOST=... PGDATABASE=... python3 testes/teste_api.py
Código de saída 1 se algo falhar.
"""
import csv, io, json, os, sys, threading, time, urllib.error, urllib.parse, urllib.request
import jsonschema, openpyxl, yaml

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "api", "referencia"))
os.environ["HOJE"] = "2026-11-23"
import servidor

PORTA = int(os.environ.get("PORTA_TESTE", "8099"))
URL = f"http://127.0.0.1:{PORTA}"
QA = 990001
PER = dict(de="2026-11-16", ate="2026-11-23")
falhas = []

def confere(nome, obtido, esperado=True):
    ok = obtido == esperado
    print(f"  [{'OK' if ok else 'FALHOU'}] {nome}" + ("" if ok else f": {obtido!r} (esperado {esperado!r})"))
    if not ok: falhas.append(nome)

def pede(caminho, prefixo=servidor.PREFIXO, **q):
    try:
        r = urllib.request.urlopen(URL + prefixo + caminho + ("?" + urllib.parse.urlencode(q) if q else ""))
    except urllib.error.HTTPError as e: r = e
    corpo = r.read()
    if "json" in r.headers["Content-Type"]: corpo = json.loads(corpo)
    return r.status, corpo, r.headers

# ------------------------------------------------------------------ contrato
API = yaml.safe_load(open(os.path.join(RAIZ, "api", "openapi.yaml"), encoding="utf-8"))
def esquema(s):
    """OpenAPI 3.0 -> JSON Schema, exigindo todos os campos do contrato e nenhum a mais."""
    if "$ref" in s: return esquema(API["components"]["schemas"][s["$ref"].split("/")[-1]])
    s = dict(s)
    if "properties" in s:
        s["properties"] = {k: esquema(v) for k, v in s["properties"].items()}
        s.setdefault("additionalProperties", False)
        s["required"] = [k for k in s["properties"] if k not in OPCIONAIS]
    if isinstance(s.get("additionalProperties"), dict): s["additionalProperties"] = esquema(s["additionalProperties"])
    if "items" in s: s["items"] = esquema(s["items"])
    if s.pop("nullable", False): return {"anyOf": [s, {"type": "null"}]}
    return s
# campos que o contrato marca como presentes só em um dos endpoints
OPCIONAIS = {"mini", "saldo_depois", "saldo_programa_depois", "programa_id", "programa_nome", "area_id", "data_lancamento"}

def contrato(rota, corpo):
    s = esquema(API["paths"][rota]["get"]["responses"]["200"]["content"]["application/json"]["schema"])
    erros = [f"{'/'.join(map(str, e.absolute_path))}: {e.message[:120]}" for e in jsonschema.Draft202012Validator(s).iter_errors(corpo)]
    confere(f"{rota} segue o contrato", erros[:3], [])

def main():
    db = servidor.Banco("teste")
    servidor.BaseHTTPRequestHandler.log_message = lambda *a: None
    threading.Thread(target=servidor.servir, args=(db, PORTA), daemon=True).start()
    for _ in range(50):
        try: urllib.request.urlopen(URL + "/"); break
        except urllib.error.URLError: time.sleep(0.1)

    print("Leitura e contrato")
    corpos = {}
    for rota, q in (("/resumo", PER), ("/serie", PER), ("/programas", dict(PER, escopo="TODOS", limite=500)), ("/programas/{id}", PER),
                    ("/programas/{id}/extrato", PER), ("/movimentacoes", dict(PER, escopo="TODOS", limite=500)),
                    ("/fluxo", dict(PER, escopo="TODOS")), ("/conferencia", {})):
        st, corpos[rota], _ = pede(rota.replace("{id}", str(QA)), **q)
        confere(f"{rota} responde 200", st, 200)
        contrato(rota, corpos[rota])
    confere("todas as rotas do contrato foram testadas", set(API["paths"]) - set(corpos), {"/exportar"})
    r = corpos["/resumo"]
    confere("cascata fecha", round(r["kpis"]["saldo_inicial"] + sum(c["valor"] for c in r["cascata"])), round(r["kpis"]["saldo_final"]))
    confere("sem datas, usa os últimos 7 dias", pede("/resumo")[1]["periodo"], PER)
    itens = corpos["/movimentacoes"]["itens"]
    confere("total de movimentações = linhas", corpos["/movimentacoes"]["total"], len(itens))
    p2 = pede("/movimentacoes", **PER, escopo="TODOS", limite=5, offset=5)[1]["itens"]
    confere("paginação", [x["lancamento_id"] for x in p2], [x["lancamento_id"] for x in itens[5:10]])
    cob = [h["cobertura_dias"] for h in pede("/programas", **PER, escopo="TODOS", limite=500, ordenar="-cobertura_dias")[1]["itens"]]
    com = [c for c in cob if c is not None]
    confere("ordenação decrescente, vazios no fim", cob, sorted(com, reverse=True) + [None] * (len(cob) - len(com)))
    confere("busca com aspas não quebra", pede("/programas", **PER, busca="' OR 1=1 --")[1]["total"], 0)

    print("Exportação")
    longo = dict(de="2025-01-01", ate="2026-11-23", escopo="TODOS")
    total = pede("/movimentacoes", **longo)[1]["total"]
    st, corpo, cab = pede("/exportar", **longo, visao="movimentacoes")
    linhas = list(csv.reader(io.StringIO(corpo.decode("utf-8-sig")), delimiter=";"))
    confere(f"CSV de movimentações completo ({total} linhas, acima de 500)", (total > 500, len(linhas) - 1), (True, total))
    confere("nome do arquivo", cab["Content-Disposition"], 'attachment; filename="saldos-movimentacoes-20250101-20261123.csv"')
    for visao, extra, n in (("programas", dict(escopo="TODOS"), corpos["/programas"]["total"]), ("extrato", dict(programa_id=QA), 9)):
        for formato in ("csv", "xlsx"):
            st, corpo, _ = pede("/exportar", **PER, visao=visao, formato=formato, **extra)
            qtd = (sum(1 for _ in csv.reader(io.StringIO(corpo.decode("utf-8-sig")), delimiter=";")) if formato == "csv"
                   else sum(1 for _ in openpyxl.load_workbook(io.BytesIO(corpo), read_only=True).active.iter_rows())) if st == 200 else 0
            confere(f"{visao} em {formato}: {n} linhas", qtd - 1, n)
    confere("fórmula em texto é neutralizada", servidor._celula_csv("descricao", "=1+1"), "'=1+1")
    limite, servidor.MAX_EXPORTAR = servidor.MAX_EXPORTAR, 10
    confere("linhas demais -> 413", pede("/exportar", **longo, visao="movimentacoes")[0], 413)
    servidor.MAX_EXPORTAR = limite

    print("Erros")
    for nome, caminho, q in (("data inválida", "/resumo", dict(de="23/11/2026")), ("data futura", "/resumo", dict(ate="2026-11-24")),
                             ("de depois de ate", "/resumo", dict(de="2026-11-23", ate="2026-11-16")), ("período acima de 3 anos", "/resumo", dict(de="2020-01-01")),
                             ("escopo", "/resumo", dict(escopo="X")), ("limite", "/programas", dict(limite="abc")), ("offset negativo", "/programas", dict(offset=-1)),
                             ("ordenar", "/programas", dict(ordenar="xyz")), ("tipo", "/movimentacoes", dict(tipo="X")), ("valor_min", "/movimentacoes", dict(valor_min="NaN")),
                             ("extrato sem programa", "/exportar", dict(visao="extrato")), ("formato", "/exportar", dict(formato="pdf"))):
        st, corpo, _ = pede(caminho, **q)
        confere(f"{nome} -> 400", (st, corpo.get("codigo") if isinstance(corpo, dict) else None), (400, "PARAMETRO"))
    for caminho in ("/programas/1234567", "/programas/1234567/extrato", "/nada"):
        confere(f"{caminho} -> 404", pede(caminho)[0], 404)
    for nome, caminho in (("data antiga demais", "/resumo?ate=0001-01-02"), ("valor gigante", "/movimentacoes?valor_min=1e999999"),
                          ("caractere nulo", "/programas?busca=%00")):
        confere(f"{nome} -> 400", pede(caminho)[0], 400)
    confere("id gigante -> 404", pede("/programas/" + "9" * 40)[0], 404)

    print("Tela")
    confere("tela em /", b"Saldos dos programas" in pede("/", prefixo="")[1])
    confere("não serve outros arquivos", pede("/../api/openapi.yaml", prefixo="")[0], 404)

    print("\nRESULTADO: " + ("TODOS OS TESTES PASSARAM" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
    sys.exit(1 if falhas else 0)

if __name__ == "__main__":
    main()
