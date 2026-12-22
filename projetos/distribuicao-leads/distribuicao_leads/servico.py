"""Orquestrador: executa o fluxo de distribuição, uma tarefa de cada vez.

Estados: recebido → (aguardando_gestor) → aguardando_oportunidade → gravado →
aguardando_aceite → aceito. Pedido de atendimento termina em "atendimento".
Cada etapa gravada não se repete. Se o CRM criar a tarefa e a resposta se perder, a nova
tentativa pode criar uma segunda: ver "Limites conhecidos" no README.
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from . import mensagens
from .agentes.analise_lead import analisar
from .agentes.pesquisa_empresa import pesquisar, resumo_texto
from .assinatura import Assinador, TokenInvalido
from .auditoria import auditar
from .config import Config, Executivo
from .entrada import Mapeamento
from .identificacao import identificar
from .modelos import Lead, Mensagem
from .normalizacao import normalizar_lead, porte_numerico
from .repositorio import Repositorio
from .tempo import agora_utc, de_texto, para_texto

log = logging.getLogger(__name__)
MAX_TENTATIVAS = 6


class Servico:
    def __init__(
        self, cfg: Config, repo: Repositorio, crm, llm, fontes: list, canais: list,
        assinador: Assinador, url_publica: str, evento_saida=None, relogio=agora_utc,
    ):
        self.cfg, self.repo, self.crm, self.llm = cfg, repo, crm, llm
        self.fontes, self.canais, self.assinador = fontes, canais, assinador
        self.url = url_publica.rstrip("/")
        self.evento_saida, self.relogio = evento_saida, relogio
        self.fuso = ZoneInfo(cfg.fuso)
        self._tarefas = {
            "processar": self._processar,
            "decidir": self._decidir,
            "oportunidade": self._oportunidade,
            "gravar": self._gravar,
            "avisar": self._avisar,
            "pesquisar": self._pesquisar,
            "evento": self._evento,
            "lembrete": self._lembrete,
            "alerta": self._alerta,
            "lembrete_gestor": self._lembrete_gestor,
            "diario": self._diario,
            "indice": self._indice,
        }

    # ---- entrada ----

    def receber(self, mapa: Mapeamento, corpo: dict) -> str:
        """Etapa 2 e decisão D1. Só grava; o resto roda em segundo plano."""
        if not mapa.interessa(corpo):
            return "ignorado"
        chave, lead = mapa.converter(corpo)
        normalizar_lead(lead, self.cfg.dominios_genericos, self.cfg.ddi)
        if not lead.email and not lead.telefone:
            raise ValueError("lead sem e-mail e sem telefone válidos")
        _, nova = self.repo.registrar_conversao(chave, mapa.nome, corpo, lead, self.relogio())
        return "recebido" if nova else "reenvio"

    # ---- execução ----

    def rodar_pendentes(self, trilha: str | None = None) -> int:
        """Executa tudo que já venceu. Devolve a quantidade de tarefas executadas."""
        feitas = 0
        while job := self.repo.pegar_job(trilha, self.relogio()):
            self._executar(job)
            feitas += 1
        return feitas

    def _executar(self, job: dict) -> None:
        try:
            nova_data = self._tarefas[job["tipo"]](job)
            if nova_data:
                self.repo.adiar_job(job["id"], nova_data)
            else:
                self.repo.concluir_job(job["id"])
        except Exception as erro:
            descricao = f"{type(erro).__name__}: {erro}"[:500]
            log.error("tarefa %s da conversão %s falhou: %s", job["tipo"], job["conversao_id"], descricao)
            if job["tentativas"] + 1 < MAX_TENTATIVAS:
                espera = timedelta(minutes=2 ** job["tentativas"])
                self.repo.adiar_job(job["id"], self.relogio() + espera, descricao)
            else:
                self.repo.falhar_job(job["id"], descricao)
                self._avisar_falha(job, descricao)

    def _avisar_falha(self, job: dict, descricao: str) -> None:
        try:
            linhas = [("Etapa", job["tipo"]), ("Erro", descricao)]
            if job["conversao_id"]:
                conv = self.repo.conversao(job["conversao_id"])
                linhas = mensagens.dados_lead(conv) + linhas
            self._enviar(
                f"falha:{job['id']}",
                mensagens.montar(
                    self.cfg.gestor_email, "Falha na distribuição: trate este item à mão", linhas,
                    ["O serviço tentou várias vezes e parou. Depois de corrigir a causa, use o "
                     "comando reprocessar."],
                ),
            )
        except Exception as erro:
            log.critical("não foi possível avisar o gestor sobre a falha: %s", erro)

    def _enviar(self, chave: str, mensagem: Mensagem) -> None:
        """Envia por todos os canais. O que já saiu não sai de novo em outra tentativa."""
        erros = []
        for canal in self.canais:
            if self.repo.aviso_enviado(chave, canal.nome):
                continue
            try:
                canal.enviar(mensagem)
                self.repo.registrar_aviso(chave, canal.nome, self.relogio())
            except Exception as erro:
                erros.append(f"{canal.nome}: {erro}")
        if erros:
            raise RuntimeError("aviso não enviado: " + "; ".join(erros))

    # ---- identificação e decisão ----

    def _processar(self, job: dict) -> None:
        conv = self.repo.conversao(job["conversao_id"])
        if conv["estado"] != "recebido":
            return
        lead = Lead(**conv["lead"])
        ident = identificar(lead, self.crm, self.repo, self.cfg.identificacao["nome_exato"])
        self.repo.atualizar(
            conv["id"], identificacao=ident.dicionario(), empresa_id=ident.empresa_id,
            contato_id=ident.contato_id,
        )
        if ident.situacao == "conflito":
            conv = self.repo.conversao(conv["id"])
            self._enviar(f"conflito:{conv['id']}", self._mensagem_conflito(conv))
            prazo = self.cfg.expediente.somar(self.relogio(), self.cfg.sla["alerta_min"])
            self.repo.enfileirar("lembrete_gestor", conv["id"], prazo)
            self.repo.atualizar(conv["id"], se_estado="recebido", estado="aguardando_gestor")
            return
        self._decidir(job)

    def _mensagem_conflito(self, conv: dict, lembrete: bool = False) -> Mensagem:
        ident = conv["identificacao"]
        token = self.assinador.assinar("empresa", conv["id"], conv["rodada"], self.relogio())
        return mensagens.montar(
            self.cfg.gestor_email,
            ("Lembrete: " if lembrete else "") + f"Confirme a empresa: {mensagens.nome_empresa(conv)}",
            mensagens.dados_lead(conv) + [
                ("Motivo", ident["motivo"]),
                ("Empresas possíveis", ", ".join(c["nome"] for c in ident["candidatos"])),
            ],
            ["O lead só será distribuído depois da sua escolha."],
            [("Escolher a empresa", f"{self.url}/empresa?token={token}")],
        )

    def _lembrete_gestor(self, job: dict) -> None:
        conv = self.repo.conversao(job["conversao_id"])
        if conv["estado"] == "aguardando_gestor":
            self._enviar(f"conflito_lembrete:{conv['id']}", self._mensagem_conflito(conv, True))

    def confirmar_empresa(self, conversao_id: int, escolha: str) -> bool:
        """Resposta do gestor ao conflito: id de um candidato ou "nova"."""
        conv = self.repo.conversao(conversao_id)
        candidatos = {c["id"] for c in (conv["identificacao"] or {}).get("candidatos", [])}
        if escolha != "nova" and escolha not in candidatos:
            return False
        with self.repo.transacao():
            mudou = self.repo.atualizar(
                conversao_id, se_estado="aguardando_gestor", estado="empresa_confirmada",
                empresa_id=None if escolha == "nova" else escolha,
            )
            if mudou:
                self.repo.enfileirar("decidir", conversao_id, self.relogio())
        return mudou

    def _dono_ativo(self, dono_id: str | None) -> Executivo | None:
        """Ativo precisa valer nos dois lugares: em regras.json e no CRM."""
        executivo = self.cfg.por_crm.get(dono_id or "")
        if executivo and executivo.ativo and self.crm.usuario_ativo(executivo.crm_id):
            return executivo
        return None

    def _decidir(self, job: dict) -> None:
        """Etapas 6 a 8, com as decisões D4, D5 e D6."""
        conv = self.repo.conversao(job["conversao_id"])
        if conv["estado"] not in ("recebido", "empresa_confirmada"):
            return
        agora = self.relogio()
        empresa = self.crm.obter_empresa(conv["empresa_id"]) if conv["empresa_id"] else None
        livre = bool(empresa and (empresa.status or "").lower() in self.cfg.status_livres)
        dono_id = None
        if empresa:
            dono_id = None if livre else empresa.dono_id
        elif conv["estado"] == "recebido":
            # Contato sem empresa vinculada: vale o dono do próprio contato.
            dono_id = (conv["identificacao"] or {}).get("contato_dono_id")
        dono = self._dono_ativo(dono_id)

        if not conv["analise"]:
            conv["analise"] = analisar(
                conv["lead"], self.llm, self.cfg.texto_prompt("analise-lead"),
                self.cfg.analise["tempo_limite_s"],
            )
        self.repo.atualizar(
            conv["id"], analise=conv["analise"], dono_lido=dono_id,
            empresa_nome=empresa.nome if empresa else None,
        )
        conv = self.repo.conversao(conv["id"])

        # D4: atendimento sai do rodízio.
        analise = conv["analise"]
        if (
            analise["tipo_pedido"] == "atendimento"
            and analise["confianca"] >= self.cfg.analise["confianca_minima"]
        ):
            destino = dono.email if dono else self.cfg.gestor_email
            self._enviar(
                f"atendimento:{conv['id']}",
                mensagens.montar(
                    destino, f"Pedido de atendimento: {mensagens.nome_empresa(conv)}",
                    mensagens.dados_lead(conv) + [("Análise (IA)", analise["resumo"])],
                    ["Classificado como atendimento. Não entrou no rodízio."],
                ),
            )
            self.repo.atualizar(
                conv["id"], estado="atendimento", decisao="atendimento",
                executivo_id=dono.id if dono else None, motivo="classificação do agente analise-lead",
            )
            return

        if not conv["executivo_id"]:
            self._escolher(conv, empresa, dono, dono_id, agora)
        with self.repo.transacao():
            self.repo.atualizar(conv["id"], estado="aguardando_oportunidade")
            self.repo.enfileirar("oportunidade", conv["id"], agora)
            if self.cfg.pesquisa["ativa"]:
                self.repo.enfileirar("pesquisar", conv["id"], agora, trilha="pesquisa")

    def _escolher(self, conv: dict, empresa, dono: Executivo | None, dono_id: str | None, agora) -> None:
        # D5: a carteira vem antes de qualquer outra regra.
        if dono:
            self.repo.atualizar(
                conv["id"], executivo_id=dono.id, decisao="carteira",
                motivo="empresa na carteira de executivo ativo", distribuido_em=para_texto(agora),
            )
            return
        if dono_id and dono_id not in self.cfg.por_crm:
            # Pode ser um cadastro esquecido. O lead não espera, mas o gestor fica sabendo.
            self._enviar(
                f"dono_desconhecido:{conv['id']}",
                mensagens.montar(
                    self.cfg.gestor_email, f"Dono fora do cadastro: {mensagens.nome_empresa(conv)}",
                    mensagens.dados_lead(conv) + [("Dono no CRM", dono_id)],
                    ["O dono desta empresa não está em regras.json. O lead seguiu para o rodízio."],
                ),
            )
        posse = self.cfg.executivo_ativo(
            self.repo.posse_provisoria(conv, self.cfg.posse_dias, agora)
        )
        if posse and self.crm.usuario_ativo(posse.crm_id):
            self.repo.atualizar(
                conv["id"], executivo_id=posse.id, decisao="posse_provisoria",
                motivo=f"recebeu lead desta empresa nos últimos {self.cfg.posse_dias} dias",
                distribuido_em=para_texto(agora),
            )
            return
        # D6: o porte do cadastro prevalece sobre o do formulário.
        faixas = self.cfg.porte["faixas"]
        porte = porte_numerico(empresa.porte if empresa else None, faixas)
        origem = "cadastro"
        if porte is None:
            porte, origem = porte_numerico(conv["lead"].get("porte"), faixas), "formulário"
        acima = porte is not None and porte > self.cfg.porte["limite"]
        fila = self.cfg.porte["fila_acima" if acima else "fila_padrao"]
        informado = empresa.porte if origem == "cadastro" else conv["lead"].get("porte")
        motivo = f"porte do {origem}: {informado}" if porte is not None else "porte não informado"
        ativos = {
            m for m in self.cfg.filas[fila]
            if (e := self.cfg.executivo_ativo(m)) and self.crm.usuario_ativo(e.crm_id)
        }
        escolhido = self.repo.sortear(
            conv["id"], fila, self.cfg.filas[fila], ativos, self.cfg.rodizio["modo"],
            self.cfg.rodizio["janela_volume_dias"], motivo, agora,
        )
        if not escolhido:
            raise RuntimeError(f"não há executivo ativo na fila {fila}")

    # ---- oportunidade e gravação ----

    def _oportunidade(self, job: dict) -> datetime | None:
        """Etapa 4 e decisão D2. Devolve a próxima data de consulta enquanto espera."""
        conv = self.repo.conversao(job["conversao_id"])
        if conv["estado"] != "aguardando_oportunidade":
            return None
        opcoes = self.cfg.oportunidade
        agora = self.relogio()
        recebido = de_texto(conv["recebido_em"])
        achadas = self.crm.buscar_oportunidades(conv["lead"]["email"], conv["lead"]["telefone"])
        corte = recebido - timedelta(minutes=opcoes["tolerancia_min"])
        # Oportunidade antiga do mesmo contato não pertence a esta conversão.
        recentes = [o for o in achadas if o.criada_em is None or o.criada_em >= corte]
        escolhida = max(recentes, key=lambda o: o.criada_em or recebido, default=None)
        if escolhida:
            campos = {
                "oportunidade_id": escolhida.id, "oportunidade_link": escolhida.link, "caminho": "A",
            }
        else:
            limite = recebido + timedelta(minutes=opcoes["espera_min"])
            if agora < limite:
                return min(limite, agora + timedelta(minutes=opcoes["intervalo_min"]))
            campos = {"caminho": "B"}
        with self.repo.transacao():
            self.repo.atualizar(conv["id"], **campos)
            self.repo.enfileirar("gravar", conv["id"], agora, str(conv["rodada"]))
        return None

    def _gravar(self, job: dict) -> None:
        """Etapa 9. Caminho A atualiza a oportunidade; caminho B só cria a tarefa no contato."""
        conv = self.repo.conversao(job["conversao_id"])
        if conv["estado"] != "aguardando_oportunidade":
            return
        executivo = self.cfg.executivos[conv["executivo_id"]]
        if conv["caminho"] == "A":
            self.crm.atualizar_oportunidade(
                conv["oportunidade_id"], executivo.crm_id,
                {
                    "decisao": conv["decisao"],
                    "motivo_decisao": conv["motivo"],
                    "resumo_analise": (conv["analise"] or {}).get("resumo") or None,
                    "resumo_pesquisa": resumo_texto(conv["pesquisa"]) or None,
                },
            )
        elif not conv["contato_id"]:
            # A integração pode ter criado o contato durante a espera.
            contatos = self.crm.buscar_contatos(
                email=conv["lead"]["email"], telefone=None if conv["lead"]["email"] else conv["lead"]["telefone"]
            )
            if contatos:
                conv["contato_id"] = contatos[0].id
                self.repo.atualizar(conv["id"], contato_id=conv["contato_id"])

        if not conv["tarefa_id"] and (conv["oportunidade_id"] or conv["contato_id"]):
            prazo = self.cfg.expediente.somar(self.relogio(), self.cfg.sla["alerta_min"])
            descricao = conv["lead"].get("motivo") or ""
            if conv["caminho"] == "B":
                descricao = f"Oportunidade ainda não criada. {descricao}".strip()
            tarefa = self.crm.criar_tarefa(
                f"Primeiro contato: {mensagens.nome_empresa(conv)}", descricao, prazo,
                executivo.crm_id, conv["contato_id"], conv["oportunidade_id"],
            )
            self.repo.atualizar(conv["id"], tarefa_id=tarefa)

        if conv["caminho"] == "B":
            sem_tarefa = not conv["contato_id"]
            self._enviar(
                f"sem_oportunidade:{conv['id']}",
                mensagens.montar(
                    self.cfg.gestor_email, f"Oportunidade não criada: {mensagens.nome_empresa(conv)}",
                    mensagens.dados_lead(conv) + [("Entregue a", executivo.nome)],
                    ["A oportunidade não apareceu no CRM dentro do prazo. O lead foi entregue assim mesmo."]
                    + (["O contato também não existe no CRM, então não há tarefa."] if sem_tarefa else []),
                ),
            )
        with self.repo.transacao():
            self.repo.atualizar(conv["id"], estado="gravado")
            self.repo.enfileirar("avisar", conv["id"], self.relogio(), str(conv["rodada"]))

    # ---- aviso, aceite e prazos ----

    def _avisar(self, job: dict) -> None:
        """Etapa 10. O prazo começa a contar no primeiro envio."""
        conv = self.repo.conversao(job["conversao_id"])
        if conv["estado"] not in ("gravado", "aguardando_aceite"):
            return
        executivo = self.cfg.executivos[conv["executivo_id"]]
        rodada = str(conv["rodada"])
        if conv["estado"] == "gravado":
            agora = self.relogio()
            somar = self.cfg.expediente.somar
            with self.repo.transacao():
                self.repo.atualizar(conv["id"], estado="aguardando_aceite", avisado_em=para_texto(agora))
                self.repo.enfileirar("lembrete", conv["id"], somar(agora, self.cfg.sla["lembrete_min"]), rodada)
                self.repo.enfileirar("alerta", conv["id"], somar(agora, self.cfg.sla["alerta_min"]), rodada)
                if self.evento_saida:
                    self.repo.enfileirar("evento", conv["id"], agora, rodada)
            conv = self.repo.conversao(conv["id"])
        self._enviar(
            f"lead:{conv['id']}:{rodada}",
            mensagens.novo_lead(conv, executivo, self._prazo(conv), self._link_aceite(conv)),
        )

    def _prazo(self, conv: dict) -> str:
        limite = self.cfg.expediente.somar(de_texto(conv["avisado_em"]), self.cfg.sla["alerta_min"])
        return limite.astimezone(self.fuso).strftime("%d/%m/%Y %H:%M")

    def _link_aceite(self, conv: dict) -> str:
        token = self.assinador.assinar(
            "aceite", conv["id"], conv["rodada"], self.relogio(), conv["executivo_id"]
        )
        return f"{self.url}/aceite?token={token}"

    def aceitar(self, token: str) -> str:
        """Devolve "aceito", "ja_aceito" ou "indisponivel" (redistribuído ou encerrado)."""
        dados = self.assinador.abrir(token, "aceite", self.relogio())
        if self.repo.aceitar(dados["c"], dados["e"], dados["r"], self.relogio()):
            return "aceito"
        conv = self.repo.conversao(dados["c"])
        mesma = conv["executivo_id"] == dados["e"] and conv["rodada"] == dados["r"]
        return "ja_aceito" if mesma and conv["aceito_em"] else "indisponivel"

    def _lembrete(self, job: dict) -> None:
        conv = self.repo.conversao(job["conversao_id"])
        if conv["estado"] != "aguardando_aceite" or not job["chave"].endswith(f":{conv['rodada']}"):
            return
        self._enviar(
            f"lembrete:{conv['id']}:{conv['rodada']}",
            mensagens.montar(
                self.cfg.executivos[conv["executivo_id"]].email,
                f"Lembrete, lead sem aceite: {mensagens.nome_empresa(conv)}",
                mensagens.dados_lead(conv) + [("Primeiro contato até", self._prazo(conv))],
                links=[("Aceitar lead", self._link_aceite(conv))],
            ),
        )

    def _alerta(self, job: dict) -> None:
        conv = self.repo.conversao(job["conversao_id"])
        if conv["estado"] != "aguardando_aceite" or not job["chave"].endswith(f":{conv['rodada']}"):
            return
        self.repo.atualizar(conv["id"], sla_estourado=1)
        token = self.assinador.assinar("redistribuir", conv["id"], conv["rodada"], self.relogio())
        self._enviar(
            f"alerta:{conv['id']}:{conv['rodada']}",
            mensagens.montar(
                self.cfg.gestor_email, f"Prazo vencido sem aceite: {mensagens.nome_empresa(conv)}",
                mensagens.dados_lead(conv)
                + [("Com quem está", self.cfg.executivos[conv["executivo_id"]].nome)],
                links=[("Redistribuir", f"{self.url}/redistribuir?token={token}")],
            ),
        )

    def redistribuir(self, conversao_id: int, rodada: int, executivo_id: str) -> bool:
        """O gestor passa o lead a outro executivo. O link de aceite anterior deixa de valer."""
        if not self.cfg.executivo_ativo(executivo_id):
            return False
        with self.repo.transacao():
            conv = self.repo.conversao(conversao_id)
            if conv["rodada"] != rodada or conv["estado"] != "aguardando_aceite":
                return False
            self.repo.atualizar(
                conversao_id, executivo_id=executivo_id, decisao="redistribuido",
                motivo="escolha do gestor", rodada=rodada + 1, tarefa_id=None, avisado_em=None,
                distribuido_em=para_texto(self.relogio()), estado="aguardando_oportunidade",
            )
            self.repo.enfileirar("gravar", conversao_id, self.relogio(), str(rodada + 1))
        return True

    # ---- em paralelo ----

    def _pesquisar(self, job: dict) -> None:
        """Etapa 7b. Se terminar antes do aviso, entra nele; de todo modo, vai para o CRM."""
        conv = self.repo.conversao(job["conversao_id"])
        if conv["estado"] == "anonimizado":
            return
        if not conv["pesquisa"]:
            empresa = self.crm.obter_empresa(conv["empresa_id"]) if conv["empresa_id"] else None
            resultado = pesquisar(
                conv["lead"], asdict(empresa) if empresa else None, self.llm, self.fontes,
                self.cfg.pesquisa["criterios"], self.cfg.texto_prompt("pesquisa-empresa"),
                self.cfg.pesquisa["tempo_limite_s"],
            )
            self.repo.atualizar(conv["id"], pesquisa=resultado)
            conv = self.repo.conversao(conv["id"])
        resumo = resumo_texto(conv["pesquisa"])
        if resumo and conv["oportunidade_id"]:
            self.crm.atualizar_oportunidade(conv["oportunidade_id"], None, {"resumo_pesquisa": resumo})

    def _evento(self, job: dict) -> None:
        """Informa outra ferramenta sobre o executivo já escolhido. Ela não decide nada."""
        conv = self.repo.conversao(job["conversao_id"])
        executivo = self.cfg.executivos[conv["executivo_id"]]
        self.evento_saida.publicar(
            "lead.distribuido",
            {
                "id": conv["id"], "rodada": conv["rodada"], "decisao": conv["decisao"],
                "executivo": {"id": executivo.id, "email": executivo.email},
                "lead": {c: conv["lead"].get(c) for c in ("nome", "email", "telefone", "empresa")},
                "oportunidade_id": conv["oportunidade_id"],
            },
        )

    # ---- rotina diária ----

    def agendar_rotinas(self) -> None:
        """Garante a rotina de hoje na fila. Pode ser chamado quantas vezes for preciso."""
        hoje = self.relogio().astimezone(self.fuso).date()
        quando = datetime.combine(hoje, time.fromisoformat(self.cfg.hora_diaria), self.fuso)
        self.repo.enfileirar("diario", None, quando, hoje.isoformat())

    def atualizar_indice(self) -> int:
        empresas = self.crm.listar_empresas()
        self.repo.substituir_indice(empresas, self.cfg.dominios_genericos)
        return len(empresas)

    def _indice(self, job: dict) -> None:
        self.atualizar_indice()

    def _diario(self, job: dict) -> None:
        self.atualizar_indice()
        if self.cfg.retencao_dias > 0:
            self.repo.anonimizar(self.relogio() - timedelta(days=self.cfg.retencao_dias))
        achados = auditar(self.cfg, self.repo, self.crm, self.relogio())
        if achados:
            self._enviar(
                f"auditoria:{job['chave']}",
                mensagens.montar(
                    self.cfg.gestor_email, f"Auditoria diária: {len(achados)} pontos para revisar",
                    [("Data", self.relogio().astimezone(self.fuso).strftime("%d/%m/%Y"))],
                    ["\n".join(f"- {a}" for a in achados[:200])],
                ),
            )


__all__ = ["Servico", "TokenInvalido"]
