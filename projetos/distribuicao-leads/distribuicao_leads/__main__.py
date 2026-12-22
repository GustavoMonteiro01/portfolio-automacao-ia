"""Linha de comando: python -m distribuicao_leads <comando>."""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import threading
from datetime import timedelta
from pathlib import Path

from . import demo
from .adaptadores.avisos import criar_canais, criar_evento_saida
from .adaptadores.crm import CRMHttp
from .adaptadores.llm import LLMHttp
from .agentes.pesquisa_empresa import FonteCadastro, FonteSite, pesquisar
from .assinatura import Assinador
from .auditoria import auditar, relatorio_csv, resumo
from .config import Config, ConfigErro, carregar_env, ler_json
from .entrada import Mapeamento
from .modelos import Lead
from .normalizacao import normalizar_lead
from .repositorio import Repositorio
from .servico import Servico
from .servidor import criar_servidor, iniciar_trabalhadores
from .tempo import agora_utc


def _llm(pasta: Path):
    """Sem LLM_URL, o serviço funciona sem IA."""
    return LLMHttp(ler_json(pasta, "llm")) if os.environ.get("LLM_URL") else None


def _fontes(cfg: Config) -> list:
    return [FonteCadastro(), FonteSite(cfg.pesquisa["paginas"])]


def _repositorio() -> Repositorio:
    caminho = Path(os.environ.get("BANCO", "dados/leads.db"))
    caminho.parent.mkdir(parents=True, exist_ok=True)
    return Repositorio(str(caminho))


def _servico(cfg: Config, repo: Repositorio) -> Servico:
    url = os.environ.get("URL_PUBLICA", "")
    if not url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        raise ConfigErro("URL_PUBLICA deve começar com https://")
    return Servico(
        cfg, repo, CRMHttp(ler_json(cfg.pasta, "crm"), cfg.fuso), _llm(cfg.pasta), _fontes(cfg),
        criar_canais(cfg.canais), Assinador(os.environ.get("SEGREDO_LINKS", "")), url,
        criar_evento_saida(),
    )


def _entradas(pasta: Path) -> dict:
    entradas = ler_json(pasta, "entradas")
    for nome, dados in entradas["formularios"].items():
        Mapeamento(nome, dados)
    return entradas


def _servir(cfg: Config, args) -> None:
    repo = _repositorio()
    servico = _servico(cfg, repo)
    servidor = criar_servidor(servico, _entradas(cfg.pasta), (args.endereco, args.porta))
    recuperadas = repo.recuperar_jobs()
    repo.enfileirar("indice", None, agora_utc(), agora_utc().isoformat())
    parar = threading.Event()
    trabalhadores = iniciar_trabalhadores(servico, parar)
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=servidor.shutdown).start())
    print(f"No ar em http://{args.endereco}:{args.porta} ({recuperadas} tarefas retomadas)", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        parar.set()
        for trabalhador in trabalhadores:
            trabalhador.join(timeout=30)
        servidor.server_close()
        repo.fechar()


def main() -> int:
    parser = argparse.ArgumentParser(prog="distribuicao_leads", description=__doc__)
    parser.add_argument("--config", default="config", help="pasta de configuração")
    comandos = parser.add_subparsers(dest="comando", required=True)
    comandos.add_parser("demo", help="roda os 8 cenários com dados fictícios")
    servir = comandos.add_parser("servir", help="inicia o serviço")
    servir.add_argument("--endereco", default="127.0.0.1")
    servir.add_argument("--porta", type=int, default=8080)
    comandos.add_parser("verificar", help="confere a configuração, sem chamar ferramentas externas")
    comandos.add_parser("auditar", help="lista as divergências de agora")
    relatorio = comandos.add_parser("relatorio", help="resumo do período")
    relatorio.add_argument("--dias", type=int, default=7)
    relatorio.add_argument("--csv", metavar="ARQUIVO", help="grava também as linhas em CSV")
    comandos.add_parser("reprocessar", help="reabre as tarefas que pararam por erro")
    pesquisa = comandos.add_parser("pesquisar", help="roda só o agente de pesquisa de empresa")
    pesquisa.add_argument("--empresa", required=True)
    pesquisa.add_argument("--site", required=True)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if args.comando == "demo":
            logging.disable(logging.WARNING)
            demo.executar(args.config)
            return 0
        carregar_env(Path(".env"))
        cfg = Config.carregar(args.config)
        if args.comando == "servir":
            _servir(cfg, args)
        elif args.comando == "verificar":
            entradas = _entradas(cfg.pasta)
            repo = Repositorio(":memory:")
            _servico(cfg, repo)
            repo.fechar()
            tokens = [d["variavel_token"] for d in entradas["formularios"].values()]
            if "crm" in entradas:
                tokens.append(entradas["crm"]["variavel_token"])
            ausentes = [t for t in tokens if not os.environ.get(t)]
            print("Configuração válida.")
            print("Agentes de IA: " + ("ligados" if os.environ.get("LLM_URL") else "desligados (sem LLM_URL)"))
            if ausentes:
                print("Entradas que vão recusar tudo por falta de token: " + ", ".join(sorted(set(ausentes))))
        elif args.comando == "auditar":
            repo = _repositorio()
            servico = _servico(cfg, repo)
            servico.atualizar_indice()
            achados = auditar(cfg, repo, servico.crm, agora_utc())
            print("\n".join(achados) or "Nenhuma divergência.")
        elif args.comando == "relatorio":
            repo = _repositorio()
            desde = agora_utc() - timedelta(days=args.dias)
            print(resumo(cfg, repo, desde))
            if args.csv:
                Path(args.csv).write_text(relatorio_csv(cfg, repo, desde), encoding="utf-8-sig")
        elif args.comando == "reprocessar":
            print(f"{_repositorio().reabrir_falhas(agora_utc())} tarefas reabertas")
        elif args.comando == "pesquisar":
            lead = normalizar_lead(Lead(empresa=args.empresa, site=args.site), cfg.dominios_genericos)
            resultado = pesquisar(
                lead.dicionario(), None, _llm(cfg.pasta), _fontes(cfg), cfg.pesquisa["criterios"],
                cfg.texto_prompt("pesquisa-empresa"), cfg.pesquisa["tempo_limite_s"],
            )
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
    except (ConfigErro, ValueError, KeyError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
