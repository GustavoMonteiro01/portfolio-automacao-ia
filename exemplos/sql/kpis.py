"""Mini-BI do monitor de resgates em SQLite (biblioteca padrão), com dados simulados.

Gera uma base sintética reproduzível (seed fixa), cria o modelo estrela de
``schema.sql`` e roda as consultas de ``consultas/``.

Uso:
    python -m exemplos.sql.kpis                 # imprime os KPIs
    python -m exemplos.sql.kpis --salvar base.db # também grava a base para abrir no Power BI/DBeaver
"""

from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

PASTA = Path(__file__).parent
CONSULTAS = PASTA / "consultas"

PARCEIROS = ["Parceiro A", "Parceiro B", "Parceiro C"]
CATALOGOS = [
    ("Catálogo Indústria", "indústria"),
    ("Catálogo Varejo", "varejo"),
    ("Catálogo Serviços", "serviços"),
]
# probabilidade de falha em cada tentativa, por parceiro (simulada)
FALHA_POR_TENTATIVA = {1: 0.05, 2: 0.15, 3: 0.30}


def criar_base(caminho: str = ":memory:") -> sqlite3.Connection:
    conexao = sqlite3.connect(caminho)
    conexao.executescript((PASTA / "schema.sql").read_text(encoding="utf-8"))
    return conexao


def popular(conexao: sqlite3.Connection, pedidos: int = 600, seed: int = 42) -> None:
    """Insere dados sintéticos: até 3 tentativas por pedido e resgate parcial."""
    rnd = random.Random(seed)
    conexao.executemany("INSERT INTO dim_parceiro VALUES (?, ?)", list(enumerate(PARCEIROS, start=1)))
    conexao.executemany(
        "INSERT INTO dim_catalogo VALUES (?, ?, ?)",
        [(i, nome, seg) for i, (nome, seg) in enumerate(CATALOGOS, start=1)],
    )
    inicio = datetime(2026, 1, 1, 8, 0)
    tentativa_id = 1
    for pedido_id in range(1, pedidos + 1):
        parceiro_id = rnd.randint(1, len(PARCEIROS))
        catalogo_id = rnd.randint(1, len(CATALOGOS))
        pedido_em = inicio + timedelta(minutes=rnd.randint(0, 60 * 24 * 60))
        conexao.execute(
            "INSERT INTO fato_pedido VALUES (?, ?, ?, ?, ?)",
            (pedido_id, catalogo_id, parceiro_id, pedido_em.isoformat(), rnd.choice([500, 1000, 2500, 5000])),
        )
        momento = pedido_em
        emitido_em = None
        for _ in range(3):
            momento += timedelta(minutes=rnd.randint(1, 30))
            falhou = rnd.random() < FALHA_POR_TENTATIVA[parceiro_id]
            conexao.execute(
                "INSERT INTO fato_tentativa_emissao VALUES (?, ?, ?, ?)",
                (tentativa_id, pedido_id, momento.isoformat(), "falha" if falhou else "sucesso"),
            )
            tentativa_id += 1
            if not falhou:
                emitido_em = momento
                break
        if emitido_em and rnd.random() < 0.7:
            resgate = emitido_em + timedelta(hours=rnd.randint(1, 24 * 20))
            conexao.execute("INSERT INTO fato_resgate VALUES (?, ?)", (pedido_id, resgate.isoformat()))
    conexao.commit()


def consultar(conexao: sqlite3.Connection, nome: str) -> tuple[list[str], list[tuple]]:
    """Roda ``consultas/<nome>.sql`` e devolve (colunas, linhas)."""
    cursor = conexao.execute((CONSULTAS / f"{nome}.sql").read_text(encoding="utf-8"))
    colunas = [c[0] for c in cursor.description]
    return colunas, cursor.fetchall()


def _imprimir(titulo: str, colunas: list[str], linhas: list[tuple]) -> None:
    print(f"\n== {titulo}")
    larguras = [max(len(str(x)) for x in [c, *[linha[i] for linha in linhas]]) for i, c in enumerate(colunas)]
    print("  ".join(c.ljust(w) for c, w in zip(colunas, larguras, strict=True)))
    for linha in linhas:
        print("  ".join(str(v).ljust(w) for v, w in zip(linha, larguras, strict=True)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--salvar", help="caminho de um arquivo .db para gravar a base (substitui se existir)"
    )
    args = parser.parse_args(argv)
    if args.salvar:
        Path(args.salvar).unlink(missing_ok=True)  # base simulada: sempre gerada do zero
    conexao = criar_base(args.salvar or ":memory:")
    try:
        popular(conexao)
        for nome, titulo in [
            ("kpi_falha_por_parceiro", "Falha de emissão por parceiro"),
            ("tempo_emissao", "Tempo até a emissão do voucher"),
            ("funil_resgate", "Funil de resgate por catálogo"),
            ("qualidade_dados", "Regras de qualidade (esperado: 0)"),
        ]:
            _imprimir(titulo, *consultar(conexao, nome))
        _, violacoes = consultar(conexao, "qualidade_dados")
    finally:
        conexao.close()
    return 1 if any(qtd for _, qtd in violacoes) else 0


if __name__ == "__main__":
    raise SystemExit(main())
