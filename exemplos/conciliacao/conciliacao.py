"""Conciliação entre a base interna e o relatório de um parceiro (exemplo do case 04).

Dois cuidados que mudam o resultado:
1. Grão: a base interna pode ter várias linhas por transação (retentativas).
   Só o status FINAL de cada transação conta; contar linhas infla a taxa de falha.
2. O cruzamento é feito por uma chave única (ID da transação no parceiro),
   e o valor é conferido depois de casar as chaves.

A mesma regra de status final está em SQL em ``exemplos/sql/consultas/status_final.sql``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

PRIORIDADE_NO_EMPATE = {"sucesso": 1, "falha": 0}


@dataclass(frozen=True)
class Linha:
    chave: str
    status: str
    valor: Decimal
    ordem: int  # posição/horário da tentativa; maior = mais recente


def status_final(linhas: Iterable[Linha]) -> dict[str, Linha]:
    """Mantém a tentativa mais recente de cada chave.

    Empate na ordem (mesmo horário) é resolvido de forma determinística:
    'sucesso' vence 'falha', independente da ordem de entrada.
    """
    finais: dict[str, Linha] = {}
    for linha in linhas:
        atual = finais.get(linha.chave)
        criterio_novo = (linha.ordem, PRIORIDADE_NO_EMPATE.get(linha.status, -1))
        if atual is None or criterio_novo > (atual.ordem, PRIORIDADE_NO_EMPATE.get(atual.status, -1)):
            finais[linha.chave] = linha
    return finais


def _percentual(parte: int, total: int) -> Decimal:
    return Decimal(parte) / Decimal(total) * 100 if total else Decimal("0")


def taxa_falha_por_linha(linhas: list[Linha]) -> Decimal:
    """Taxa ingênua: conta cada tentativa como uma transação (grão errado)."""
    return _percentual(sum(1 for linha in linhas if linha.status == "falha"), len(linhas))


def taxa_falha_real(linhas: list[Linha]) -> Decimal:
    """Taxa correta: uma transação = uma linha, pelo status final."""
    finais = status_final(linhas)
    return _percentual(sum(1 for linha in finais.values() if linha.status == "falha"), len(finais))


def _como_decimal(valor: Decimal | float | int | str) -> Decimal:
    # str() evita que 50.10 (float) vire 50.0999999... e gere divergência falsa
    return valor if isinstance(valor, Decimal) else Decimal(str(valor))


@dataclass
class Resultado:
    casadas: list[str]
    divergencia_valor: list[str]
    so_interno: list[str]
    so_parceiro: list[str]
    valor_casado: Decimal


def conciliar(interno: list[Linha], parceiro: Mapping[str, Decimal | float | int | str]) -> Resultado:
    """Compara transações concluídas na base interna com o relatório do parceiro."""
    concluidas = {k: linha for k, linha in status_final(interno).items() if linha.status == "sucesso"}
    valores_parceiro = {k: _como_decimal(v) for k, v in parceiro.items()}
    casadas, divergentes = [], []
    valor_casado = Decimal("0")
    for chave, linha in concluidas.items():
        if chave not in valores_parceiro:
            continue
        if linha.valor == valores_parceiro[chave]:
            casadas.append(chave)
            valor_casado += linha.valor
        else:
            divergentes.append(chave)
    return Resultado(
        casadas=sorted(casadas),
        divergencia_valor=sorted(divergentes),
        so_interno=sorted(set(concluidas) - set(valores_parceiro)),
        so_parceiro=sorted(set(valores_parceiro) - set(concluidas)),
        valor_casado=valor_casado,
    )
