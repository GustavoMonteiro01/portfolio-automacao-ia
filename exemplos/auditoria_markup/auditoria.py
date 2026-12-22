"""Auditoria de markup por catálogo (exemplo do case 03).

Lê um CSV de produtos com custo, preço de venda e o markup esperado do
catálogo, calcula o markup aplicado e aponta o que está fora da tolerância.
Aceita o CSV exportado pelo Excel brasileiro (separador ";", vírgula decimal,
milhar com ponto, BOM no início, UTF-8 ou Windows-1252) e cabeçalho em qualquer caixa.

Uso:
    python -m exemplos.auditoria_markup.auditoria exemplos/auditoria_markup/dados_exemplo.csv

Código de saída: 0 sem problemas, 1 com itens fora da regra (útil em rotina agendada),
2 quando o arquivo não pode ser auditado (vazio ou sem as colunas esperadas).
"""

from __future__ import annotations

import contextlib
import csv
import io
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal

TOLERANCIA_PP = Decimal("0.5")  # pontos percentuais
COLUNAS_NUMERICAS = ("custo", "preco_venda", "markup_esperado_pct")
COLUNAS = ("catalogo", "sku", *COLUNAS_NUMERICAS)
CODIFICACOES = ("utf-8-sig", "cp1252", "latin-1")  # latin-1 nunca falha: é o último recurso
# Número só com separador de milhar, ex.: "1.000" (padrão BR) ou "1,000" (padrão internacional).
# O primeiro grupo não começa com zero: "0.500" é meio, não quinhentos.
SO_MILHAR = {
    ",": re.compile(r"^[+-]?[1-9]\d{0,2}(\.\d{3})+$"),
    ".": re.compile(r"^[+-]?[1-9]\d{0,2}(,\d{3})+$"),
}
Status = Literal["OK", "ABAIXO", "ACIMA", "DADO_INVALIDO"]


@dataclass(frozen=True)
class Achado:
    catalogo: str
    sku: str
    markup_esperado: Decimal | None
    markup_aplicado: Decimal | None
    status: Status

    @property
    def desvio_pp(self) -> Decimal | None:
        if self.markup_aplicado is None or self.markup_esperado is None:
            return None
        return self.markup_aplicado - self.markup_esperado


def para_decimal(valor: object, separador_decimal: str | None = None) -> Decimal:
    """Converte texto numérico em Decimal finito.

    ``separador_decimal`` vem do formato do arquivo ("," no CSV com ";" do Excel BR).
    Sem ele, o separador que aparece por último é o decimal: '1.234,56' e '1,234.56'
    viram 1234.56. Com "," informado, '1.000' é mil, e não um.
    """
    if not isinstance(valor, str):
        raise ValueError("valor ausente")
    texto = valor.strip().replace("\u00a0", "").replace(" ", "")
    if separador_decimal is None:
        separador_decimal = "," if texto.rfind(",") > texto.rfind(".") else "."
    outro = "." if separador_decimal == "," else ","
    if separador_decimal in texto or SO_MILHAR[separador_decimal].match(texto):
        texto = texto.replace(outro, "").replace(separador_decimal, ".")
    else:  # o arquivo usa o outro separador como decimal, ex.: "57.50" num CSV com ";"
        texto = texto.replace(outro, ".")
    numero = Decimal(texto)
    if not numero.is_finite():
        raise ValueError("valor não finito")
    return numero


def calcular_markup(custo: Decimal, preco: Decimal) -> Decimal:
    """Markup em % sobre o custo: (preço / custo - 1) * 100."""
    if custo <= 0:
        raise ValueError("custo deve ser maior que zero")
    if preco < 0:
        raise ValueError("preço não pode ser negativo")
    return ((preco / custo) - 1) * 100


def auditar(linhas: Iterable[dict], tolerancia_pp: Decimal = TOLERANCIA_PP) -> list[Achado]:
    achados = []
    for linha in linhas:
        catalogo = (linha.get("catalogo") or "?").strip()
        sku = (linha.get("sku") or "?").strip()
        try:
            esperado = para_decimal(linha.get("markup_esperado_pct"))
            aplicado = calcular_markup(
                para_decimal(linha.get("custo")), para_decimal(linha.get("preco_venda"))
            )
            exibido = aplicado.quantize(Decimal("0.01"))  # estoura se o número for grande demais
        except (ArithmeticError, ValueError):  # InvalidOperation e Overflow são ArithmeticError
            achados.append(Achado(catalogo, sku, None, None, "DADO_INVALIDO"))
            continue
        desvio = aplicado - esperado
        status: Status
        if abs(desvio) <= tolerancia_pp:
            status = "OK"
        elif desvio < 0:
            status = "ABAIXO"
        else:
            status = "ACIMA"
        achados.append(Achado(catalogo, sku, esperado, exibido, status))
    return achados


def resumo(achados: list[Achado]) -> dict[str, int]:
    contagem = {"OK": 0, "ABAIXO": 0, "ACIMA": 0, "DADO_INVALIDO": 0}
    for achado in achados:
        contagem[achado.status] += 1
    contagem["total"] = len(achados)
    return contagem


def _ler_texto(caminho: str) -> str:
    with open(caminho, "rb") as arquivo:
        bruto = arquivo.read()
    for codificacao in CODIFICACOES:
        try:
            return bruto.decode(codificacao)
        except UnicodeDecodeError:
            continue
    raise AssertionError("latin-1 decodifica qualquer byte")  # pragma: no cover


def ler_csv(caminho: str) -> list[dict]:
    """Lê CSV com ',' ou ';', com ou sem BOM, em UTF-8 ou Windows-1252.

    Devolve as linhas com cabeçalho em minúsculas e os números já no formato
    canônico ("1150.00"). Valor que não é número fica como veio, e a auditoria
    o coloca em quarentena.
    """
    texto = _ler_texto(caminho)
    cabecalho = texto.splitlines()[0] if texto else ""
    delimitador = ";" if cabecalho.count(";") > cabecalho.count(",") else ","
    separador_decimal = "," if delimitador == ";" else "."
    linhas = []
    for bruta in csv.DictReader(io.StringIO(texto, newline=""), delimiter=delimitador):
        linha = {(k or "").strip().lower(): v.strip() if isinstance(v, str) else v for k, v in bruta.items()}
        for coluna in COLUNAS_NUMERICAS:
            with contextlib.suppress(InvalidOperation, ValueError):  # inválido segue para a quarentena
                linha[coluna] = str(para_decimal(linha.get(coluna), separador_decimal))
        linhas.append(linha)
    return linhas


def main(caminho: str) -> int:
    linhas = ler_csv(caminho)
    if not linhas:
        print("Arquivo sem itens para auditar.", file=sys.stderr)
        return 2
    faltando = [c for c in COLUNAS if c not in linhas[0]]
    if faltando:
        print(f"Colunas obrigatórias ausentes: {', '.join(faltando)}", file=sys.stderr)
        return 2
    achados = auditar(linhas)
    problemas = [a for a in achados if a.status != "OK"]
    print(f"Itens auditados: {len(achados)} | com problema: {len(problemas)}")
    for a in problemas:
        if a.status == "DADO_INVALIDO":
            print(f"  [{a.status}] {a.catalogo} / {a.sku}: custo, preço ou markup esperado inválido")
            continue
        print(
            f"  [{a.status}] {a.catalogo} / {a.sku}: esperado {a.markup_esperado}% | "
            f"aplicado {a.markup_aplicado}% | desvio {a.desvio_pp:+.2f} pp"
        )
    return 1 if problemas else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
