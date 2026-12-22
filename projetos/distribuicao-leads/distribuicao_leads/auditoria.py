"""Auditoria diária da carteira e relatório. Só aponta divergências; não altera o CRM."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta

from .config import Config
from .mensagens import nome_empresa
from .tempo import de_texto


def auditar(cfg: Config, repo, crm, agora: datetime) -> list[str]:
    achados: list[str] = []
    empresas = {e.id: e for e in crm.listar_empresas()}

    def nome_dono(crm_id: str) -> str:
        return cfg.por_crm[crm_id].nome if crm_id in cfg.por_crm else f"usuário {crm_id}"

    for conv in repo.conversoes(agora - timedelta(days=30)):
        if conv["estado"] == "anonimizado":
            continue
        rotulo = f"Conversão {conv['id']} ({nome_empresa(conv)})"
        if conv["estado"] == "aguardando_gestor":
            achados.append(f"{rotulo}: espera a escolha da empresa pelo gestor")
        if conv["sla_estourado"] and not conv["aceito_em"]:
            achados.append(f"{rotulo}: prazo vencido sem aceite")
        if conv["caminho"] == "B":
            achados.append(f"{rotulo}: entregue sem oportunidade no CRM")
        if conv["aceito_em"] and conv["tarefa_id"] and not conv["primeiro_contato_em"]:
            limite = cfg.expediente.somar(de_texto(conv["aceito_em"]), cfg.sla["alerta_min"])
            if limite < agora:
                achados.append(f"{rotulo}: aceito, mas a tarefa de primeiro contato segue aberta")
        empresa = empresas.get(conv["empresa_id"] or "")
        dono = cfg.por_crm.get(empresa.dono_id or "") if empresa else None
        if dono and dono.ativo and conv["executivo_id"] and conv["executivo_id"] != dono.id:
            achados.append(f"{rotulo}: está com {cfg.executivos[conv['executivo_id']].nome}, mas a "
                           f"empresa é da carteira de {dono.nome}")

    situacao: dict[str, bool] = {}
    for empresa in empresas.values():
        if not empresa.dono_id:
            continue
        if empresa.dono_id not in situacao:
            executivo = cfg.por_crm.get(empresa.dono_id)
            situacao[empresa.dono_id] = bool(
                executivo and executivo.ativo and crm.usuario_ativo(empresa.dono_id)
            )
        if not situacao[empresa.dono_id]:
            achados.append(f"Empresa {empresa.nome}: dono inativo ou fora do cadastro "
                           f"({nome_dono(empresa.dono_id)})")

    for item in repo.dominios_com_donos_diferentes():
        achados.append(f"Domínio {item['dominio']}: empresas com donos diferentes ({item['empresas']})")
    for oportunidade in crm.listar_oportunidades():
        if not oportunidade.dono_id:
            achados.append(f"Oportunidade {oportunidade.id}: sem responsável")
    for job in repo.jobs("falhou"):
        achados.append(f"Etapa {job['tipo']} da conversão {job['conversao_id']} parou por erro")
    return achados


_COLUNAS = [
    "id", "recebido_em", "fonte", "formulario", "origem", "empresa", "decisao", "fila", "motivo",
    "executivo", "caminho", "oportunidade_id", "avisado_em", "aceito_em", "primeiro_contato_em",
    "sla_estourado", "reenvios", "estado",
]


def _celula(valor) -> str:
    """Evita que uma planilha interprete texto do formulário como fórmula."""
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto


def relatorio_csv(cfg: Config, repo, desde: datetime) -> str:
    saida = io.StringIO()
    escritor = csv.writer(saida, lineterminator="\n")
    escritor.writerow(_COLUNAS)
    for conv in repo.conversoes(desde):
        lead = conv["lead"] or {}
        executivo = cfg.executivos.get(conv["executivo_id"] or "")
        linha = {
            **conv, "formulario": lead.get("formulario"), "origem": lead.get("origem"),
            "empresa": conv["empresa_nome"] or lead.get("empresa"),
            "executivo": executivo.nome if executivo else conv["executivo_id"],
        }
        escritor.writerow([_celula(linha.get(c)) for c in _COLUNAS])
    return saida.getvalue()


def resumo(cfg: Config, repo, desde: datetime) -> str:
    convs = repo.conversoes(desde)
    por_decisao: dict[str, int] = {}
    por_executivo: dict[str, int] = {}
    tempos = []
    for c in convs:
        por_decisao[c["decisao"] or c["estado"]] = por_decisao.get(c["decisao"] or c["estado"], 0) + 1
        if c["executivo_id"]:
            por_executivo[c["executivo_id"]] = por_executivo.get(c["executivo_id"], 0) + 1
        if c["aceito_em"] and c["avisado_em"]:
            tempos.append((de_texto(c["aceito_em"]) - de_texto(c["avisado_em"])).total_seconds() / 60)
    linhas = [f"Leads: {len(convs)}", "Por decisão:"]
    linhas += [f"  {k}: {v}" for k, v in sorted(por_decisao.items())]
    linhas.append("Por executivo:")
    linhas += [
        f"  {cfg.executivos[k].nome if k in cfg.executivos else k}: {v}"
        for k, v in sorted(por_executivo.items())
    ]
    linhas.append(f"Prazo vencido: {sum(c['sla_estourado'] for c in convs)}")
    if tempos:
        linhas.append(f"Tempo médio até o aceite (corrido): {sum(tempos) / len(tempos):.0f} min")
    return "\n".join(linhas)
