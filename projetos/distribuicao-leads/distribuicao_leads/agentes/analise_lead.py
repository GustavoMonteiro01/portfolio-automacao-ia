"""Agente analise-lead: separa pedido novo de pedido de atendimento e resume o motivo."""

from __future__ import annotations

import json
import logging

from . import extrair_json, texto_curto

log = logging.getLogger(__name__)
_TIPOS = {"novo", "atendimento", "indefinido"}


def analisar(lead: dict, llm, prompt: str, limite_s: float) -> dict:
    """Qualquer falha devolve "indefinido", que segue o fluxo como pedido novo."""
    vazio = {"tipo_pedido": "indefinido", "resumo": "", "confianca": 0.0, "situacao": "sem_ia"}
    if llm is None:
        return vazio
    entrada = {c: lead.get(c) for c in ("motivo", "cargo", "empresa", "origem", "formulario")}
    try:
        dados = extrair_json(
            llm.completar(prompt, json.dumps(entrada, ensure_ascii=False), limite_s)
        )
        tipo = dados.get("tipo_pedido")
        confianca = dados.get("confianca")
        if tipo not in _TIPOS or isinstance(confianca, bool) or not isinstance(confianca, (int, float)):
            raise ValueError("campos fora do formato")
        if not 0 <= confianca <= 1:
            raise ValueError("confiança fora de 0 a 1")
        return {
            "tipo_pedido": tipo,
            "resumo": texto_curto(dados.get("resumo"), 300),
            "confianca": float(confianca),
            "situacao": "ok",
        }
    except Exception as erro:  # a IA nunca pode parar a entrega
        log.warning("analise-lead falhou: %s", erro)
        return {**vazio, "situacao": "falhou"}
