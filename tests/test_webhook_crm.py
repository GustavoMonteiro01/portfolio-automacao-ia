import json
import logging
from datetime import timedelta

import pytest

from exemplos.webhook_crm.upsert import (
    AssinaturaInvalida,
    PayloadInvalido,
    ProcessadorDeEventos,
    assinar,
    mascarar_email,
)

from .conftest import T0


def test_processar_lead_novo_cria_oportunidade(processador, crm, evento):
    resultado = processador.processar(evento(nome="Ana"), agora=T0)

    assert resultado["acao"] == "criada"
    assert [o.etapa for o in crm.todas()] == ["Novo"]


def test_processar_mesmo_email_na_janela_atualiza_etapa(processador, crm, evento):
    processador.processar(evento("e1"), agora=T0)

    resultado = processador.processar(evento("e2", "reuniao_agendada"), agora=T0 + timedelta(days=5))

    assert resultado["acao"] == "atualizada"
    assert len(crm.todas()) == 1
    assert crm.todas()[0].etapa == "Reunião agendada"


@pytest.mark.parametrize("email", ["Cliente@Exemplo.com ", " CLIENTE@exemplo.COM"])
def test_processar_email_com_caixa_e_espacos_nao_duplica(processador, crm, evento, email):
    processador.processar(evento("e1", email=email), agora=T0)

    resultado = processador.processar(evento("e2"), agora=T0)

    assert resultado["acao"] == "atualizada"
    assert len(crm.todas()) == 1


def test_processar_fora_da_janela_cria_nova_oportunidade(processador, crm, evento):
    processador.processar(evento("e1"), agora=T0)

    resultado = processador.processar(evento("e2"), agora=T0 + timedelta(days=31))

    assert resultado["acao"] == "criada"
    assert len(crm.todas()) == 2


def test_processar_lead_descartado_fica_rastreavel_no_crm(processador, crm, evento):
    processador.processar(evento(evento="lead_descartado"), agora=T0)

    assert crm.todas()[0].etapa == "Descartado pela IA"


def test_processar_evento_repetido_e_ignorado(processador, crm, evento):
    processador.processar(evento("e1"), agora=T0)

    resultado = processador.processar(evento("e1"), agora=T0)

    assert resultado["acao"] == "ignorada"
    assert len(crm.todas()) == 1


def test_processar_evento_atrasado_nao_faz_etapa_voltar(processador, crm, evento):
    processador.processar(evento("e2", "reuniao_agendada", ocorrido_em="2026-01-10T08:30:00Z"), agora=T0)

    resultado = processador.processar(
        evento("e1", "lead_criado", ocorrido_em="2026-01-10T08:00:00Z"), agora=T0
    )

    assert resultado["acao"] == "atualizada"
    assert "fora de ordem" in resultado["motivo"]
    assert crm.todas()[0].etapa == "Reunião agendada"
    assert len(crm.todas()[0].historico) == 2


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"event_id": "x", "evento": "lead_criado"},
        {"event_id": "x", "evento": "lead_criado", "email": "sem-arroba"},
        {"event_id": "x", "evento": "lead_criado", "email": " @ "},
        {"event_id": "x", "evento": "outro", "email": "a@b.com"},
        {"event_id": ["x"], "evento": "lead_criado", "email": "a@b.com"},
        {"event_id": "x", "evento": ["lead_criado"], "email": "a@b.com"},
        {"event_id": "x", "evento": "lead_criado", "email": "a@b.com", "ocorrido_em": 123},
        {"event_id": "x", "evento": "lead_criado", "email": "a@b.com", "ocorrido_em": "ontem"},
        {"event_id": "x", "evento": "lead_criado", "email": "a@b.com", "ocorrido_em": "2999-01-01T00:00:00Z"},
        {"event_id": "x\nFALSO acao=criada", "evento": "lead_criado", "email": "a@b.com"},
        {"event_id": "x" * 200, "evento": "lead_criado", "email": "a@b.com"},
    ],
    ids=[
        "vazio",
        "sem-email",
        "email-sem-arroba",
        "email-vazio",
        "evento-desconhecido",
        "event-id-lista",
        "evento-lista",
        "data-numerica",
        "data-invalida",
        "data-no-futuro",
        "event-id-com-quebra-de-linha",
        "event-id-longo",
    ],
)
def test_processar_payload_invalido_levanta_erro_de_validacao(processador, payload):
    with pytest.raises(PayloadInvalido):
        processador.processar(payload, agora=T0)


def test_processar_payload_que_nao_e_dict_e_recusado(processador):
    with pytest.raises(PayloadInvalido):
        processador.processar(["nao", "e", "objeto"], agora=T0)  # type: ignore[arg-type]


def test_processar_nome_nao_textual_usa_padrao(processador, crm, evento):
    processador.processar(evento(nome=123, origem=None), agora=T0)

    assert crm.todas()[0].nome == "Sem nome"
    assert crm.todas()[0].origem == "plataforma_atendimento"


def test_processar_event_id_numerico_zero_e_aceito(processador, evento):
    assert processador.processar(evento(event_id=0), agora=T0)["acao"] == "criada"


def test_processar_payload_invalido_nao_marca_evento_como_processado(processador, evento):
    with pytest.raises(PayloadInvalido):
        processador.processar(evento("e1", email="ruim"), agora=T0)

    assert processador.processar(evento("e1"), agora=T0)["acao"] == "criada"


def test_receber_com_assinatura_valida_processa(crm, evento):
    processador = ProcessadorDeEventos(crm, segredo="segredo-de-teste")
    payload = evento()
    corpo = json.dumps(payload).encode()

    resultado = processador.receber(corpo, assinar(corpo, "segredo-de-teste"), agora=T0)

    assert resultado["acao"] == "criada"


def test_receber_processa_o_corpo_assinado_e_nao_outro_payload(crm, evento):
    processador = ProcessadorDeEventos(crm, segredo="segredo-de-teste")
    corpo = json.dumps(evento(email="assinado@exemplo.com")).encode()

    processador.receber(corpo, assinar(corpo, "segredo-de-teste"), agora=T0)

    assert [o.email for o in crm.todas()] == ["assinado@exemplo.com"]


@pytest.mark.parametrize(
    "corpo",
    [b"{}", b"nao-e-json", b"\xff\xfe", b"[1, 2]", b"[" * 100_000 + b"]" * 100_000, b"1" * 5000],
    ids=["objeto-vazio", "texto", "nao-utf8", "lista", "aninhado-demais", "numero-gigante"],
)
def test_receber_corpo_assinado_mas_invalido_e_recusado(crm, corpo):
    processador = ProcessadorDeEventos(crm, segredo="segredo-de-teste")

    with pytest.raises(PayloadInvalido):
        processador.receber(corpo, assinar(corpo, "segredo-de-teste"), agora=T0)
    assert crm.todas() == []


def test_segredo_vazio_e_recusado_na_configuracao(crm):
    with pytest.raises(ValueError):
        ProcessadorDeEventos(crm, segredo="  ")


def test_agora_sem_fuso_e_tratado_como_utc(processador, evento):
    resultado = processador.processar(
        evento(ocorrido_em="2026-01-10T08:00:00Z"), agora=T0.replace(tzinfo=None)
    )

    assert resultado["acao"] == "criada"


def test_payload_invalido_fica_registrado_no_log(processador, evento, caplog):
    with caplog.at_level(logging.WARNING), pytest.raises(PayloadInvalido):
        processador.processar(evento(email="ruim"), agora=T0)

    assert "payload inválido" in caplog.text


@pytest.mark.parametrize("assinatura", ["", None, "00" * 32, "assinatura-forjada", "assinatura-çã"])
def test_receber_com_assinatura_invalida_recusa_sem_processar(crm, evento, assinatura):
    processador = ProcessadorDeEventos(crm, segredo="segredo-de-teste")
    corpo = json.dumps(evento()).encode()

    with pytest.raises(AssinaturaInvalida):
        processador.receber(corpo, assinatura, agora=T0)
    assert crm.todas() == []


def test_receber_corpo_alterado_depois_de_assinado_e_recusado(crm, evento):
    processador = ProcessadorDeEventos(crm, segredo="segredo-de-teste")
    assinatura = assinar(json.dumps(evento()).encode(), "segredo-de-teste")
    corpo_alterado = json.dumps(evento(email="outro@exemplo.com")).encode()

    with pytest.raises(AssinaturaInvalida):
        processador.receber(corpo_alterado, assinatura, agora=T0)


def test_log_nao_expoe_email_completo(processador, evento, caplog):
    with caplog.at_level(logging.INFO):
        processador.processar(evento(email="maria.silva@exemplo.com"), agora=T0)

    assert "maria.silva@exemplo.com" not in caplog.text
    assert mascarar_email("maria.silva@exemplo.com") in caplog.text


def test_janela_de_dias_precisa_ser_positiva(crm):
    with pytest.raises(ValueError):
        ProcessadorDeEventos(crm, janela_dias=0)


def test_sem_agora_informado_usa_o_relogio_em_utc(processador, crm, evento):
    processador.processar(evento())

    assert crm.todas()[0].criada_em.tzinfo is not None


def test_receber_sem_segredo_configurado_processa_o_corpo(processador, crm, evento):
    resultado = processador.receber(json.dumps(evento()).encode(), None, agora=T0)

    assert resultado["acao"] == "criada"
