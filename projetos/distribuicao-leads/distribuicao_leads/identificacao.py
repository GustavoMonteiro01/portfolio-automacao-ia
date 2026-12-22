"""Descobre a empresa do lead cruzando e-mail, telefone, domínio e nome."""

from __future__ import annotations

from .modelos import Identificacao, Lead


def identificar(lead: Lead, crm, repo, nome_exato: str = "confirmar") -> Identificacao:
    por_email = crm.buscar_contatos(email=lead.email) if lead.email else []
    por_telefone = crm.buscar_contatos(telefone=lead.telefone) if lead.telefone else []

    chaves = {
        "email": sorted({c.empresa_id for c in por_email if c.empresa_id}),
        "telefone": sorted({c.empresa_id for c in por_telefone if c.empresa_id}),
        "dominio": sorted(repo.empresas_por_dominio(lead.dominio)) if lead.dominio else [],
    }
    contato = next(iter(por_email or por_telefone), None)
    resultado = Identificacao(
        situacao="nova",
        chaves=chaves,
        contato_id=contato.id if contato else None,
        contato_dono_id=contato.dono_id if contato else None,
    )

    achados = [set(v) for v in chaves.values() if v]
    if achados:
        em_comum = set.intersection(*achados)
        if len(em_comum) == 1:
            consultadas = sum(1 for v in (lead.email, lead.telefone, lead.dominio) if v)
            resultado.situacao = "identificada"
            resultado.empresa_id = em_comum.pop()
            resultado.confianca = round(len(achados) / consultadas, 2)
            resultado.motivo = "chaves: " + ", ".join(k for k, v in chaves.items() if v)
            return resultado
        # Nenhuma empresa em comum, ou mais de uma: uma pessoa decide.
        resultado.situacao = "conflito"
        resultado.candidatos = _nomes(em_comum or set.union(*achados), crm)
        resultado.motivo = "as chaves apontam para empresas diferentes"
        return resultado

    # O nome sozinho é um indício fraco: nunca define a empresa, só pede confirmação.
    if nome_exato == "confirmar" and lead.empresa_normalizada:
        parecidas = repo.empresas_por_nome(lead.empresa_normalizada)
        if parecidas:
            resultado.situacao = "conflito"
            resultado.candidatos = _nomes(set(parecidas), crm)
            resultado.motivo = "só o nome da empresa coincide com o cadastro"
            return resultado

    resultado.motivo = "nenhuma chave encontrada"
    return resultado


def _nomes(ids: set[str], crm) -> list[dict]:
    candidatos = []
    for id_ in sorted(ids):
        empresa = crm.obter_empresa(id_)
        candidatos.append({"id": id_, "nome": empresa.nome if empresa else f"Empresa {id_}"})
    return candidatos
