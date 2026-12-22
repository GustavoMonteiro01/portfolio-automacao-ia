"""Leitura de páginas públicas com proteção contra acesso à rede interna.

O domínio vem do formulário, ou seja, de um desconhecido. Por isso o endereço IP é
conferido antes da conexão, e a conexão é feita nesse mesmo IP.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

AGENTE = "distribuicao-leads/1.0"
TAMANHO_MAXIMO = 400_000


class PaginaRecusada(RuntimeError):
    pass


class _ConexaoFixa(http.client.HTTPSConnection):
    """HTTPS que conecta no IP já conferido e valida o certificado pelo nome do host."""

    def __init__(self, host: str, ip: str, limite_s: float):
        super().__init__(host, 443, timeout=limite_s, context=ssl.create_default_context())
        self._ip = ip

    def connect(self) -> None:
        conexao = socket.create_connection((self._ip, 443), self.timeout)
        self.sock = self._context.wrap_socket(conexao, server_hostname=self.host)


def ip_publico(host: str) -> str:
    try:
        enderecos = {r[4][0] for r in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        raise PaginaRecusada("domínio não encontrado") from None
    for endereco in enderecos:
        ip = ipaddress.ip_address(endereco)
        if not ip.is_global or ip.is_multicast:
            raise PaginaRecusada("endereço fora da internet pública")
    if not enderecos:
        raise PaginaRecusada("domínio sem endereço")
    return sorted(enderecos, key=lambda e: ":" in e)[0]  # prefere IPv4


class _Texto(HTMLParser):
    _IGNORAR = {"script", "style", "noscript", "svg", "template"}

    def __init__(self) -> None:
        super().__init__()
        self.partes: list[str] = []
        self._dentro = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._IGNORAR:
            self._dentro += 1
        elif tag == "meta":
            dados = dict(attrs)
            if dados.get("name") == "description" and dados.get("content"):
                self.partes.append(dados["content"])

    def handle_endtag(self, tag):
        if tag in self._IGNORAR and self._dentro:
            self._dentro -= 1

    def handle_data(self, data):
        if not self._dentro and data.strip():
            self.partes.append(data)


def html_para_texto(html: str) -> str:
    leitor = _Texto()
    leitor.feed(html)
    return " ".join(" ".join(leitor.partes).split())


class NavegadorSeguro:
    def __init__(self, limite_s: float = 8):
        self.limite_s = limite_s
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}

    def _pedir(self, url: str) -> tuple[int, dict[str, str], bytes]:
        partes = urlsplit(url)
        host = partes.hostname or ""
        conexao = _ConexaoFixa(host, ip_publico(host), self.limite_s)
        caminho = (partes.path or "/") + (f"?{partes.query}" if partes.query else "")
        try:
            conexao.request("GET", caminho, headers={"User-Agent": AGENTE, "Accept": "text/html"})
            resposta = conexao.getresponse()
            cabecalhos = {k.lower(): v for k, v in resposta.getheaders()}
            return resposta.status, cabecalhos, resposta.read(TAMANHO_MAXIMO)
        except (OSError, http.client.HTTPException) as erro:
            raise PaginaRecusada(f"sem resposta ({type(erro).__name__})") from None
        finally:
            conexao.close()

    def _baixar(self, url: str) -> tuple[str, int, dict[str, str], bytes]:
        for _ in range(4):
            partes = urlsplit(url)
            if partes.scheme != "https" or partes.port not in (None, 443) or partes.username:
                raise PaginaRecusada("só páginas https na porta padrão")
            codigo, cabecalhos, corpo = self._pedir(url)
            if codigo in (301, 302, 303, 307, 308) and cabecalhos.get("location"):
                url = urljoin(url, cabecalhos["location"])
                continue
            return url, codigo, cabecalhos, corpo
        raise PaginaRecusada("redirecionamentos demais")

    def _permitido(self, url: str) -> bool:
        host = urlsplit(url).hostname or ""
        if host not in self._robots:
            regras = urllib.robotparser.RobotFileParser()
            try:
                _, codigo, _, corpo = self._baixar(f"https://{host}/robots.txt")
                regras.parse(corpo.decode("utf-8", "replace").splitlines() if codigo == 200 else [])
            except PaginaRecusada:
                regras.parse([])
            if len(self._robots) > 500:
                self._robots.clear()
            self._robots[host] = regras
        return self._robots[host].can_fetch(AGENTE, url)

    def abrir(self, url: str) -> tuple[str, str]:
        """Devolve o endereço final e o texto visível da página."""
        if not self._permitido(url):
            raise PaginaRecusada("robots.txt não permite")
        final, codigo, cabecalhos, corpo = self._baixar(url)
        if codigo != 200:
            raise PaginaRecusada(f"resposta HTTP {codigo}")
        if "html" not in cabecalhos.get("content-type", ""):
            raise PaginaRecusada("não é uma página HTML")
        return final, html_para_texto(corpo.decode("utf-8", "replace"))
