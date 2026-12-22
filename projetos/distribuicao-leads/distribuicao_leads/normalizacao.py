"""Limpeza dos campos usados como chave de busca."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlsplit

from .modelos import Lead

_SUFIXOS = {"ltda", "sa", "me", "epp", "eireli", "inc", "llc", "ltd", "corp"}


def sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def texto_chave(texto: str) -> str:
    """Minúsculas, sem acento e com espaços simples. Serve só para comparar."""
    return " ".join(sem_acento(texto).lower().split())


def normalizar_email(email: str | None) -> str | None:
    email = (email or "").strip().lower()
    return email if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) else None


def normalizar_telefone(telefone: str | None, ddi: str = "55") -> str | None:
    bruto = (telefone or "").strip()
    digitos = re.sub(r"\D", "", bruto)
    if bruto.startswith("+"):
        pass
    elif digitos.startswith("00"):
        digitos = digitos[2:]
    else:
        digitos = digitos.lstrip("0")
        if len(digitos) in (10, 11):
            digitos = ddi + digitos
    return f"+{digitos}" if 8 <= len(digitos) <= 15 else None


def normalizar_empresa(nome: str | None) -> str | None:
    base = texto_chave(nome or "").replace("s.a.", "sa").replace("s/a", "sa").replace("s.a", "sa")
    palavras = re.sub(r"[^a-z0-9 ]", " ", base).split()
    while len(palavras) > 1 and palavras[-1] in _SUFIXOS:
        palavras.pop()
    return " ".join(palavras) or None


def dominio_de(valor: str | None) -> str | None:
    """Extrai o domínio de um e-mail ou de um endereço de site."""
    valor = (valor or "").strip().lower()
    if not valor:
        return None
    if "@" in valor and "/" not in valor:
        host = valor.rsplit("@", 1)[1]
    else:
        try:
            host = urlsplit(valor if "://" in valor else f"https://{valor}").hostname or ""
        except ValueError:
            return None
    host = host.removeprefix("www.").rstrip(".")
    return host if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host) else None


def normalizar_lead(lead: Lead, dominios_genericos: set[str], ddi: str = "55") -> Lead:
    lead.email = normalizar_email(lead.email)
    lead.telefone = normalizar_telefone(lead.telefone, ddi)
    lead.empresa_normalizada = normalizar_empresa(lead.empresa)
    # O e-mail é a fonte principal do domínio; o site só entra se o e-mail for genérico.
    lead.dominio = None
    for valor in (lead.email, lead.site):
        dominio = dominio_de(valor)
        if dominio and dominio not in dominios_genericos:
            lead.dominio = dominio
            break
    return lead


def porte_numerico(valor: str | int | None, faixas: dict[str, int]) -> int | None:
    """Converte a faixa do formulário ou o número do cadastro. Desconhecido vira None."""
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return int(valor)
    chave = texto_chave(valor)
    por_chave = {texto_chave(k): v for k, v in faixas.items()}
    if chave in por_chave:
        return por_chave[chave]
    return int(chave) if chave.isdigit() else None
