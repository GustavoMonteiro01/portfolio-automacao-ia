"""Cliente HTTP mínimo para APIs configuradas pelo administrador."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

LIMITE_RESPOSTA = 20_000_000


class ErroExterno(RuntimeError):
    """Falha de uma ferramenta externa. A mensagem não inclui URL nem dados do lead."""

    def __init__(self, operacao: str, detalhe: str, codigo: int | None = None):
        super().__init__(f"{operacao}: {detalhe}")
        self.codigo = codigo


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    """Não segue redirecionamento, para a credencial não ir parar em outro endereço."""

    def redirect_request(self, *args, **kwargs):
        return None


_abridor = urllib.request.build_opener(_SemRedirecionar)


def requisitar(
    operacao: str, metodo: str, url: str, cabecalhos: dict[str, str],
    corpo: Any = None, limite_s: float = 15,
) -> Any:
    if urlsplit(url).scheme not in ("http", "https"):
        raise ErroExterno(operacao, "a URL deve começar com http ou https")
    dados = None
    cabecalhos = {"Accept": "application/json", "User-Agent": "distribuicao-leads/1.0", **cabecalhos}
    if corpo is not None:
        dados = corpo if isinstance(corpo, bytes) else json.dumps(corpo, ensure_ascii=False).encode()
        cabecalhos["Content-Type"] = "application/json; charset=utf-8"
    pedido = urllib.request.Request(url, data=dados, headers=cabecalhos, method=metodo)
    try:
        with _abridor.open(pedido, timeout=limite_s) as resposta:
            texto = resposta.read(LIMITE_RESPOSTA)
    except urllib.error.HTTPError as erro:
        erro.close()
        raise ErroExterno(operacao, f"resposta HTTP {erro.code}", erro.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as erro:
        raise ErroExterno(operacao, f"sem conexão ({type(erro).__name__})") from None
    if not texto.strip():
        return None
    try:
        return json.loads(texto)
    except ValueError:
        return None
