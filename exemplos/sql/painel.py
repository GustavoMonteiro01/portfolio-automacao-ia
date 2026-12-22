"""Gera um painel estático em SVG a partir das consultas do mini-BI (dados fictícios).

    python -m exemplos.sql.painel exemplos/sql/painel.svg

Todo número do desenho vem das consultas em ``consultas/``. Só biblioteca padrão.
"""

from __future__ import annotations

import argparse
from contextlib import closing
from html import escape
from pathlib import Path

from .kpis import consultar, criar_base, popular

AZUL, CINZA, TINTA, TINTA_2, GRADE = "#257de0", "#a3a3a3", "#191919", "#666666", "#dddddd"
FONTE = "system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif"
Barra = tuple[str, float, str, str]  # (rótulo, valor, texto do valor, cor)


def numero(valor: float, casas: int = 1) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


def _texto(x: float, y: float, texto: str, tamanho: int = 13, cor: str = TINTA, peso: int = 400) -> str:
    return (
        f'<text x="{x:g}" y="{y:g}" font-size="{tamanho}" fill="{cor}" font-weight="{peso}">'
        f"{escape(texto)}</text>"
    )


def _barras(x: float, y: float, barras: list[Barra], maximo: float, largura: float = 200) -> list[str]:
    """Barras horizontais a partir de uma linha de base, com o valor escrito na ponta."""
    base, passo = x + 128, 28
    partes = []
    for i, (rotulo, valor, texto, cor) in enumerate(barras):
        topo, comprimento = y + i * passo, largura * valor / maximo
        partes.append(_texto(x, topo + 13, rotulo))
        if comprimento > 0:
            raio = min(4, comprimento)
            partes.append(
                f'<path fill="{cor}" d="M{base:g} {topo:g}h{comprimento - raio:.1f}'
                f"q{raio:g} 0 {raio:g} {raio:g}v{18 - 2 * raio:g}q0 {raio:g} -{raio:g} {raio:g}"
                f'h-{comprimento - raio:.1f}z"/>'
            )
        partes.append(_texto(base + comprimento + 7, topo + 13, texto, peso=600))
    fim = y + len(barras) * passo - 6
    partes.append(f'<path stroke="{GRADE}" d="M{base:g} {y - 4:g}V{fim:g}"/>')
    return partes


def linhas(conexao, nome: str) -> list[dict]:
    colunas, dados = consultar(conexao, nome)
    return [dict(zip(colunas, linha, strict=True)) for linha in dados]


def gerar_svg(conexao) -> str:
    falhas = sorted(linhas(conexao, "kpi_falha_por_parceiro"), key=lambda p: p["parceiro"])
    tempos = sorted(linhas(conexao, "tempo_emissao"), key=lambda p: p["parceiro"])
    funil = sorted(linhas(conexao, "funil_resgate"), key=lambda c: c["catalogo"])

    pedidos = sum(p["pedidos"] for p in falhas)
    emitidos = sum(c["emitidos"] for c in funil)
    resgatados = sum(c["resgatados"] for c in funil)
    com_falha = sum(p["pedidos_com_falha"] for p in falhas)
    indicadores = [
        ("Pedidos", str(pedidos)),
        ("Vouchers emitidos", str(emitidos)),
        ("Taxa de falha real", f"{numero(100 * com_falha / pedidos)}%"),
        ("Taxa de resgate", f"{numero(100 * resgatados / emitidos)}%"),
    ]

    partes = [
        _texto(32, 44, "Monitor de resgates", 22, peso=700),
        _texto(
            32,
            66,
            "Dados fictícios, gerados pelo próprio exemplo. Fonte: consultas SQL desta pasta.",
            cor=TINTA_2,
        ),
    ]
    for i, (rotulo, valor) in enumerate(indicadores):
        partes += [
            _texto(32 + i * 212, 106, rotulo, cor=TINTA_2),
            _texto(32 + i * 212, 138, valor, 28, peso=700),
        ]
    partes.append(f'<path stroke="{GRADE}" d="M32 162H868"/>')

    partes.append(_texto(32, 194, "Falha por parceiro: contar tentativas infla a taxa", 15, peso=600))
    partes.append(f'<rect x="32" y="207" width="11" height="11" rx="2" fill="{AZUL}"/>')
    partes.append(_texto(49, 217, "Por pedido (status final)", 12, TINTA_2))
    partes.append(f'<rect x="212" y="207" width="11" height="11" rx="2" fill="{CINZA}"/>')
    partes.append(_texto(229, 217, "Por linha do arquivo", 12, TINTA_2))
    barras: list[Barra] = []
    for p in falhas:
        real, por_linha = p["taxa_falha_real_pct"], p["taxa_por_linha_pct"]
        barras += [
            (p["parceiro"], real, f"{numero(real)}%", AZUL),
            ("", por_linha, f"{numero(por_linha)}%", CINZA),
        ]
    partes += _barras(32, 234, barras, max(max(b[1] for b in barras), 1))

    partes.append(_texto(480, 194, "Tempo médio até emitir (minutos)", 15, peso=600))
    minutos: list[Barra] = [
        (t["parceiro"], t["minutos_medio"], numero(t["minutos_medio"]), AZUL) for t in tempos
    ]
    partes += _barras(480, 210, minutos, max(b[1] for b in minutos))

    partes.append(_texto(480, 330, "Vouchers resgatados por catálogo (% dos emitidos)", 15, peso=600))
    taxas: list[Barra] = [
        (c["catalogo"], c["taxa_resgate_pct"], f"{numero(c['taxa_resgate_pct'])}%", AZUL) for c in funil
    ]
    partes += _barras(480, 346, taxas, 100)

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 450" font-family="{FONTE}" role="img">'
        "<title>Painel do monitor de resgates com dados fictícios</title>"
        f'<rect width="900" height="450" rx="10" fill="#ffffff" stroke="{GRADE}"/>'
        + "\n".join(partes)
        + "</svg>\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gera o painel do mini-BI em SVG")
    parser.add_argument("destino", help="arquivo .svg de saída")
    destino = Path(parser.parse_args(argv).destino)
    with closing(criar_base()) as conexao:
        popular(conexao)
        destino.write_text(gerar_svg(conexao), encoding="utf-8")
    print(f"Painel gravado em {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
