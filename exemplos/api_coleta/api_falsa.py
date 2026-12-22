"""API REST falsa e local, para a demonstração e os testes rodarem sem internet.

Cada rota tem uma fila de respostas (status, corpo, cabeçalhos). A última resposta
da fila se repete, então ``[(503, ...), (200, ...)]`` simula uma falha temporária
seguida de sucesso. Status ``CORTAR`` fecha a conexão sem responder. Os dados são simulados.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

Resposta = tuple[int, object, dict[str, str]]
CORTAR = 0  # status especial: o servidor fecha a conexão sem mandar resposta


def _pagina(dados: list[dict], proxima: str | None) -> dict:
    return {"dados": dados, "proxima": proxima}


def rotas_de_exemplo() -> dict[str, list[Resposta]]:
    """Três páginas de pedidos simulados; a primeira falha uma vez com 503."""
    status = ["sucesso", "sucesso", "falha", "sucesso", "pendente"]
    parceiros = ["parceiro-a", "parceiro-b", "parceiro-c"]
    pedidos = [
        {
            "id": f"P{n:03d}",
            "parceiro": parceiros[n % 3],
            "status": status[n % 5],
            "itens": [{"sku": f"SKU-{50 * (1 + n % 4)}", "qtd": 1 + n % 2}],
        }
        for n in range(1, 13)
    ]
    return {
        "/pedidos?pagina=1": [
            (503, {"erro": "instável"}, {"Retry-After": "1"}),
            (200, _pagina(pedidos[:5], "/pedidos?pagina=2"), {}),
        ],
        "/pedidos?pagina=2": [(200, _pagina(pedidos[5:10], "/pedidos?pagina=3"), {})],
        "/pedidos?pagina=3": [(200, _pagina(pedidos[10:], None), {})],
    }


@contextmanager
def servidor(rotas: dict[str, list[Resposta]]) -> Iterator[str]:
    """Sobe a API em 127.0.0.1 numa porta livre e devolve a URL base."""
    filas = {rota: list(respostas) for rota, respostas in rotas.items()}
    trava = threading.Lock()

    class Manipulador(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # nome exigido pelo http.server
            with trava:
                fila = filas.get(self.path)
                if not fila:
                    status, corpo, cabecalhos = 404, {"erro": "rota inexistente"}, {}
                else:
                    status, corpo, cabecalhos = fila.pop(0) if len(fila) > 1 else fila[0]
            if status == CORTAR:
                self.close_connection = True
                return
            dados = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            for nome, valor in cabecalhos.items():
                self.send_header(nome, valor)
            self.end_headers()
            self.wfile.write(dados)

        def log_message(self, *_: object) -> None:  # silencia o log padrão no terminal
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Manipulador)
    linha = threading.Thread(target=http.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    linha.start()
    try:
        yield f"http://127.0.0.1:{http.server_address[1]}"
    finally:
        http.shutdown()
        http.server_close()
