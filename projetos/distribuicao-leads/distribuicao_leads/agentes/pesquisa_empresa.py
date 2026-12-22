"""Agente pesquisa-empresa: coleta fontes, analisa por critério e exige evidência.

Regra central: um achado só é aceito se o trecho citado existir no texto coletado.
O que não tem evidência aparece como "não encontrado", nunca como suposição.
"""

from __future__ import annotations

import json
import logging
from typing import Protocol

from ..modelos import Documento
from ..normalizacao import texto_chave
from . import extrair_json, texto_curto
from .navegador import NavegadorSeguro, PaginaRecusada

log = logging.getLogger(__name__)


class Fonte(Protocol):
    """Implemente para acrescentar uma fonte: busca na web, base cadastral, notícias."""

    def coletar(self, lead: dict, empresa: dict | None) -> list[Documento]: ...


class FonteCadastro:
    """O que o CRM já sabe sobre a empresa."""

    def coletar(self, lead, empresa):
        if not empresa:
            return []
        partes = [f"Empresa: {empresa['nome']}"]
        for rotulo, campo in (("Status na carteira", "status"), ("Porte no cadastro", "porte")):
            if empresa.get(campo):
                partes.append(f"{rotulo}: {empresa[campo]}")
        return [Documento("cadastro no CRM", None, ". ".join(partes))]


class FonteSite:
    """Páginas públicas do site da empresa, a partir do domínio corporativo."""

    def __init__(self, caminhos: list[str], navegador: NavegadorSeguro | None = None):
        self.caminhos = caminhos
        self.navegador = navegador or NavegadorSeguro()

    def coletar(self, lead, empresa):
        dominio = lead.get("dominio")
        if not dominio:
            return []
        documentos, vistos = [], set()
        for caminho in self.caminhos:
            try:
                url, texto = self.navegador.abrir(f"https://{dominio}{caminho}")
            except PaginaRecusada as erro:
                log.info("página ignorada: %s", erro)
                continue
            if texto and texto not in vistos:
                vistos.add(texto)
                documentos.append(Documento("site da empresa", url, texto))
        return documentos


def pesquisar(
    lead: dict, empresa: dict | None, llm, fontes: list, criterios: list[dict],
    prompt: str, limite_s: float,
) -> dict:
    documentos: list[Documento] = []
    for fonte in fontes:
        try:
            documentos += fonte.coletar(lead, empresa)
        except Exception as erro:
            log.warning("fonte %s falhou: %s", type(fonte).__name__, erro)

    resultado = {
        "situacao": "ok",
        "achados": [],
        "nao_encontrado": [c["nome"] for c in criterios],
        "sugestao_abordagem": "",
        "fontes": [{"fonte": d.fonte, "url": d.url} for d in documentos],
    }
    if not documentos:
        return {**resultado, "situacao": "sem_fontes"}
    if llm is None:
        return {**resultado, "situacao": "sem_ia"}

    entrada = {
        "empresa": lead.get("empresa"),
        "pedido": lead.get("motivo"),
        "criterios": [{"id": c["id"], "pergunta": c["pergunta"]} for c in criterios],
        "documentos": [
            {"numero": i, "fonte": d.fonte, "texto": d.texto[:8000]} for i, d in enumerate(documentos)
        ],
    }
    try:
        dados = extrair_json(llm.completar(prompt, json.dumps(entrada, ensure_ascii=False), limite_s))
    except Exception as erro:
        log.warning("pesquisa-empresa falhou: %s", erro)
        return {**resultado, "situacao": "falhou"}

    achados = _validar(dados.get("achados"), documentos, criterios)
    com_achado = {a["criterio"] for a in achados}
    resultado["achados"] = achados
    resultado["nao_encontrado"] = [c["nome"] for c in criterios if c["nome"] not in com_achado]
    if achados:
        resultado["sugestao_abordagem"] = texto_curto(dados.get("sugestao_abordagem"), 300)
    return resultado


def _validar(itens, documentos: list[Documento], criterios: list[dict]) -> list[dict]:
    nomes = {c["id"]: c["nome"] for c in criterios}
    achados, usados = [], set()
    for item in itens if isinstance(itens, list) else []:
        if not isinstance(item, dict):
            continue
        criterio, numero = item.get("criterio"), item.get("documento")
        valor, trecho = texto_curto(item.get("valor"), 300), texto_curto(item.get("trecho"), 400)
        if not isinstance(criterio, str) or criterio not in nomes or criterio in usados or not valor:
            continue
        if isinstance(numero, bool) or not isinstance(numero, int) or not 0 <= numero < len(documentos):
            continue
        documento = documentos[numero]
        if len(trecho) < 8 or texto_chave(trecho) not in texto_chave(documento.texto):
            log.info("achado descartado sem evidência: %s", criterio)
            continue
        usados.add(criterio)
        achados.append(
            {
                "criterio": nomes[criterio], "valor": valor, "trecho": trecho,
                "fonte": documento.fonte, "url": documento.url,
            }
        )
    return achados


def resumo_texto(pesquisa: dict | None) -> str:
    """Versão em texto para o aviso e para o campo do CRM."""
    if not pesquisa or not pesquisa.get("achados"):
        return ""
    linhas = [
        f"{a['criterio']}: {a['valor']} (fonte: {a['url'] or a['fonte']})" for a in pesquisa["achados"]
    ]
    if pesquisa["nao_encontrado"]:
        linhas.append("Não encontrado: " + ", ".join(pesquisa["nao_encontrado"]))
    if pesquisa["sugestao_abordagem"]:
        linhas.append("Sugestão da IA: " + pesquisa["sugestao_abordagem"])
    return "\n".join(linhas)
