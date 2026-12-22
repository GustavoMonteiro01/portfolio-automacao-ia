"""Servidor HTTP: webhooks, páginas de aceite e decisões do gestor."""

from __future__ import annotations

import hmac
import json
import logging
import os
import threading
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .assinatura import TokenInvalido
from .entrada import Mapeamento
from .modelo_dados import ler

log = logging.getLogger(__name__)
TAMANHO_MAXIMO = 1_000_000


def _pagina(titulo: str, conteudo: str) -> str:
    return (
        "<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{escape(titulo)}</title><style>body{{font:17px/1.5 system-ui,sans-serif;max-width:560px;"
        "margin:48px auto;padding:0 20px;color:#16191d}button{font:inherit;font-weight:600;padding:12px 18px;"
        "border:0;border-radius:8px;background:#0b5d63;color:#fff;cursor:pointer;margin:6px 0;display:block}"
        f"</style></head><body><h1>{escape(titulo)}</h1>{conteudo}</body></html>"
    )


def _formulario(acao: str, token: str, opcoes: list[tuple[str, str]]) -> str:
    botoes = "".join(
        f"<button name='escolha' value='{escape(v, quote=True)}'>{escape(r)}</button>" for v, r in opcoes
    )
    return (
        f"<form method='post' action='{acao}'><input type='hidden' name='token' "
        f"value='{escape(token, quote=True)}'>{botoes}</form>"
    )


def _token_confere(recebido: str | None, variavel: str) -> bool:
    esperado = os.environ.get(variavel, "")
    return bool(esperado) and hmac.compare_digest((recebido or "").encode(), esperado.encode())


def criar_servidor(servico, entradas: dict, endereco: tuple[str, int]) -> ThreadingHTTPServer:
    mapas = {nome: Mapeamento(nome, dados) for nome, dados in entradas["formularios"].items()}
    eventos_crm = entradas.get("crm")

    class Tratador(BaseHTTPRequestHandler):
        server_version = "distribuicao-leads"
        sys_version = ""
        timeout = 15

        def log_message(self, formato, *args):
            # Sem a query string: ela carrega o token dos links.
            log.info("%s %s", self.command, urlsplit(self.path).path)

        def _responder(self, codigo: int, corpo: str, tipo: str) -> None:
            dados = corpo.encode()
            self.send_response(codigo)
            self.send_header("Content-Type", f"{tipo}; charset=utf-8")
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(dados)

        def _json(self, codigo: int, dados: dict) -> None:
            self._responder(codigo, json.dumps(dados, ensure_ascii=False), "application/json")

        def _html(self, codigo: int, titulo: str, conteudo: str = "") -> None:
            self._responder(codigo, _pagina(titulo, conteudo), "text/html")

        def _corpo(self) -> bytes | None:
            try:
                tamanho = int(self.headers.get("Content-Length", ""))
            except ValueError:
                tamanho = -1
            if not 0 <= tamanho <= TAMANHO_MAXIMO:
                self.close_connection = True
                self._json(413 if tamanho > 0 else 411, {"erro": "tamanho do corpo inválido"})
                return None
            return self.rfile.read(tamanho)

        def _proteger(self, tratar) -> None:
            try:
                tratar()
            except TokenInvalido as erro:
                self._html(403, "Link inválido", f"<p>{escape(str(erro))}.</p>")
            except Exception:
                log.exception("erro ao atender %s", urlsplit(self.path).path)
                self._json(500, {"erro": "erro interno"})

        def do_GET(self) -> None:
            self._proteger(self._get)

        def do_POST(self) -> None:
            self._proteger(self._post)

        def _get(self) -> None:
            partes = urlsplit(self.path)
            token = parse_qs(partes.query).get("token", [""])[0]
            agora = servico.relogio()
            if partes.path == "/saude":
                falhas = len(servico.repo.jobs("falhou"))
                self._json(200, {"situacao": "ok", "tarefas_com_falha": falhas})
            elif partes.path == "/aceite":
                # Abrir o link não aceita: antivírus de e-mail abre links sozinho.
                servico.assinador.abrir(token, "aceite", agora)
                self._html(200, "Aceitar este lead?", _formulario("/aceite", token, [("sim", "Aceitar lead")]))
            elif partes.path == "/empresa":
                dados = servico.assinador.abrir(token, "empresa", agora)
                conv = servico.repo.conversao(dados["c"])
                if conv["estado"] != "aguardando_gestor":
                    self._html(409, "Esta escolha já foi feita")
                    return
                opcoes = [(c["id"], c["nome"]) for c in conv["identificacao"]["candidatos"]]
                self._html(
                    200, "De qual empresa é este lead?",
                    _formulario("/empresa", token, opcoes + [("nova", "Nenhuma: é uma empresa nova")]),
                )
            elif partes.path == "/redistribuir":
                dados = servico.assinador.abrir(token, "redistribuir", agora)
                atual = servico.repo.conversao(dados["c"])["executivo_id"]
                opcoes = [
                    (e.id, e.nome) for e in servico.cfg.executivos.values() if e.ativo and e.id != atual
                ]
                self._html(200, "Passar o lead para quem?", _formulario("/redistribuir", token, opcoes))
            else:
                self._json(404, {"erro": "não encontrado"})

        def _post(self) -> None:
            corpo = self._corpo()
            if corpo is None:
                return
            caminho = urlsplit(self.path).path
            if caminho.startswith("/webhook/"):
                self._webhook(caminho.removeprefix("/webhook/"), corpo)
                return
            campos = parse_qs(corpo.decode("utf-8", "replace"))
            token = campos.get("token", [""])[0]
            escolha = campos.get("escolha", [""])[0]
            agora = servico.relogio()
            if caminho == "/aceite":
                titulo = {
                    "aceito": "Lead aceito. Bom contato!",
                    "ja_aceito": "Você já aceitou este lead",
                    "indisponivel": "Este lead não está mais com você",
                }[servico.aceitar(token)]
                self._html(200, titulo)
            elif caminho == "/empresa":
                dados = servico.assinador.abrir(token, "empresa", agora)
                feito = servico.confirmar_empresa(dados["c"], escolha)
                self._html(200 if feito else 409, "Empresa confirmada" if feito else "Esta escolha não vale mais")
            elif caminho == "/redistribuir":
                dados = servico.assinador.abrir(token, "redistribuir", agora)
                feito = servico.redistribuir(dados["c"], dados["r"], escolha)
                self._html(200 if feito else 409, "Lead redistribuído" if feito else "Este lead já mudou de situação")
            else:
                self._json(404, {"erro": "não encontrado"})

        def _webhook(self, nome: str, corpo: bytes) -> None:
            mapa = mapas.get(nome)
            if mapa:
                cabecalho, variavel = mapa.cabecalho_token, mapa.variavel_token
            elif nome == "crm" and eventos_crm:
                cabecalho, variavel = eventos_crm["cabecalho_token"], eventos_crm["variavel_token"]
            else:
                self._json(404, {"erro": "não encontrado"})
                return
            if not _token_confere(self.headers.get(cabecalho), variavel):
                self._json(401, {"erro": "não autorizado"})
                return
            try:
                dados = json.loads(corpo)
                if not isinstance(dados, dict):
                    raise ValueError("o corpo deve ser um objeto JSON")
                if mapa:
                    self._json(200, {"situacao": servico.receber(mapa, dados)})
                    return
            except ValueError as erro:
                log.warning("webhook %s recusado: %s", nome, str(erro)[:200])
                self._json(422, {"erro": str(erro)[:200]})
                return
            concluida = ler(dados, eventos_crm["campo_situacao"]) in eventos_crm["valores_concluida"]
            tarefa = ler(dados, eventos_crm["campo_tarefa_id"])
            marcada = bool(
                concluida and tarefa and servico.repo.marcar_primeiro_contato(str(tarefa), servico.relogio())
            )
            self._json(200, {"situacao": "registrado" if marcada else "ignorado"})

    return ThreadingHTTPServer(endereco, Tratador)


def iniciar_trabalhadores(servico, parar: threading.Event, intervalo_s: float = 2) -> list[threading.Thread]:
    """Uma trilha para a entrega e outra para a pesquisa, que não pode segurar a entrega."""

    def ciclo(trilha: str) -> None:
        while not parar.is_set():
            try:
                if trilha == "entrega":
                    servico.agendar_rotinas()
                servico.rodar_pendentes(trilha)
            except Exception:
                log.exception("erro no trabalhador %s", trilha)
            parar.wait(intervalo_s)

    threads = [threading.Thread(target=ciclo, args=(t,), name=t) for t in ("entrega", "pesquisa")]
    for thread in threads:
        thread.start()
    return threads
