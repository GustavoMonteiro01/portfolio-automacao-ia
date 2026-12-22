"""Textos dos avisos. Todo valor externo é escapado antes de entrar no HTML."""

from __future__ import annotations

from html import escape

from .agentes.pesquisa_empresa import resumo_texto
from .modelos import Mensagem

ROTULO_DECISAO = {
    "carteira": "Empresa da sua carteira",
    "posse_provisoria": "Você já recebeu um lead desta empresa",
    "rodizio": "Próximo da fila",
    "redistribuido": "Redistribuído pelo gestor",
}


def montar(
    para: str, assunto: str, linhas: list[tuple[str, str | None]], blocos: list[str] = (),
    links: list[tuple[str, str]] = (),
) -> Mensagem:
    linhas = [(r, str(v)) for r, v in linhas if v]
    texto = [f"{rotulo}: {valor}" for rotulo, valor in linhas]
    texto += ["", *blocos] if blocos else []
    texto += [""] + [f"{rotulo}: {url}" for rotulo, url in links] if links else []
    html = [f"<h2>{escape(assunto)}</h2>", "<table cellpadding='4'>"]
    html += [f"<tr><td><b>{escape(r)}</b></td><td>{escape(v)}</td></tr>" for r, v in linhas]
    html.append("</table>")
    html += [f"<p>{escape(b).replace(chr(10), '<br>')}</p>" for b in blocos]
    html += [
        f"<p><a href='{escape(u, quote=True)}' style='background:#0b5d63;color:#fff;padding:10px 16px;"
        f"border-radius:6px;text-decoration:none'>{escape(r)}</a></p>"
        for r, u in links
    ]
    return Mensagem(para, assunto, "\n".join(texto), "\n".join(html))


def nome_empresa(conv: dict) -> str:
    lead = conv["lead"] or {}
    return conv["empresa_nome"] or lead.get("empresa") or lead.get("nome") or f"lead {conv['id']}"


def dados_lead(conv: dict) -> list[tuple[str, str | None]]:
    lead = conv["lead"]
    contato = " · ".join(v for v in (lead.get("nome"), lead.get("cargo")) if v)
    return [
        ("Empresa", nome_empresa(conv)),
        ("Porte informado", lead.get("porte")),
        ("Contato", contato),
        ("E-mail", lead.get("email")),
        ("Telefone", lead.get("telefone")),
        ("Pedido", lead.get("motivo")),
        ("Origem", " · ".join(v for v in (lead.get("origem"), lead.get("formulario")) if v)),
    ]


def novo_lead(conv: dict, executivo, prazo: str, link_aceite: str) -> Mensagem:
    blocos = []
    analise = conv["analise"] or {}
    if analise.get("resumo"):
        blocos.append("Análise do pedido (IA): " + analise["resumo"])
    pesquisa = resumo_texto(conv["pesquisa"])
    if pesquisa:
        blocos.append("Pesquisa da empresa (IA):\n" + pesquisa)
    if conv["caminho"] == "B":
        blocos.append("Atenção: a oportunidade ainda não foi criada no CRM.")
    linhas = dados_lead(conv) + [
        ("Por que você", ROTULO_DECISAO.get(conv["decisao"], conv["decisao"])),
        ("Oportunidade", conv["oportunidade_link"] or conv["oportunidade_id"] or "ainda não criada"),
        ("Primeiro contato até", prazo),
    ]
    prefixo = "Lead da sua carteira" if conv["decisao"] == "carteira" else "Novo lead"
    return montar(
        executivo.email, f"{prefixo}: {nome_empresa(conv)}", linhas, blocos,
        [("Aceitar lead", link_aceite)],
    )
