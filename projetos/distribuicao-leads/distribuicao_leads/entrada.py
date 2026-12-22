"""Converte o webhook de qualquer ferramenta para o formato interno de lead."""

from __future__ import annotations

import hashlib
import json
from dataclasses import fields

from .modelo_dados import ler
from .modelos import Lead

_CAMPOS = {f.name for f in fields(Lead)} - {"dominio", "empresa_normalizada"}


class EntradaInvalida(ValueError):
    pass


class Mapeamento:
    """Um item de config/entradas.json."""

    def __init__(self, nome: str, dados: dict):
        self.nome = nome
        self.cabecalho_token = dados["cabecalho_token"]
        self.variavel_token = dados["variavel_token"]
        self.aceitar: dict[str, list] = dados.get("aceitar", {})
        self.chave: list[str] = dados["chave"]
        self.campos: dict = dados["campos"]
        if set(self.campos) - _CAMPOS:
            raise ValueError(f"Entrada {nome}: campos desconhecidos {set(self.campos) - _CAMPOS}")

    def interessa(self, corpo: dict) -> bool:
        return all(ler(corpo, caminho) in valores for caminho, valores in self.aceitar.items())

    def converter(self, corpo: dict) -> tuple[str, Lead]:
        dados = {}
        for campo, caminho in self.campos.items():
            valor = ler(corpo, caminho)
            if isinstance(valor, (str, int, float)) and not isinstance(valor, bool):
                dados[campo] = str(valor).strip()[:2000] or None
        lead = Lead(**dados)
        if not lead.email and not lead.telefone:
            raise EntradaInvalida("lead sem e-mail e sem telefone")
        return self._chave(corpo), lead

    def _chave(self, corpo: dict) -> str:
        partes = [ler(corpo, caminho) for caminho in self.chave]
        if any(p in (None, "") for p in partes):
            # Sem identificador completo, o próprio conteúdo vira a chave.
            partes = [json.dumps(corpo, sort_keys=True, ensure_ascii=False)]
        texto = json.dumps([self.nome, *partes], ensure_ascii=False)
        return hashlib.sha256(texto.encode()).hexdigest()
