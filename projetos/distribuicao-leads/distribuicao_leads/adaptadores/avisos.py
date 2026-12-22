"""Canais de aviso e evento de saída para outras ferramentas."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from ..config import ConfigErro
from ..modelos import Mensagem
from .http import requisitar


class Canal(Protocol):
    nome: str

    def enviar(self, mensagem: Mensagem) -> None: ...


class CanalConsole:
    """Mostra o aviso na tela. Só para desenvolvimento: imprime dados do lead."""

    nome = "console"

    def enviar(self, mensagem: Mensagem) -> None:
        print(f"\n--- Para {mensagem.para}\n{mensagem.assunto}\n{mensagem.texto}\n---")


class CanalMemoria:
    nome = "memoria"

    def __init__(self) -> None:
        self.mensagens: list[Mensagem] = []

    def enviar(self, mensagem: Mensagem) -> None:
        self.mensagens.append(mensagem)


class CanalEmail:
    nome = "email"

    def __init__(self) -> None:
        self.host = _exigir("SMTP_HOST")
        self.porta = int(os.environ.get("SMTP_PORTA", "587"))
        self.usuario = os.environ.get("SMTP_USUARIO", "")
        self.senha = os.environ.get("SMTP_SENHA", "")
        self.remetente = _exigir("EMAIL_REMETENTE")

    def enviar(self, mensagem: Mensagem) -> None:
        email = EmailMessage()
        email["From"] = self.remetente
        email["To"] = mensagem.para
        # Quebra de linha no assunto permitiria incluir cabeçalhos.
        email["Subject"] = " ".join(mensagem.assunto.split())[:200]
        email.set_content(mensagem.texto)
        email.add_alternative(mensagem.html, subtype="html")
        contexto = ssl.create_default_context()
        if self.porta == 465:
            servidor = smtplib.SMTP_SSL(self.host, self.porta, timeout=20, context=contexto)
        else:
            servidor = smtplib.SMTP(self.host, self.porta, timeout=20)
        with servidor:
            if self.porta != 465:
                servidor.starttls(context=contexto)
            if self.usuario:
                servidor.login(self.usuario, self.senha)
            servidor.send_message(email)


class SaidaHttp:
    """POST assinado. Serve como canal de aviso (chat, automação) e como evento de saída."""

    nome = "webhook"

    def __init__(self, url: str, segredo: str):
        self.url = url
        self.segredo = segredo.encode()

    def publicar(self, evento: str, dados: dict) -> None:
        corpo = json.dumps({"evento": evento, "dados": dados}, ensure_ascii=False).encode()
        assinatura = hmac.new(self.segredo, corpo, hashlib.sha256).hexdigest()
        requisitar("Webhook de saída", "POST", self.url, {"X-Assinatura": f"sha256={assinatura}"}, corpo)

    def enviar(self, mensagem: Mensagem) -> None:
        self.publicar(
            "aviso", {"para": mensagem.para, "assunto": mensagem.assunto, "texto": mensagem.texto}
        )


def _exigir(nome: str) -> str:
    valor = os.environ.get(nome, "")
    if not valor:
        raise ConfigErro(f"Variável de ambiente ausente: {nome}")
    return valor


def criar_canais(nomes: list[str]) -> list[Canal]:
    fabricas = {
        "email": CanalEmail,
        "console": CanalConsole,
        "webhook": lambda: SaidaHttp(_exigir("AVISO_WEBHOOK_URL"), _exigir("SAIDA_SEGREDO")),
    }
    return [fabricas[nome]() for nome in nomes]


def criar_evento_saida() -> SaidaHttp | None:
    url = os.environ.get("EVENTO_SAIDA_URL", "")
    return SaidaHttp(url, _exigir("SAIDA_SEGREDO")) if url else None
