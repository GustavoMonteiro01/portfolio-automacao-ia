"""Leitura por caminho ("contato.empresa.nome") e preenchimento de modelos JSON.

É o que permite trocar de ferramenta pela configuração, sem mudar o código.
"""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import quote

_VARIAVEL = re.compile(r"\{(\w+)\}")
_AMBIENTE = re.compile(r"\$\{(\w+)\}")
OMITIR = object()


def ler(dados: Any, caminho: str | list[str] | None) -> Any:
    """Lê um caminho com pontos. Uma lista de caminhos devolve o primeiro preenchido."""
    if caminho is None:
        return None
    if isinstance(caminho, list):
        for opcao in caminho:
            valor = ler(dados, opcao)
            if valor not in (None, "", []):
                return valor
        return None
    if caminho == "":
        return dados
    atual = dados
    for parte in caminho.split("."):
        if isinstance(atual, dict):
            atual = atual.get(parte)
        elif isinstance(atual, list) and parte.isdigit() and int(parte) < len(atual):
            atual = atual[int(parte)]
        else:
            return None
    return atual


def expandir_ambiente(texto: str) -> str:
    def trocar(m: re.Match) -> str:
        valor = os.environ.get(m.group(1))
        if valor is None:
            raise ValueError(f"Variável de ambiente ausente: {m.group(1)}")
        return valor

    return _AMBIENTE.sub(trocar, texto)


def preencher(modelo: Any, valores: dict[str, Any]) -> Any:
    """Preenche {variavel}. Campo cujo valor é None sai do resultado."""
    if isinstance(modelo, dict):
        saida = {}
        for chave, item in modelo.items():
            valor = preencher(item, valores)
            if valor is not OMITIR and not (valor == {} and item):
                saida[chave] = valor
        return saida
    if isinstance(modelo, list):
        return [v for v in (preencher(i, valores) for i in modelo) if v is not OMITIR]
    if isinstance(modelo, str):
        inteiro = _VARIAVEL.fullmatch(modelo)
        if inteiro:
            valor = valores.get(inteiro.group(1))
            return OMITIR if valor is None else valor
        # Uma única passada: o valor inserido nunca é interpretado como modelo.
        return _VARIAVEL.sub(lambda m: str(valores.get(m.group(1)) or ""), modelo)
    return modelo


def preencher_caminho(modelo: str, valores: dict[str, Any]) -> str:
    """Preenche a URL codificando cada valor."""
    return _VARIAVEL.sub(lambda m: quote(str(valores.get(m.group(1)) or ""), safe=""), modelo)
