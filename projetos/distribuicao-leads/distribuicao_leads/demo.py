"""Demonstração dos 8 cenários com CRM, IA e relógio simulados. Dados fictícios."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .adaptadores.avisos import CanalMemoria
from .adaptadores.crm import CRMMemoria
from .assinatura import Assinador
from .config import Config, ler_json
from .entrada import Mapeamento
from .modelos import Contato, Documento, Empresa, Oportunidade
from .repositorio import Repositorio
from .servico import Servico

INICIO = datetime(2030, 1, 7, 12, 0, tzinfo=timezone.utc)  # segunda-feira, 9h em São Paulo


class Relogio:
    def __init__(self, momento: datetime = INICIO):
        self.momento = momento

    def __call__(self) -> datetime:
        return self.momento

    def avancar(self, minutos: int) -> None:
        self.momento += timedelta(minutes=minutos)


class LLMSimulado:
    """Imita as respostas dos agentes por palavra-chave. Não é uma IA."""

    def completar(self, sistema: str, usuario: str, limite_s: float) -> str:
        dados = json.loads(usuario)
        if "documentos" in dados:
            achados = []
            for documento in dados["documentos"]:
                for frase in documento["texto"].split(". "):
                    if "atua" in frase:
                        achados.append(
                            {"criterio": "ramo", "valor": frase, "documento": documento["numero"], "trecho": frase}
                        )
                    if "colaboradores" in frase:
                        achados.append(
                            {"criterio": "porte", "valor": frase, "documento": documento["numero"], "trecho": frase}
                        )
            return json.dumps(
                {"achados": achados, "sugestao_abordagem": "Pergunte como a equipe é reconhecida hoje."}
            )
        motivo = (dados.get("motivo") or "").lower()
        atendimento = any(p in motivo for p in ("não consegui", "código", "erro"))
        return json.dumps(
            {
                "tipo_pedido": "atendimento" if atendimento else "novo",
                "resumo": dados.get("motivo") or "", "confianca": 0.9,
            }
        )


class FonteSimulada:
    def coletar(self, lead, empresa):
        if not lead.get("empresa"):
            return []
        texto = f"{lead['empresa']} atua no setor de serviços. Tem 300 colaboradores em duas cidades."
        return [Documento("site da empresa", f"https://{lead.get('dominio') or 'exemplo.com'}/sobre", texto)]


class Ambiente:
    """Serviço completo em memória, usado também pelos testes."""

    def __init__(self, pasta_config: str | Path, llm=None, ajustar=None, banco: str = ":memory:"):
        regras = ler_json(Path(pasta_config), "regras")
        if ajustar:
            ajustar(regras)
        self.cfg = Config(regras, Path(pasta_config))
        self.repo = Repositorio(banco)
        self.crm = CRMMemoria()
        self.canal = CanalMemoria()
        self.relogio = Relogio()
        self.servico = Servico(
            self.cfg, self.repo, self.crm, llm or LLMSimulado(), [FonteSimulada()], [self.canal],
            Assinador("segredo-de-demonstracao-com-32-caracteres"), "https://leads.exemplo.com",
            relogio=self.relogio,
        )
        entradas = json.loads((Path(pasta_config) / "entradas.json").read_text(encoding="utf-8"))
        self.mapa = Mapeamento("generico", entradas["formularios"]["generico"])
        self._numero = 0

    def empresa(self, id_: str, nome: str, dono: str | None = None, **campos) -> None:
        self.crm.empresas[id_] = Empresa(id_, nome, dono, **campos)
        self.servico.atualizar_indice()

    def contato(self, id_: str, email=None, telefone=None, empresa=None, dono=None) -> None:
        self.crm.contatos.append((email, telefone, Contato(id_, empresa_id=empresa, dono_id=dono)))

    def oportunidade(self, id_: str, email: str, minutos_atras: int = 0, dono: str | None = None) -> None:
        criada = self.relogio() - timedelta(minutes=minutos_atras)
        self.crm.oportunidades.append(
            (email, None, Oportunidade(id_, dono, criada, f"https://crm.exemplo.com/oportunidades/{id_}"))
        )

    def corpo(self, **campos) -> dict:
        self._numero += 1
        lead = {
            "nome": "Pessoa Exemplo", "cargo": "Analista de RH", "email": "pessoa@empresa-nova.com.br",
            "telefone": "(11) 90000-0001", "empresa": "Empresa Nova Ltda", "porte": "Até 149",
            "motivo": "Quero uma proposta para a equipe", **campos,
        }
        return {
            "id": f"conv-{self._numero}", "data": self.relogio().isoformat(),
            "formulario": "pagina-principal", "origem": "busca paga", "lead": lead,
        }

    def enviar(self, corpo: dict | None = None, **campos) -> dict:
        """Recebe um lead, roda o que estiver pendente e devolve a última conversão."""
        self.servico.receber(self.mapa, corpo or self.corpo(**campos))
        self.servico.rodar_pendentes()
        return self.ultima()

    def passar(self, minutos: int) -> dict:
        self.relogio.avancar(minutos)
        self.servico.rodar_pendentes()
        return self.ultima()

    def ultima(self) -> dict:
        return self.repo.conversoes()[-1]


def executar(pasta_config: str | Path) -> None:
    def mostrar(titulo: str, amb: Ambiente) -> None:
        conv = amb.ultima()
        executivo = amb.cfg.executivos.get(conv["executivo_id"] or "")
        print(f"\n{titulo}")
        print(f"  decisão: {conv['decisao'] or '-'} ({conv['motivo'] or 'sem decisão ainda'})")
        print(f"  executivo: {executivo.nome if executivo else '-'} | fila: {conv['fila'] or '-'} | "
              f"caminho: {conv['caminho'] or '-'} | estado: {conv['estado']} | reenvios: {conv['reenvios']}")
        for mensagem in amb.canal.mensagens:
            print(f"  aviso para {mensagem.para}: {mensagem.assunto}")

    def novo() -> Ambiente:
        return Ambiente(pasta_config)

    print("Demonstração com dados fictícios. CRM, IA e relógio são simulados.")

    amb = novo()
    amb.empresa("10", "Alfa Seguros", "101", dominios=["alfa.exemplo.com"], porte=900)
    amb.contato("c1", "ana@alfa.exemplo.com", empresa="10")
    amb.oportunidade("op1", "ana@alfa.exemplo.com")
    amb.enviar(email="ana@alfa.exemplo.com", empresa="Alfa Seguros", porte="Acima de 500")
    mostrar("1. Cliente da carteira: vai para o dono, mesmo acima do limite de porte", amb)

    amb = novo()
    amb.oportunidade("op2", "bia@beta.exemplo.com")
    amb.enviar(email="bia@beta.exemplo.com", empresa="Beta Logística", porte="Acima de 500")
    mostrar("2. Empresa nova e grande: fila grandes_contas", amb)

    amb = novo()
    amb.oportunidade("op3", "caio@gama.exemplo.com")
    amb.enviar(email="caio@gama.exemplo.com", empresa="Gama Agência", porte="Sou agência")
    mostrar("3. Agência ou porte vazio: fila geral", amb)

    amb = novo()
    amb.enviar(email="davi@delta.exemplo.com", empresa="Delta Brinquedos")
    for _ in range(6):
        amb.passar(5)
    mostrar("4. Oportunidade não aparece em 30 minutos: entrega pelo caminho B", amb)

    amb = novo()
    amb.oportunidade("op5", "eva@epsilon.exemplo.com")
    corpo = amb.corpo(email="eva@epsilon.exemplo.com", empresa="Épsilon")
    amb.enviar(corpo)
    amb.enviar(corpo)
    mostrar("5. Reenvio do mesmo webhook: ninguém recebe aviso repetido", amb)

    amb = novo()
    amb.empresa("20", "Vita Norte", "102")
    amb.empresa("21", "Vita Sul", "103")
    amb.contato("c2", "fabi@vita.exemplo.com", empresa="20")
    amb.contato("c3", telefone="+5531900000002", empresa="21")
    amb.oportunidade("op6", "fabi@vita.exemplo.com")
    conv = amb.enviar(email="fabi@vita.exemplo.com", telefone="(31) 90000-0002", empresa="Vita")
    mostrar("6. Chaves em conflito: o gestor escolhe a empresa", amb)
    amb.servico.confirmar_empresa(conv["id"], "21")
    amb.servico.rodar_pendentes()
    mostrar("   Depois da escolha do gestor", amb)

    amb = novo()
    amb.enviar(email="gil@webmail.exemplo.com", empresa=None, motivo="Não consegui usar meu código, dá erro")
    mostrar("7. Pedido de atendimento: sai do rodízio", amb)

    amb = novo()
    amb.oportunidade("op8", "hugo@zeta.exemplo.com")
    amb.enviar(email="hugo@zeta.exemplo.com", empresa="Zeta Contábil")
    amb.passar(90)
    amb.passar(30)
    mostrar("8. Prazo vencido: lembrete em 1h30 e alerta ao gestor em 2h", amb)
    print("\nAviso completo enviado ao executivo no cenário 8:\n")
    print("\n".join("  " + linha for linha in amb.canal.mensagens[0].texto.splitlines()))
