"""Datas em UTC no banco e cálculo de prazo em horas úteis."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def para_texto(momento: datetime) -> str:
    return momento.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def de_texto(valor: str | int | float | None, fuso: ZoneInfo | None = None) -> datetime | None:
    """Aceita ISO 8601 ou epoch (segundos ou milissegundos)."""
    if valor in (None, ""):
        return None
    if isinstance(valor, (int, float)):
        segundos = valor / 1000 if valor > 1e11 else valor
        return datetime.fromtimestamp(segundos, timezone.utc)
    try:
        momento = datetime.fromisoformat(str(valor))
    except ValueError:
        return None
    return momento if momento.tzinfo else momento.replace(tzinfo=fuso or timezone.utc)


class Expediente:
    def __init__(self, dias: list[int], inicio: str, fim: str, feriados: list[str], fuso: str):
        self.dias = set(dias)  # 0 = segunda
        self.inicio = time.fromisoformat(inicio)
        self.fim = time.fromisoformat(fim)
        self.feriados = {date.fromisoformat(d) for d in feriados}
        self.fuso = ZoneInfo(fuso)
        if not self.dias or not self.dias <= set(range(7)):
            raise ValueError("expediente.dias deve ter valores de 0 (segunda) a 6 (domingo)")
        if self.inicio >= self.fim:
            raise ValueError("expediente.inicio deve ser antes de expediente.fim")

    def _util(self, dia: date) -> bool:
        return dia.weekday() in self.dias and dia not in self.feriados

    def somar(self, partida: datetime, minutos: int) -> datetime:
        """Soma minutos úteis. Fora do expediente, a contagem começa na próxima abertura."""
        atual = partida.astimezone(self.fuso)
        restante = timedelta(minutes=minutos)
        for _ in range(3660):
            abre = datetime.combine(atual.date(), self.inicio, self.fuso)
            fecha = datetime.combine(atual.date(), self.fim, self.fuso)
            if self._util(atual.date()) and atual < fecha:
                atual = max(atual, abre)
                if atual + restante <= fecha:
                    return (atual + restante).astimezone(timezone.utc)
                restante -= fecha - atual
            atual = datetime.combine(atual.date() + timedelta(days=1), time.min, self.fuso)
        raise ValueError("Não há dia útil na configuração de expediente")
