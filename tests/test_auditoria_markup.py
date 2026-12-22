from decimal import Decimal
from pathlib import Path

import pytest

from exemplos.auditoria_markup.auditoria import (
    auditar,
    calcular_markup,
    ler_csv,
    main,
    para_decimal,
    resumo,
)

DADOS = Path(__file__).parent.parent / "exemplos" / "auditoria_markup" / "dados_exemplo.csv"


def linha(custo, preco, esperado, sku="X"):
    return {
        "catalogo": "c",
        "sku": sku,
        "custo": custo,
        "preco_venda": preco,
        "markup_esperado_pct": esperado,
    }


def test_calcular_markup_sobre_o_custo():
    assert calcular_markup(Decimal("100"), Decimal("115")) == Decimal("15")


@pytest.mark.parametrize(
    ("custo", "preco", "esperado", "status"),
    [
        ("50", "57.50", "15", "OK"),
        ("100", "100", "15", "ABAIXO"),  # markup não aplicado
        ("100", "125", "15", "ACIMA"),
        ("100", "115.40", "15", "OK"),  # dentro da tolerância de 0,5 pp
        ("100", "115.60", "15", "ACIMA"),  # logo acima da tolerância
    ],
)
def test_auditar_classifica_pelo_desvio(custo, preco, esperado, status):
    assert auditar([linha(custo, preco, esperado)])[0].status == status


@pytest.mark.parametrize(
    "registro",
    [
        linha("0", "90", "15"),  # custo zerado
        linha("abc", "1", "15"),  # texto no lugar de número
        linha("10", "-1", "15"),  # preço negativo
        linha("Infinity", "1", "15"),  # não finito
        linha("NaN", "1", "15"),
        linha("10", "12", None),  # campo vazio
        {"sku": "sem-campos"},
    ],
    ids=["custo-zero", "texto", "preco-negativo", "infinito", "nan", "vazio", "sem-campos"],
)
def test_auditar_dado_invalido_vai_para_quarentena_sem_quebrar(registro):
    achado = auditar([registro])[0]

    assert achado.status == "DADO_INVALIDO"
    assert achado.desvio_pp is None


@pytest.mark.parametrize(
    ("texto", "valor"),
    [
        ("57,50", "57.50"),
        ("1.234,56", "1234.56"),
        ("1234.56", "1234.56"),
        (" 15 ", "15"),
        ("1,234.56", "1234.56"),
    ],
)
def test_para_decimal_aceita_formatos_brasileiro_e_internacional(texto, valor):
    assert para_decimal(texto) == Decimal(valor)


@pytest.mark.parametrize(
    ("texto", "separador", "valor"),
    [
        ("1.000", ",", "1000"),
        ("1.234.567", ",", "1234567"),
        ("57.50", ",", "57.50"),
        ("1,000", ".", "1000"),
        ("57,50", ".", "57.50"),
        ("1.000", ".", "1.000"),
        ("0.500", ",", "0.500"),
        ("0,500", ".", "0.500"),
    ],
)
def test_para_decimal_usa_o_separador_do_arquivo(texto, separador, valor):
    assert para_decimal(texto, separador) == Decimal(valor)


def test_ler_csv_do_excel_brasileiro_com_bom_e_ponto_e_virgula(tmp_path):
    arquivo = tmp_path / "excel.csv"
    arquivo.write_text(
        "catalogo;sku;custo;preco_venda;markup_esperado_pct\n"
        "cat-x;SKU-1;1.000,00;1.150,00;15\n"
        "cat-x;SKU-2;100,00;100,00;15\n"
        "cat-x;SKU-3;1.000;1.150,00;15\n",
        encoding="utf-8-sig",
    )

    achados = auditar(ler_csv(str(arquivo)))

    assert [a.catalogo for a in achados] == ["cat-x", "cat-x", "cat-x"]
    assert [a.status for a in achados] == ["OK", "ABAIXO", "OK"]


def test_ler_csv_em_windows_1252_com_cabecalho_em_maiusculas(tmp_path):
    arquivo = tmp_path / "excel-antigo.csv"
    arquivo.write_bytes(
        "Catalogo;SKU;Custo;Preco_Venda;Markup_Esperado_Pct\nCatálogo Ação;SKU-1;100,00;115,00;15\n".encode(
            "cp1252"
        )
    )

    achados = auditar(ler_csv(str(arquivo)))

    assert achados[0].catalogo == "Catálogo Ação"
    assert achados[0].status == "OK"


def test_main_arquivo_vazio_sai_com_codigo_2(tmp_path, capsys):
    arquivo = tmp_path / "vazio.csv"
    arquivo.write_text("", encoding="utf-8")

    assert main(str(arquivo)) == 2
    assert "sem itens" in capsys.readouterr().err


def test_main_sem_colunas_obrigatorias_sai_com_codigo_2(tmp_path, capsys):
    arquivo = tmp_path / "outro.csv"
    arquivo.write_text("produto,valor\nx,1\n", encoding="utf-8")

    assert main(str(arquivo)) == 2
    assert "custo" in capsys.readouterr().err


def test_arquivo_de_exemplo_tem_um_caso_de_cada_tipo():
    assert resumo(auditar(ler_csv(str(DADOS)))) == {
        "OK": 3,
        "ABAIXO": 1,
        "ACIMA": 1,
        "DADO_INVALIDO": 1,
        "total": 6,
    }


def test_main_sai_com_codigo_1_quando_ha_problemas(capsys):
    assert main(str(DADOS)) == 1
    saida = capsys.readouterr().out
    assert "com problema: 3" in saida
    assert "[DADO_INVALIDO]" in saida


def test_main_sai_com_codigo_0_quando_tudo_ok(tmp_path, capsys):
    arquivo = tmp_path / "ok.csv"
    arquivo.write_text(
        "catalogo,sku,custo,preco_venda,markup_esperado_pct\nc,s,100,115,15\n", encoding="utf-8"
    )

    assert main(str(arquivo)) == 0


@pytest.mark.parametrize(("custo", "preco"), [("1e-999999", "9e999999"), ("0.01", "1e30")])
def test_valor_extremo_vai_para_quarentena_sem_derrubar_a_auditoria(custo, preco):
    linha = {"catalogo": "x", "sku": "1", "custo": custo, "preco_venda": preco, "markup_esperado_pct": "15"}

    assert auditar([linha])[0].status == "DADO_INVALIDO"
