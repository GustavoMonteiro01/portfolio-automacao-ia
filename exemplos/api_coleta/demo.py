"""Demonstração: coleta uma API paginada (local e fictícia) e guarda os documentos.

    python -m exemplos.api_coleta.demo

A primeira página responde 503 uma vez: o log mostra a nova tentativa.
"""

from __future__ import annotations

import logging

from .api_falsa import rotas_de_exemplo, servidor
from .armazem import ArmazemDeDocumentos
from .cliente import coletar_paginas


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    with servidor(rotas_de_exemplo()) as base, ArmazemDeDocumentos() as armazem:
        for pedido in coletar_paginas(f"{base}/pedidos?pagina=1"):
            armazem.salvar("pedidos", pedido)
        print(f"Pedidos guardados: {armazem.contar('pedidos')}")
        print(f"Por status: {armazem.contar_por('pedidos', 'status')}")
        falhas = armazem.buscar("pedidos", status="falha")
        print(f"Com falha: {[p['id'] + ' (' + p['parceiro'] + ')' for p in falhas]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
