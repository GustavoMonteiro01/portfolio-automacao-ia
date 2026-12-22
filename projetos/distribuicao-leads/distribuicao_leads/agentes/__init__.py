"""Agentes de IA. Eles classificam e informam; quem escolhe o executivo é a regra."""

from __future__ import annotations

import json


def extrair_json(texto: str) -> dict:
    """Lê o primeiro objeto JSON da resposta, mesmo com texto em volta."""
    decodificador = json.JSONDecoder()
    posicao = texto.find("{")
    while posicao != -1:
        try:
            objeto, _ = decodificador.raw_decode(texto, posicao)
            if isinstance(objeto, dict):
                return objeto
        except ValueError:
            pass
        posicao = texto.find("{", posicao + 1)
    raise ValueError("resposta sem JSON")


def texto_curto(valor, limite: int) -> str:
    return " ".join(valor.split())[:limite] if isinstance(valor, str) else ""
