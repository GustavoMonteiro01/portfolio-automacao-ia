import sqlite3
import urllib.request

import pytest

from exemplos.api_coleta import demo
from exemplos.api_coleta.api_falsa import CORTAR, rotas_de_exemplo, servidor
from exemplos.api_coleta.armazem import ArmazemDeDocumentos
from exemplos.api_coleta.cliente import ErroDeApi, _RedirecionaSoNoMesmoServidor, buscar_json, coletar_paginas


@pytest.fixture
def esperas():
    """Registra as esperas pedidas pelo cliente, sem dormir de verdade."""
    registro: list[float] = []
    return registro


def test_buscar_json_repete_falha_temporaria_e_respeita_retry_after(esperas):
    rotas = {"/x": [(503, {}, {"Retry-After": "2"}), (429, {}, {}), (200, {"ok": True}, {})]}
    with servidor(rotas) as base:
        resposta = buscar_json(f"{base}/x", tentativas=3, espera_base=0.5, dormir=esperas.append)

    assert resposta == {"ok": True}
    assert esperas == [2.0, 1.0]  # Retry-After na 1ª; exponencial (0,5 x 2) na 2ª


@pytest.mark.parametrize("status", [400, 401, 404])
def test_buscar_json_nao_insiste_em_erro_definitivo(status, esperas):
    with servidor({"/x": [(status, {"erro": "x"}, {})]}) as base, pytest.raises(ErroDeApi) as erro:
        buscar_json(f"{base}/x", dormir=esperas.append)

    assert erro.value.status == status
    assert esperas == []


def test_buscar_json_desiste_depois_das_tentativas(esperas):
    with servidor({"/x": [(500, {}, {})]}) as base, pytest.raises(ErroDeApi, match="após 3 tentativas"):
        buscar_json(f"{base}/x", tentativas=3, dormir=esperas.append)

    assert len(esperas) == 2


def test_buscar_json_resposta_que_nao_e_json_vira_erro_de_api(esperas):
    with servidor({"/x": [(200, b"<html>manutencao</html>", {})]}) as base, pytest.raises(ErroDeApi):
        buscar_json(f"{base}/x", dormir=esperas.append)


def test_buscar_json_falha_de_rede_e_repetida_e_depois_desiste(esperas):
    with pytest.raises(ErroDeApi, match="falha de rede"):
        buscar_json("http://127.0.0.1:9/nada", tentativas=2, timeout=1, dormir=esperas.append)

    assert len(esperas) == 1


@pytest.mark.parametrize(
    "falha",
    [(CORTAR, b"", {}), (200, b'{"ok": tr', {"Content-Length": "999"})],
    ids=["conexao-cortada-sem-resposta", "resposta-cortada-no-meio"],
)
def test_buscar_json_repete_conexao_cortada(falha, esperas):
    with servidor({"/x": [falha, (200, {"ok": True}, {})]}) as base:
        assert buscar_json(f"{base}/x", dormir=esperas.append) == {"ok": True}

    assert len(esperas) == 1


@pytest.mark.parametrize("retry_after", ["²", "1.5", "Wed, 21 Oct 2026 07:28:00 GMT"])
def test_retry_after_fora_do_formato_usa_espera_exponencial(retry_after, esperas):
    with servidor({"/x": [(503, {}, {"Retry-After": retry_after}), (200, [], {})]}) as base:
        buscar_json(f"{base}/x", espera_base=0.5, dormir=esperas.append)

    assert esperas == [0.5]


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://exemplo.com/x", "exemplo.com/x"])
def test_buscar_json_so_aceita_http_e_https(url):
    with pytest.raises(ErroDeApi, match="só http"):
        buscar_json(url)


@pytest.mark.parametrize("proxima", ["file:///etc/passwd", "http://outro-servidor.exemplo/p2"])
def test_coletar_paginas_nao_segue_proxima_para_fora_do_servidor(proxima, esperas):
    rotas = {"/p1": [(200, {"dados": [{"id": 1}], "proxima": proxima}, {})]}
    with servidor(rotas) as base, pytest.raises(ErroDeApi, match="outro servidor"):
        list(coletar_paginas(f"{base}/p1", dormir=esperas.append))


def test_redirecionamento_no_mesmo_servidor_e_seguido(esperas):
    rotas = {"/antigo": [(302, b"", {"Location": "/novo"})], "/novo": [(200, {"ok": True}, {})]}
    with servidor(rotas) as base:
        assert buscar_json(f"{base}/antigo", dormir=esperas.append) == {"ok": True}


@pytest.mark.parametrize("destino", ["http://outro-servidor.exemplo/x", "ftp://exemplo.com/x"])
def test_redirecionamento_para_fora_do_servidor_e_recusado(destino, esperas):
    with (
        servidor({"/x": [(302, b"", {"Location": destino})]}) as base,
        pytest.raises(ErroDeApi, match="recusado"),
    ):
        buscar_json(f"{base}/x", dormir=esperas.append)
    assert esperas == []


def test_buscar_json_exige_ao_menos_uma_tentativa():
    with pytest.raises(ValueError):
        buscar_json("http://127.0.0.1:9/nada", tentativas=0)


def test_espera_exponencial_tem_teto(esperas):
    with servidor({"/x": [(503, {}, {"Retry-After": "999"})]}) as base, pytest.raises(ErroDeApi):
        buscar_json(f"{base}/x", tentativas=2, dormir=esperas.append)

    assert esperas == [30.0]


def test_coletar_paginas_segue_o_campo_proxima_e_devolve_todos_os_itens(esperas):
    with servidor(rotas_de_exemplo()) as base:
        itens = list(coletar_paginas(f"{base}/pedidos?pagina=1", dormir=esperas.append))

    assert [i["id"] for i in itens] == [f"P{n:03d}" for n in range(1, 13)]
    assert esperas == [1.0]  # a 1ª página respondeu 503 uma vez


def test_coletar_paginas_detecta_laco(esperas):
    rotas = {
        "/a": [(200, {"dados": [], "proxima": "/b"}, {})],
        "/b": [(200, {"dados": [], "proxima": "/a"}, {})],
    }
    with servidor(rotas) as base, pytest.raises(ErroDeApi, match="laço"):
        list(coletar_paginas(f"{base}/a", dormir=esperas.append))


def test_coletar_paginas_respeita_o_limite_de_paginas(esperas):
    rotas = {f"/p{n}": [(200, {"dados": [{"id": n}], "proxima": f"/p{n + 1}"}, {})] for n in range(5)}
    with servidor(rotas) as base, pytest.raises(ErroDeApi, match="mais de 3"):
        list(coletar_paginas(f"{base}/p0", max_paginas=3, dormir=esperas.append))


@pytest.mark.parametrize("pagina", [[1, 2], {"itens": []}, {"dados": "x"}])
def test_coletar_paginas_recusa_formato_inesperado(pagina, esperas):
    with servidor({"/x": [(200, pagina, {})]}) as base, pytest.raises(ErroDeApi, match="formato"):
        list(coletar_paginas(f"{base}/x", dormir=esperas.append))


@pytest.fixture
def armazem():
    with ArmazemDeDocumentos() as banco:
        yield banco


def test_salvar_e_idempotente_pelo_id(armazem):
    armazem.salvar("pedidos", {"id": "P1", "status": "pendente"})
    armazem.salvar("pedidos", {"id": "P1", "status": "sucesso"})

    assert armazem.contar("pedidos") == 1
    assert armazem.buscar("pedidos") == [{"id": "P1", "status": "sucesso"}]


def test_colecoes_sao_separadas(armazem):
    armazem.salvar("pedidos", {"id": "1"})
    armazem.salvar("vouchers", {"id": "1"})

    assert armazem.contar("pedidos") == armazem.contar("vouchers") == 1


def test_buscar_filtra_por_campo_inclusive_aninhado(armazem):
    armazem.salvar("pedidos", {"id": "P1", "status": "falha", "cliente": {"uf": "SP"}})
    armazem.salvar("pedidos", {"id": "P2", "status": "falha", "cliente": {"uf": "RJ"}})
    armazem.salvar("pedidos", {"id": "P3", "status": "sucesso", "cliente": {"uf": "SP"}})

    resultado = armazem.buscar("pedidos", status="falha", **{"cliente.uf": "SP"})

    assert [d["id"] for d in resultado] == ["P1"]


def test_contar_por_agrupa_e_marca_documento_sem_o_campo(armazem):
    armazem.salvar("pedidos", {"id": "P1", "status": "falha"})
    armazem.salvar("pedidos", {"id": "P2", "status": "falha"})
    armazem.salvar("pedidos", {"id": "P3"})

    assert armazem.contar_por("pedidos", "status") == {"(sem valor)": 1, "falha": 2}


@pytest.mark.parametrize("campo", ["status') OR 1=1 --", "$.status", "a..b", ""])
def test_nome_de_campo_fora_do_padrao_e_recusado(armazem, campo):
    with pytest.raises(ValueError, match="campo inválido"):
        armazem.contar_por("pedidos", campo)


@pytest.mark.parametrize(
    "documento", [{"status": "x"}, {"id": ""}, {"id": None}, {"id": ["a"]}, ["nao-e-objeto"]]
)
def test_documento_sem_id_utilizavel_e_recusado(armazem, documento):
    with pytest.raises(ValueError):
        armazem.salvar("pedidos", documento)


def test_corpo_que_nao_e_json_e_barrado_pelo_banco(armazem):
    with pytest.raises(sqlite3.IntegrityError):
        armazem.conexao.execute("INSERT INTO documentos VALUES ('pedidos', 'X', '2026-01-01', 'nao-e-json')")


def test_demo_coleta_e_guarda_os_pedidos(monkeypatch, capsys):
    monkeypatch.setattr("time.sleep", lambda _: None)

    assert demo.main() == 0
    saida = capsys.readouterr().out
    assert "Pedidos guardados: 12" in saida
    assert "'falha': 3" in saida


def test_redirecionamento_nao_rebaixa_https_para_http():
    pedido = urllib.request.Request("https://api.exemplo/x")

    with pytest.raises(ErroDeApi, match="recusado"):
        _RedirecionaSoNoMesmoServidor().redirect_request(pedido, None, 302, "", {}, "http://api.exemplo/x")


@pytest.mark.parametrize("corpo", [b"[" * 100_000, b"1" * 5000], ids=["aninhado-demais", "numero-gigante"])
def test_json_extremo_vira_erro_de_api(corpo):
    with servidor({"/x": [(200, corpo, {})]}) as base, pytest.raises(ErroDeApi):
        buscar_json(f"{base}/x")
