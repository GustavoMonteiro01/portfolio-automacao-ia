"""Carga e validação da configuração."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .normalizacao import normalizar_email
from .tempo import Expediente


class ConfigErro(ValueError):
    pass


@dataclass(frozen=True)
class Executivo:
    id: str
    nome: str
    email: str
    crm_id: str
    ativo: bool


def carregar_env(caminho: Path) -> None:
    """Lê um .env simples (CHAVE=valor). O ambiente já definido tem prioridade."""
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            chave, valor = linha.split("=", 1)
            os.environ.setdefault(chave.strip(), valor.strip().strip("\"'"))


def ler_json(pasta: Path, nome: str) -> dict:
    """Usa nome.local.json, que fica fora do Git, quando ele existe."""
    local = pasta / f"{nome}.local.json"
    caminho = local if local.exists() else pasta / f"{nome}.json"
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigErro(f"Arquivo não encontrado: {caminho}") from None
    except json.JSONDecodeError as erro:
        raise ConfigErro(f"JSON inválido em {caminho}: {erro}") from None


class Config:
    def __init__(self, regras: dict, pasta: Path):
        self.regras = regras
        self.pasta = pasta
        try:
            self._montar(regras)
        except KeyError as erro:
            raise ConfigErro(f"Campo obrigatório ausente em regras: {erro}") from None

    @classmethod
    def carregar(cls, pasta: str | Path) -> "Config":
        pasta = Path(pasta)
        return cls(ler_json(pasta, "regras"), pasta)

    def _montar(self, r: dict) -> None:
        self.fuso = r["fuso"]
        self.ddi = r.get("ddi_padrao", "55")
        self.gestor_nome = r["gestor"]["nome"]
        self.gestor_email = r["gestor"]["email"]
        self.executivos = {
            e["id"]: Executivo(e["id"], e["nome"], e["email"], str(e["crm_id"]), bool(e["ativo"]))
            for e in r["executivos"]
        }
        self.por_crm = {e.crm_id: e for e in self.executivos.values()}
        self.filas: dict[str, list[str]] = r["filas"]
        self.porte = r["porte"]
        self.rodizio = r["rodizio"]
        self.identificacao = r["identificacao"]
        self.dominios_genericos = set(self.identificacao["dominios_genericos"])
        self.posse_dias = int(r["posse_provisoria_dias"])
        self.status_livres = {s.lower() for s in r["carteira"]["status_livres"]}
        self.oportunidade = r["oportunidade"]
        self.sla = r["sla"]
        e = r["expediente"]
        self.expediente = Expediente(e["dias"], e["inicio"], e["fim"], e["feriados"], self.fuso)
        self.analise = r["analise"]
        self.pesquisa = r["pesquisa"]
        self.canais: list[str] = r["avisos"]["canais"]
        self.hora_diaria = r["diario"]["hora"]
        self.retencao_dias = int(r["retencao_dias"])
        self._validar(r)

    def _validar(self, r: dict) -> None:
        erros = []
        if len(self.executivos) != len(r["executivos"]):
            erros.append("há executivos com id repetido")
        if len(self.por_crm) != len(self.executivos):
            erros.append("há executivos com crm_id repetido")
        for nome, email in [(self.gestor_nome, self.gestor_email)] + [
            (e.nome, e.email) for e in self.executivos.values()
        ]:
            if not normalizar_email(email):
                erros.append(f"e-mail inválido para {nome}")
        for fila, membros in self.filas.items():
            if not membros:
                erros.append(f"fila {fila} está vazia")
            for desconhecido in set(membros) - set(self.executivos):
                erros.append(f"fila {fila} cita executivo inexistente: {desconhecido}")
        for campo in ("fila_acima", "fila_padrao"):
            if self.porte[campo] not in self.filas:
                erros.append(f"porte.{campo} cita fila inexistente")
        if self.rodizio["modo"] not in ("fila", "volume"):
            erros.append("rodizio.modo deve ser fila ou volume")
        if self.identificacao["nome_exato"] not in ("confirmar", "ignorar"):
            erros.append("identificacao.nome_exato deve ser confirmar ou ignorar")
        if self.oportunidade["intervalo_min"] <= 0 or self.oportunidade["espera_min"] < 0:
            erros.append("oportunidade: intervalo_min deve ser positivo e espera_min não negativo")
        if not 0 < self.sla["lembrete_min"] < self.sla["alerta_min"]:
            erros.append("sla.lembrete_min deve ser positivo e menor que sla.alerta_min")
        if not self.canais or set(self.canais) - {"email", "webhook", "console"}:
            erros.append("avisos.canais aceita email, webhook e console")
        if erros:
            raise ConfigErro("Configuração inválida: " + "; ".join(erros))

    def executivo_ativo(self, id_: str | None) -> Executivo | None:
        executivo = self.executivos.get(id_ or "")
        return executivo if executivo and executivo.ativo else None

    def texto_prompt(self, nome: str) -> str:
        return (self.pasta / "prompts" / f"{nome}.md").read_text(encoding="utf-8")
