"""Contrato do modelo de IA. Funciona com qualquer provedor que tenha API HTTP em JSON."""

from __future__ import annotations

from typing import Protocol

from ..modelo_dados import expandir_ambiente, ler, preencher
from .http import ErroExterno, requisitar


class LLM(Protocol):
    def completar(self, sistema: str, usuario: str, limite_s: float) -> str: ...


class LLMHttp:
    """Provedor descrito em config/llm.json: endereço, cabeçalhos, corpo e onde ler a resposta."""

    def __init__(self, dados: dict):
        self.url = expandir_ambiente(dados["url"])
        self.cabecalhos = {k: expandir_ambiente(v) for k, v in dados.get("cabecalhos", {}).items()}
        self.modelo = expandir_ambiente(dados["modelo"])
        self.corpo = dados["corpo"]
        self.resposta = dados["resposta"]

    def completar(self, sistema: str, usuario: str, limite_s: float) -> str:
        corpo = preencher(
            self.corpo, {"modelo": self.modelo, "sistema": sistema, "usuario": usuario}
        )
        dados = requisitar("Modelo de IA", "POST", self.url, self.cabecalhos, corpo, limite_s)
        texto = ler(dados, self.resposta)
        if not isinstance(texto, str):
            raise ErroExterno("Modelo de IA", "resposta sem texto no caminho configurado")
        return texto
