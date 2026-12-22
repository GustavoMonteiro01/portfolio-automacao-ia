from datetime import datetime, timezone

import pytest

from exemplos.webhook_crm.upsert import CrmEmMemoria, ProcessadorDeEventos

T0 = datetime(2026, 1, 10, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
def crm() -> CrmEmMemoria:
    return CrmEmMemoria()


@pytest.fixture
def processador(crm: CrmEmMemoria) -> ProcessadorDeEventos:
    return ProcessadorDeEventos(crm, janela_dias=30)


@pytest.fixture
def evento():
    """Fábrica de payloads válidos; sobrescreva só o que o teste precisa."""

    def _evento(
        event_id: str = "e1", evento: str = "lead_criado", email: str = "cliente@exemplo.com", **extra
    ) -> dict:
        return {"event_id": event_id, "evento": evento, "email": email, **extra}

    return _evento
