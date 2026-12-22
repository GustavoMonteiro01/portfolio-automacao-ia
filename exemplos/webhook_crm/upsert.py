"""Regra de criar ou atualizar oportunidade a partir de um evento de lead (case 02).

Exemplo didático: o "CRM" é um repositório em memória e o controle de
idempotência também fica em memória. Em produção, os dois ficariam no banco,
com restrição de chave única em ``event_id`` (ver "Decisões e limites" no README).

Fluxo de um evento:
1. Verifica a assinatura HMAC-SHA256 do corpo bruto e lê o JSON desse mesmo corpo.
2. Valida o payload: campos obrigatórios, tipos, evento conhecido e data plausível.
3. Ignora evento repetido (mesmo ``event_id``).
4. Normaliza o e-mail (minúsculas, sem espaços).
5. Procura oportunidade aberta do mesmo e-mail dentro da janela de dias.
6. Atualiza a existente ou cria uma nova.
7. Evento mais antigo que o último aplicado não faz a etapa voltar.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Literal, TypedDict

log = logging.getLogger(__name__)

JANELA_PADRAO_DIAS = 30
TOLERANCIA_RELOGIO = timedelta(minutes=5)  # diferença aceita entre o relógio do remetente e o nosso
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EVENT_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")

ETAPA_POR_EVENTO = {
    "lead_criado": "Novo",
    "lead_qualificado": "Qualificado",
    "reuniao_agendada": "Reunião agendada",
    "lead_descartado": "Descartado pela IA",
}


class PayloadInvalido(ValueError):
    """Payload sem os campos mínimos, com tipo errado ou com evento desconhecido."""


class AssinaturaInvalida(ValueError):
    """O corpo da requisição não foi assinado com o segredo combinado."""


class Resultado(TypedDict):
    acao: Literal["criada", "atualizada", "ignorada"]
    oportunidade_id: int | None
    motivo: str


@dataclass
class Oportunidade:
    id: int
    email: str
    nome: str
    etapa: str
    origem: str
    criada_em: datetime
    atualizada_em: datetime
    ultimo_evento_em: datetime
    aberta: bool = True
    historico: list[str] = field(default_factory=list)


class CrmEmMemoria:
    """Substituto simples do CRM para testes e demonstração."""

    def __init__(self) -> None:
        self._oportunidades: dict[int, Oportunidade] = {}
        self._proximo_id = 1

    def buscar_aberta_por_email(self, email: str, desde: datetime) -> Oportunidade | None:
        candidatas = [
            o
            for o in self._oportunidades.values()
            if o.email == email and o.aberta and o.atualizada_em >= desde
        ]
        return max(candidatas, key=lambda o: o.atualizada_em, default=None)

    def criar(
        self, email: str, nome: str, etapa: str, origem: str, quando: datetime, evento_em: datetime
    ) -> Oportunidade:
        op = Oportunidade(self._proximo_id, email, nome, etapa, origem, quando, quando, evento_em)
        self._oportunidades[op.id] = op
        self._proximo_id += 1
        return op

    def todas(self) -> list[Oportunidade]:
        return list(self._oportunidades.values())


def assinar(corpo: bytes, segredo: str) -> str:
    """Assinatura que o remetente envia no cabeçalho (hex do HMAC-SHA256 do corpo)."""
    return hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()


def verificar_assinatura(corpo: bytes, assinatura: object, segredo: str) -> None:
    """Compara em tempo constante; levanta AssinaturaInvalida se não bater."""
    if not isinstance(assinatura, str) or not assinatura:
        raise AssinaturaInvalida("assinatura ausente")
    esperada = assinar(corpo, segredo).encode()
    if not hmac.compare_digest(esperada, assinatura.strip().lower().encode("utf-8", "replace")):
        raise AssinaturaInvalida("assinatura do webhook não confere")


def _event_id(payload: dict) -> str:
    valor = _texto_obrigatorio(payload, "event_id")
    if not EVENT_ID_RE.match(valor):  # evita quebra de linha e lixo no log
        raise PayloadInvalido("event_id com caracteres não permitidos ou longo demais")
    return valor


def _texto_obrigatorio(payload: dict, campo: str) -> str:
    valor = payload.get(campo)
    if isinstance(valor, int) and not isinstance(valor, bool):
        valor = str(valor)
    if not isinstance(valor, str) or not valor.strip():
        raise PayloadInvalido(f"campo obrigatório ausente ou inválido: {campo}")
    return valor.strip()


def normalizar_email(email: object) -> str:
    if not isinstance(email, str) or not EMAIL_RE.match(email.strip()):
        raise PayloadInvalido("e-mail ausente ou inválido")
    return email.strip().lower()


def _data_do_evento(payload: dict, recebido_em: datetime) -> datetime:
    bruto = payload.get("ocorrido_em")
    if bruto is None:
        return recebido_em
    if not isinstance(bruto, str):
        raise PayloadInvalido("ocorrido_em deve ser texto ISO 8601")
    try:
        data = datetime.fromisoformat(bruto.replace("Z", "+00:00"))
    except ValueError as erro:
        raise PayloadInvalido("ocorrido_em fora do formato ISO 8601") from erro
    data = data if data.tzinfo else data.replace(tzinfo=timezone.utc)
    if data > recebido_em + TOLERANCIA_RELOGIO:  # data no futuro congelaria a etapa
        raise PayloadInvalido("ocorrido_em está no futuro")
    return data


def _como_utc(agora: datetime | None) -> datetime:
    if agora is None:
        return datetime.now(timezone.utc)
    return agora if agora.tzinfo else agora.replace(tzinfo=timezone.utc)


def mascarar_email(email: str) -> str:
    usuario, _, dominio = email.partition("@")
    return f"{usuario[:2]}***@{dominio}"


class ProcessadorDeEventos:
    def __init__(
        self, crm: CrmEmMemoria, janela_dias: int = JANELA_PADRAO_DIAS, segredo: str | None = None
    ) -> None:
        if segredo is not None and not segredo.strip():
            raise ValueError("segredo vazio: sem segredo, a assinatura não protege nada")
        if janela_dias <= 0:
            raise ValueError("janela_dias deve ser positiva")
        self.crm = crm
        self.janela = timedelta(days=janela_dias)
        self.segredo = segredo
        self._eventos_processados: set[str] = set()

    def receber(self, corpo: bytes, assinatura: str | None, agora: datetime | None = None) -> Resultado:
        """Porta de entrada do webhook.

        Confere a assinatura do corpo bruto e lê o JSON desse MESMO corpo: o que foi
        assinado é exatamente o que é processado.
        """
        if self.segredo is not None:
            try:
                verificar_assinatura(corpo, assinatura, self.segredo)
            except AssinaturaInvalida as erro:
                log.warning("webhook recusado: %s", erro)
                raise
        try:
            payload = json.loads(corpo.decode("utf-8"))
        except (ValueError, RecursionError) as erro:
            # ValueError cobre UTF-8 inválido, JSON malformado e número grande demais;
            # RecursionError, JSON aninhado demais.
            log.warning("payload inválido: corpo não é JSON em UTF-8")
            raise PayloadInvalido("corpo não é JSON válido em UTF-8") from erro
        return self.processar(payload, agora)

    def _validar(self, payload: object, agora: datetime) -> tuple[str, str, str, datetime]:
        if not isinstance(payload, dict):
            raise PayloadInvalido("payload deve ser um objeto JSON")
        event_id = _event_id(payload)
        evento = _texto_obrigatorio(payload, "evento")
        if evento not in ETAPA_POR_EVENTO:
            raise PayloadInvalido("evento desconhecido")
        email = normalizar_email(payload.get("email"))
        return event_id, evento, email, _data_do_evento(payload, agora)

    def processar(self, payload: dict, agora: datetime | None = None) -> Resultado:
        agora = _como_utc(agora)
        try:
            event_id, evento, email, evento_em = self._validar(payload, agora)
        except PayloadInvalido as erro:
            log.warning("payload inválido: %s", erro)
            raise

        if event_id in self._eventos_processados:
            log.info("evento repetido ignorado event_id=%s", event_id)
            return {"acao": "ignorada", "oportunidade_id": None, "motivo": "evento repetido"}

        etapa = ETAPA_POR_EVENTO[evento]
        existente = self.crm.buscar_aberta_por_email(email, agora - self.janela)

        if existente:
            existente.historico.append(f"{evento_em:%Y-%m-%d %H:%M} {evento}")
            existente.atualizada_em = agora
            if evento_em < existente.ultimo_evento_em:
                motivo = "evento fora de ordem: registrado no histórico, etapa mantida"
            else:
                existente.etapa = etapa
                existente.ultimo_evento_em = evento_em
                motivo = "etapa atualizada"
            resultado: Resultado = {"acao": "atualizada", "oportunidade_id": existente.id, "motivo": motivo}
        else:
            nome_bruto = payload.get("nome")
            nome = nome_bruto.strip() if isinstance(nome_bruto, str) and nome_bruto.strip() else "Sem nome"
            origem_bruta = payload.get("origem")
            origem = (
                origem_bruta if isinstance(origem_bruta, str) and origem_bruta else "plataforma_atendimento"
            )
            nova = self.crm.criar(email, nome, etapa, origem, agora, evento_em)
            nova.historico.append(f"{evento_em:%Y-%m-%d %H:%M} {evento}")
            resultado = {"acao": "criada", "oportunidade_id": nova.id, "motivo": "nova oportunidade"}

        self._eventos_processados.add(event_id)
        log.info(
            "evento=%s event_id=%s email=%s acao=%s",
            evento,
            event_id,
            mascarar_email(email),
            resultado["acao"],
        )
        return resultado
