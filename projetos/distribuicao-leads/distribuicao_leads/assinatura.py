"""Links assinados: aceite do executivo e decisões do gestor."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta


class TokenInvalido(ValueError):
    pass


class Assinador:
    def __init__(self, segredo: str, validade_dias: int = 7):
        if len(segredo) < 32:
            raise ValueError("SEGREDO_LINKS deve ter pelo menos 32 caracteres")
        self._segredo = segredo.encode()
        self._validade = timedelta(days=validade_dias)

    def _mac(self, corpo: str) -> str:
        return hmac.new(self._segredo, corpo.encode(), hashlib.sha256).hexdigest()

    def assinar(self, acao: str, conversao_id: int, rodada: int, agora: datetime, executivo: str = "") -> str:
        dados = {
            "a": acao, "c": conversao_id, "r": rodada, "e": executivo,
            "x": int((agora + self._validade).timestamp()),
        }
        corpo = base64.urlsafe_b64encode(json.dumps(dados).encode()).decode().rstrip("=")
        return f"{corpo}.{self._mac(corpo)}"

    def abrir(self, token: str, acao: str, agora: datetime) -> dict:
        corpo, _, mac = token.partition(".")
        if not hmac.compare_digest(self._mac(corpo).encode(), mac.encode()):
            raise TokenInvalido("link inválido")
        dados = json.loads(base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)))
        if dados["a"] != acao:
            raise TokenInvalido("link inválido")
        if dados["x"] < agora.timestamp():
            raise TokenInvalido("link vencido")
        return dados
