"""Formatos internos. Todo adaptador converte a ferramenta externa para estes tipos."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime


@dataclass
class Lead:
    email: str | None = None
    telefone: str | None = None
    nome: str | None = None
    cargo: str | None = None
    empresa: str | None = None
    site: str | None = None
    porte: str | None = None
    motivo: str | None = None
    origem: str | None = None
    formulario: str | None = None
    # Preenchidos pela normalização:
    dominio: str | None = None  # só domínio corporativo; genérico vira None
    empresa_normalizada: str | None = None

    def dicionario(self) -> dict:
        return asdict(self)


@dataclass
class Contato:
    id: str
    nome: str | None = None
    empresa_id: str | None = None
    dono_id: str | None = None


@dataclass
class Empresa:
    id: str
    nome: str
    dono_id: str | None = None
    status: str | None = None
    porte: str | int | None = None
    dominios: list[str] = field(default_factory=list)


@dataclass
class Oportunidade:
    id: str
    dono_id: str | None = None
    criada_em: datetime | None = None
    link: str | None = None


@dataclass
class Identificacao:
    situacao: str  # "nova", "identificada" ou "conflito"
    empresa_id: str | None = None
    candidatos: list[dict] = field(default_factory=list)
    chaves: dict[str, list[str]] = field(default_factory=dict)
    contato_id: str | None = None
    contato_dono_id: str | None = None
    confianca: float = 0.0
    motivo: str = ""

    def dicionario(self) -> dict:
        return asdict(self)


@dataclass
class Documento:
    """Texto coletado por uma fonte do agente de pesquisa."""

    fonte: str
    url: str | None
    texto: str


@dataclass
class Mensagem:
    para: str
    assunto: str
    texto: str
    html: str
