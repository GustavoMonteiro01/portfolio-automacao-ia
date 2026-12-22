from datetime import datetime
from decimal import Decimal

import pytest

from exemplos.conciliacao.conciliacao import Linha, status_final
from exemplos.sql.kpis import consultar, criar_base, main, popular


@pytest.fixture
def base():
    conexao = criar_base()
    popular(conexao, pedidos=300, seed=7)
    yield conexao
    conexao.close()


def test_status_final_em_sql_bate_com_o_python(base):
    _, sql = consultar(base, "status_final")
    tentativas = base.execute("SELECT pedido_id, status, tentativa_em FROM fato_tentativa_emissao").fetchall()
    linhas = [
        Linha(str(pedido), status, Decimal("0"), int(datetime.fromisoformat(quando).timestamp()))
        for pedido, status, quando in tentativas
    ]

    python = {chave: linha.status for chave, linha in status_final(linhas).items()}

    assert {str(pedido): status for pedido, status, _ in sql} == python


def test_taxa_por_linha_e_sempre_maior_ou_igual_a_real(base):
    _, linhas = consultar(base, "kpi_falha_por_parceiro")

    assert linhas
    for _, _, _, real, por_linha in linhas:
        assert por_linha >= real


def test_regras_de_qualidade_nao_tem_violacoes(base):
    _, linhas = consultar(base, "qualidade_dados")

    assert {regra: qtd for regra, qtd in linhas} == {
        "tentativa sem pedido": 0,
        "tentativa antes do pedido": 0,
        "resgate sem voucher emitido": 0,
        "resgate antes da emissão": 0,
    }


def test_regra_de_qualidade_detecta_resgate_sem_voucher(base):
    pedido_sem_emissao = base.execute(
        "SELECT pedido_id FROM fato_pedido WHERE pedido_id NOT IN "
        "(SELECT pedido_id FROM fato_tentativa_emissao WHERE status = 'sucesso') LIMIT 1"
    ).fetchone()
    assert pedido_sem_emissao, "a base de teste precisa de ao menos um pedido sem emissão"
    base.execute("INSERT INTO fato_resgate VALUES (?, '2026-03-01T00:00:00')", pedido_sem_emissao)

    _, linhas = consultar(base, "qualidade_dados")

    assert dict(linhas)["resgate sem voucher emitido"] == 1


def test_funil_nao_tem_mais_resgates_que_emissoes(base):
    _, linhas = consultar(base, "funil_resgate")

    for _, pedidos, emitidos, resgatados, _ in linhas:
        assert pedidos >= emitidos >= resgatados


def test_tempo_de_emissao_e_positivo(base):
    _, linhas = consultar(base, "tempo_emissao")

    assert all(medio > 0 and maximo >= medio for _, _, medio, maximo in linhas)


def test_dados_sinteticos_sao_reproduziveis():
    a, b = criar_base(), criar_base()
    popular(a, pedidos=50, seed=1)
    popular(b, pedidos=50, seed=1)

    try:
        assert consultar(a, "kpi_falha_por_parceiro") == consultar(b, "kpi_falha_por_parceiro")
    finally:
        a.close()
        b.close()


def test_main_grava_base_e_sai_com_zero(tmp_path, capsys):
    destino = tmp_path / "base.db"

    assert main(["--salvar", str(destino)]) == 0
    assert main(["--salvar", str(destino)]) == 0  # rodar de novo substitui a base
    assert destino.exists()
    assert "Falha de emissão por parceiro" in capsys.readouterr().out
