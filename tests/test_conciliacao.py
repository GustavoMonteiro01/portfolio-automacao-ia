from decimal import Decimal as D

import pytest

from exemplos.conciliacao.conciliacao import (
    Linha,
    conciliar,
    status_final,
    taxa_falha_por_linha,
    taxa_falha_real,
)


@pytest.fixture
def interno() -> list[Linha]:
    # T1 falhou duas vezes e deu certo na terceira; T2 ok; T3 falhou de vez; T4 ok
    return [
        Linha("T1", "falha", D("50"), 1),
        Linha("T1", "falha", D("50"), 2),
        Linha("T1", "sucesso", D("50"), 3),
        Linha("T2", "sucesso", D("100"), 1),
        Linha("T3", "falha", D("30"), 1),
        Linha("T4", "sucesso", D("80"), 1),
    ]


def test_status_final_usa_a_ultima_tentativa(interno):
    assert status_final(interno)["T1"].status == "sucesso"


@pytest.mark.parametrize("ordem_de_entrada", [0, 1])
def test_status_final_empate_e_deterministico(ordem_de_entrada):
    linhas = [Linha("T9", "falha", D("1"), 5), Linha("T9", "sucesso", D("1"), 5)]
    if ordem_de_entrada:
        linhas.reverse()

    assert status_final(linhas)["T9"].status == "sucesso"


def test_retentativas_inflam_a_taxa_contada_por_linha(interno):
    assert taxa_falha_por_linha(interno) == D(50)  # 3 de 6 linhas
    assert taxa_falha_real(interno) == D(25)  # 1 de 4 transações


def test_conciliar_separa_casadas_divergentes_e_orfas(interno):
    parceiro = {"T1": D("50"), "T2": D("90"), "T9": D("20")}

    resultado = conciliar(interno, parceiro)

    assert resultado.casadas == ["T1"]
    assert resultado.divergencia_valor == ["T2"]
    assert resultado.so_interno == ["T4"]
    assert resultado.so_parceiro == ["T9"]
    assert resultado.valor_casado == D("50")


def test_conciliar_valor_do_parceiro_em_float_nao_gera_divergencia_falsa():
    interno = [Linha("T1", "sucesso", D("50.10"), 1)]

    resultado = conciliar(interno, {"T1": 50.10})

    assert resultado.casadas == ["T1"]


def test_bases_vazias_nao_quebram():
    assert taxa_falha_real([]) == 0
    assert taxa_falha_por_linha([]) == 0
    resultado = conciliar([], {})
    assert (resultado.casadas, resultado.so_parceiro) == ([], [])
