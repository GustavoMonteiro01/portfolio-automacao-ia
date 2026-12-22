"""Cliente HTTP para coletar dados de uma API REST paginada (estudo).

O que este exemplo cobre:
- GET com tempo limite e cabeçalho de JSON;
- só http e https: outro esquema (``file://``) é recusado, também quando vem de ``proxima``;
- redirecionamento (301, 302...) só é seguido dentro do mesmo servidor;
- nova tentativa só para o que é temporário (429, 5xx, rede, conexão cortada no meio),
  com espera exponencial e respeito ao cabeçalho ``Retry-After``;
- erro 4xx de verdade (400, 401, 404) falha na hora, sem insistir;
- paginação pelo campo ``proxima``, no mesmo servidor, com limite de páginas e proteção contra laço.

Só biblioteca padrão (``urllib``). A função ``dormir`` é injetável para os testes
não esperarem de verdade.
"""

from __future__ import annotations

import http.client
import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from urllib.parse import urljoin, urlsplit

log = logging.getLogger(__name__)

STATUS_TEMPORARIOS = {429, 500, 502, 503, 504}
ESPERA_MAXIMA_S = 30.0


class ErroDeApi(RuntimeError):
    """A API não respondeu com JSON válido depois das tentativas permitidas."""

    def __init__(self, mensagem: str, status: int | None = None) -> None:
        super().__init__(mensagem)
        self.status = status


class _RedirecionaSoNoMesmoServidor(urllib.request.HTTPRedirectHandler):
    """Só segue redirecionamento para o mesmo servidor e o mesmo esquema (https não cai para http)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # assinatura do urllib
        origem, destino = urlsplit(req.full_url), urlsplit(newurl)
        if (destino.scheme, destino.netloc) != (origem.scheme, origem.netloc):
            raise ErroDeApi(f"redirecionamento recusado para {newurl}", status=code)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_ABRIR = urllib.request.build_opener(_RedirecionaSoNoMesmoServidor).open


def _espera(tentativa: int, espera_base: float, retry_after: str | None) -> float:
    """Segundos até a próxima tentativa: Retry-After, se vier em segundos; senão exponencial."""
    if retry_after and retry_after.strip().isascii() and retry_after.strip().isdecimal():
        return min(float(retry_after), ESPERA_MAXIMA_S)
    return min(espera_base * 2 ** (tentativa - 1), ESPERA_MAXIMA_S)


def buscar_json(
    url: str,
    *,
    tentativas: int = 3,
    espera_base: float = 0.5,
    timeout: float = 10.0,
    dormir: Callable[[float], None] | None = None,
) -> object:
    """Faz GET e devolve o JSON da resposta, com nova tentativa para falha temporária."""
    if tentativas < 1:
        raise ValueError("tentativas deve ser pelo menos 1")
    if urlsplit(url).scheme not in ("http", "https"):
        raise ErroDeApi(f"só http e https são aceitos: {url}")
    dormir = dormir or time.sleep
    pedido = urllib.request.Request(url, headers={"Accept": "application/json"})
    for tentativa in range(1, tentativas + 1):
        retry_after = None
        try:
            with _ABRIR(pedido, timeout=timeout) as resposta:
                corpo = resposta.read()
            try:
                return json.loads(corpo.decode("utf-8"))
            except (ValueError, RecursionError) as erro:  # não UTF-8, malformado ou extremo
                raise ErroDeApi(f"resposta não é JSON válido: {url}") from erro
        except urllib.error.HTTPError as erro:
            erro.close()  # libera a conexão da resposta de erro
            if erro.code not in STATUS_TEMPORARIOS:
                raise ErroDeApi(f"HTTP {erro.code} em {url}", status=erro.code) from erro
            retry_after = erro.headers.get("Retry-After")
            motivo = f"HTTP {erro.code}"
            status: int | None = erro.code
        except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError) as erro:
            # URLError: servidor fora do ar; HTTPException: resposta cortada ou malformada
            # (IncompleteRead, RemoteDisconnected, BadStatusLine); ConnectionError: conexão resetada.
            motivo = f"falha de rede ({type(erro).__name__})"
            status = None
        if tentativa == tentativas:
            raise ErroDeApi(f"{motivo} em {url} após {tentativas} tentativas", status=status)
        segundos = _espera(tentativa, espera_base, retry_after)
        log.warning("%s em %s; nova tentativa em %.1fs (%d/%d)", motivo, url, segundos, tentativa, tentativas)
        dormir(segundos)
    raise AssertionError("inalcançável")  # pragma: no cover


def coletar_paginas(url_inicial: str, *, max_paginas: int = 100, **opcoes) -> Iterator[dict]:
    """Percorre ``{"dados": [...], "proxima": "<url ou null>"}`` e devolve cada item."""
    url: str | None = url_inicial
    servidor = urlsplit(url_inicial)[:2]  # esquema e endereço
    visitadas: set[str] = set()
    while url:
        if urlsplit(url)[:2] != servidor:
            raise ErroDeApi(f"paginação apontou para outro servidor: {url}")
        if url in visitadas:
            raise ErroDeApi(f"paginação em laço: {url} já foi lida")
        if len(visitadas) >= max_paginas:
            raise ErroDeApi(f"mais de {max_paginas} páginas: interrompido por segurança")
        visitadas.add(url)
        pagina = buscar_json(url, **opcoes)
        if not isinstance(pagina, dict) or not isinstance(pagina.get("dados"), list):
            raise ErroDeApi(f"página fora do formato esperado: {url}")
        yield from pagina["dados"]
        proxima = pagina.get("proxima")
        url = urljoin(url, proxima) if isinstance(proxima, str) and proxima else None
