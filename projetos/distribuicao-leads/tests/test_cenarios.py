"""Os 8 cenários do fluxo, de ponta a ponta, e os casos de borda da decisão."""

import json
import unittest
from datetime import timedelta
from pathlib import Path

from distribuicao_leads.demo import Ambiente

CONFIG = Path(__file__).parent.parent / "config"


class Base(unittest.TestCase):
    def amb(self, **opcoes) -> Ambiente:
        ambiente = Ambiente(CONFIG, **opcoes)
        self.addCleanup(ambiente.repo.fechar)
        return ambiente

    def assuntos(self, amb, para):
        return [m.assunto for m in amb.canal.mensagens if m.para == para]


class Cenarios(Base):
    def test_1_cliente_da_carteira_vai_para_o_dono(self):
        amb = self.amb()
        amb.empresa("10", "Alfa", "101", porte=900)
        amb.contato("c1", "ana@alfa.com.br", empresa="10")
        amb.oportunidade("op1", "ana@alfa.com.br")
        conv = amb.enviar(email="ANA@alfa.com.br", porte="Acima de 500")
        self.assertEqual((conv["decisao"], conv["executivo_id"], conv["caminho"]), ("carteira", "exec-a", "A"))
        self.assertEqual(conv["estado"], "aguardando_aceite")
        self.assertEqual(amb.crm.listar_oportunidades()[0].dono_id, "101")
        self.assertEqual(amb.crm.tarefas[0]["oportunidade_id"], "op1")
        self.assertEqual(amb.crm.empresas["10"].dono_id, "101")

    def test_2_acima_do_limite_nunca_vai_para_quem_esta_fora_da_fila(self):
        amb = self.amb()
        recebidos = []
        for n in range(6):
            amb.oportunidade(f"op{n}", f"x@grande{n}.com.br")
            recebidos.append(
                amb.enviar(email=f"x@grande{n}.com.br", telefone=f"119000001{n:02}",
                           empresa=f"Grande {n}", porte="Acima de 500")["executivo_id"]
            )
        self.assertEqual(recebidos, ["exec-b", "exec-c", "exec-d"] * 2)

    def test_3_agencia_vazio_e_desconhecido_vao_para_a_fila_geral(self):
        amb = self.amb()
        recebidos = []
        for n, porte in enumerate(["Sou agência", "", None, "faixa nova", "Até 500"]):
            conv = amb.enviar(email=f"x@emp{n}.com.br", telefone=f"119000002{n:02}",
                              empresa=f"Emp {n}", porte=porte)
            self.assertEqual(conv["fila"], "geral")
            recebidos.append(conv["executivo_id"])
        self.assertEqual(recebidos, ["exec-a", "exec-b", "exec-c", "exec-d", "exec-a"])

    def test_4_sem_oportunidade_em_30_minutos_usa_o_caminho_b(self):
        amb = self.amb()
        amb.contato("c9", "davi@delta.com.br")
        conv = amb.enviar(email="davi@delta.com.br", empresa="Delta")
        for _ in range(5):
            conv = amb.passar(5)
            self.assertEqual(conv["estado"], "aguardando_oportunidade")
        conv = amb.passar(5)
        self.assertEqual((conv["caminho"], conv["estado"]), ("B", "aguardando_aceite"))
        self.assertEqual(amb.crm.tarefas[0]["contato_id"], "c9")
        self.assertIsNone(amb.crm.tarefas[0]["oportunidade_id"])
        self.assertEqual(len(self.assuntos(amb, "gestor@exemplo.com")), 1)

    def test_4b_sem_contato_nao_cria_tarefa_mas_avisa(self):
        amb = self.amb()
        amb.enviar(email="davi@delta.com.br")
        conv = amb.passar(30)
        self.assertEqual(conv["estado"], "aguardando_aceite")
        self.assertEqual(amb.crm.tarefas, [])
        self.assertIn("não há tarefa", amb.canal.mensagens[0].texto)

    def test_5_reenvio_nao_duplica_nada(self):
        amb = self.amb()
        amb.oportunidade("op", "eva@e.com.br")
        corpo = amb.corpo(email="eva@e.com.br")
        amb.enviar(corpo)
        conv = amb.enviar(corpo)
        self.assertEqual(conv["reenvios"], 1)
        self.assertEqual(len(amb.repo.conversoes()), 1)
        self.assertEqual(len(amb.canal.mensagens), 1)
        self.assertEqual(len(amb.crm.tarefas), 1)

    def test_6_conflito_espera_o_gestor(self):
        amb = self.amb()
        amb.empresa("20", "Vita Norte", "102")
        amb.empresa("21", "Vita Sul", "103")
        amb.contato("c2", "fabi@vita.com.br", empresa="20")
        amb.contato("c3", telefone="+5531900000002", empresa="21")
        amb.oportunidade("op", "fabi@vita.com.br")
        conv = amb.enviar(email="fabi@vita.com.br", telefone="(31) 90000-0002", empresa="Vita")
        self.assertEqual(conv["estado"], "aguardando_gestor")
        self.assertIsNone(conv["executivo_id"])
        amb.passar(120)
        self.assertEqual(len(self.assuntos(amb, "gestor@exemplo.com")), 2)
        self.assertFalse(amb.servico.confirmar_empresa(conv["id"], "999"))
        self.assertTrue(amb.servico.confirmar_empresa(conv["id"], "21"))
        self.assertFalse(amb.servico.confirmar_empresa(conv["id"], "20"))
        amb.servico.rodar_pendentes()
        # A oportunidade foi criada junto com a conversão, então ainda é reconhecida.
        self.assertEqual((amb.ultima()["executivo_id"], amb.ultima()["caminho"]), ("exec-c", "A"))

    def test_7_atendimento_fica_fora_do_rodizio(self):
        amb = self.amb()
        conv = amb.enviar(email="gil@gmail.com", empresa=None, motivo="Meu código deu erro")
        self.assertEqual((conv["estado"], conv["executivo_id"]), ("atendimento", None))
        self.assertEqual(len(self.assuntos(amb, "gestor@exemplo.com")), 1)
        proximo = amb.enviar(email="x@nova.com.br", telefone="11900000009")
        self.assertEqual(proximo["executivo_id"], "exec-a")

    def test_7b_atendimento_de_cliente_vai_para_o_dono(self):
        amb = self.amb()
        amb.empresa("10", "Alfa", "103")
        amb.contato("c1", "ana@alfa.com.br", empresa="10")
        amb.enviar(email="ana@alfa.com.br", motivo="Não consegui usar")
        self.assertEqual(len(self.assuntos(amb, "exec-c@exemplo.com")), 1)

    def test_8_prazo_vencido_lembra_alerta_e_permite_redistribuir(self):
        amb = self.amb()
        amb.oportunidade("op", "hugo@zeta.com.br")
        conv = amb.enviar(email="hugo@zeta.com.br", empresa="Zeta")
        token_antigo = amb.canal.mensagens[0].texto.rsplit("token=", 1)[1]
        amb.passar(90)
        self.assertIn("Lembrete", self.assuntos(amb, "exec-a@exemplo.com")[1])
        conv = amb.passar(30)
        self.assertEqual(conv["sla_estourado"], 1)
        self.assertIn("Prazo vencido", self.assuntos(amb, "gestor@exemplo.com")[0])
        self.assertTrue(amb.servico.redistribuir(conv["id"], 0, "exec-d"))
        self.assertFalse(amb.servico.redistribuir(conv["id"], 0, "exec-c"))
        amb.servico.rodar_pendentes()
        self.assertEqual(amb.ultima()["executivo_id"], "exec-d")
        self.assertEqual(len(amb.crm.tarefas), 2)
        self.assertEqual(amb.servico.aceitar(token_antigo), "indisponivel")
        novo = self._token(amb, "exec-d@exemplo.com")
        self.assertEqual(amb.servico.aceitar(novo), "aceito")
        self.assertEqual(amb.servico.aceitar(novo), "ja_aceito")

    def _token(self, amb, para):
        mensagem = [m for m in amb.canal.mensagens if m.para == para][-1]
        return mensagem.texto.rsplit("token=", 1)[1]

    def test_aceite_cancela_lembrete_e_alerta(self):
        amb = self.amb()
        amb.oportunidade("op", "pessoa@empresa-nova.com.br")
        amb.enviar()
        self.assertEqual(amb.servico.aceitar(self._token(amb, "exec-a@exemplo.com")), "aceito")
        amb.passar(500)
        self.assertEqual(len(amb.canal.mensagens), 1)
        self.assertEqual(amb.ultima()["estado"], "aceito")


class Decisao(Base):
    def test_dono_inativo_vai_ao_rodizio_e_aparece_na_auditoria(self):
        amb = self.amb()
        amb.crm.inativos.add("104")
        amb.empresa("10", "Alfa", "104")
        amb.contato("c1", "ana@alfa.com.br", empresa="10")
        conv = amb.enviar(email="ana@alfa.com.br")
        self.assertEqual((conv["decisao"], conv["executivo_id"]), ("rodizio", "exec-a"))
        amb.servico.agendar_rotinas()
        amb.servico.rodar_pendentes()
        auditoria = [m for m in amb.canal.mensagens if "Auditoria" in m.assunto]
        self.assertIn("Alfa: dono inativo", auditoria[0].texto)

    def test_dono_fora_do_cadastro_avisa_o_gestor(self):
        amb = self.amb()
        amb.empresa("10", "Alfa", "999")
        amb.contato("c1", "ana@alfa.com.br", empresa="10")
        self.assertEqual(amb.enviar(email="ana@alfa.com.br")["decisao"], "rodizio")
        self.assertIn("Dono fora do cadastro", self.assuntos(amb, "gestor@exemplo.com")[0])

    def test_porte_do_cadastro_prevalece(self):
        amb = self.amb()
        amb.empresa("10", "Alfa", None, porte="Acima de 500")
        amb.contato("c1", "ana@alfa.com.br", empresa="10")
        self.assertEqual(amb.enviar(email="ana@alfa.com.br", porte="Até 149")["fila"], "grandes_contas")

    def test_empresa_livre_ignora_o_dono(self):
        amb = self.amb()
        amb.empresa("10", "Alfa", "104", status="Livre")
        amb.contato("c1", "ana@alfa.com.br", empresa="10")
        self.assertEqual(amb.enviar(email="ana@alfa.com.br")["decisao"], "rodizio")

    def test_colega_da_mesma_empresa_e_reconhecido_pelo_dominio(self):
        amb = self.amb()
        amb.empresa("10", "Alfa", "103", dominios=["www.alfa.com.br"])
        conv = amb.enviar(email="outra.pessoa@alfa.com.br")
        self.assertEqual((conv["decisao"], conv["executivo_id"]), ("carteira", "exec-c"))

    def test_dominio_generico_nao_identifica_empresa(self):
        amb = self.amb()
        amb.empresa("10", "Alfa", "103", dominios=["gmail.com"])
        self.assertEqual(amb.enviar(email="alguem@gmail.com")["decisao"], "rodizio")

    def test_nome_igual_pede_confirmacao(self):
        amb = self.amb()
        amb.empresa("10", "Alfa Seguros S.A.", "103")
        self.assertEqual(amb.enviar(empresa="ALFA SEGUROS LTDA")["estado"], "aguardando_gestor")

    def test_email_desempata_dominio_de_grupo(self):
        amb = self.amb()
        amb.empresa("10", "Grupo Norte", "102", dominios=["grupo.com.br"])
        amb.empresa("11", "Grupo Sul", "103", dominios=["grupo.com.br"])
        amb.contato("c1", "ana@grupo.com.br", empresa="11")
        self.assertEqual(amb.enviar(email="ana@grupo.com.br")["executivo_id"], "exec-c")
        self.assertEqual(amb.enviar(email="beto@grupo.com.br", telefone="11900000077")["estado"],
                         "aguardando_gestor")

    def test_posse_provisoria_mantem_o_mesmo_executivo_e_vence(self):
        amb = self.amb()
        self.assertEqual(amb.enviar(email="a@nova.com.br", telefone="11900000011")["executivo_id"], "exec-a")
        segundo = amb.enviar(email="b@nova.com.br", telefone="11900000012")
        self.assertEqual((segundo["decisao"], segundo["executivo_id"]), ("posse_provisoria", "exec-a"))
        amb.relogio.momento += timedelta(days=91)
        self.assertEqual(amb.enviar(email="c@nova.com.br", telefone="11900000013")["decisao"], "rodizio")

    def test_oportunidade_antiga_nao_e_usada(self):
        amb = self.amb()
        amb.oportunidade("velha", "pessoa@empresa-nova.com.br", minutos_atras=60 * 24 * 30, dono="102")
        amb.enviar()
        conv = amb.passar(30)
        self.assertEqual(conv["caminho"], "B")
        self.assertEqual(amb.crm.listar_oportunidades()[0].dono_id, "102")

    def test_modo_volume_equilibra(self):
        def volume(regras):
            regras["rodizio"]["modo"] = "volume"

        amb = self.amb(ajustar=volume)
        for n in range(3):
            amb.enviar(email=f"x@g{n}.com.br", telefone=f"119000003{n:02}", empresa=f"G {n}", porte="Acima de 500")
        conv = amb.enviar(email="x@p.com.br", telefone="11900000399", empresa="P")
        self.assertEqual(conv["executivo_id"], "exec-a")


class Falhas(Base):
    def test_crm_fora_do_ar_tenta_de_novo_sem_avancar_o_rodizio(self):
        amb = self.amb()
        original, falhas = amb.crm.criar_tarefa, [1, 1]

        def instavel(*args, **kwargs):
            if falhas:
                falhas.pop()
                raise ConnectionError("fora do ar")
            return original(*args, **kwargs)

        amb.crm.criar_tarefa = instavel
        amb.oportunidade("op", "pessoa@empresa-nova.com.br")
        with self.assertLogs(level="ERROR"):
            amb.enviar()
            amb.passar(1)
            conv = amb.passar(2)
        self.assertEqual(conv["estado"], "aguardando_aceite")
        self.assertEqual(len(amb.crm.tarefas), 1)
        self.assertEqual(amb.enviar(email="x@outra.com.br", telefone="11900000055")["executivo_id"], "exec-b")

    def test_falha_definitiva_avisa_o_gestor_e_pode_ser_reaberta(self):
        amb = self.amb()
        original = amb.crm.buscar_contatos

        def fora(*args, **kwargs):
            raise ConnectionError("fora do ar")

        amb.crm.buscar_contatos = fora
        with self.assertLogs(level="ERROR"):
            amb.enviar()
            for _ in range(6):
                amb.passar(40)
        self.assertEqual(self.assuntos(amb, "gestor@exemplo.com"),
                         ["Falha na distribuição: trate este item à mão"])
        amb.crm.buscar_contatos = original
        amb.repo.reabrir_falhas(amb.relogio())
        amb.servico.rodar_pendentes()
        self.assertEqual(amb.ultima()["estado"], "aguardando_aceite")

    def test_ia_com_erro_ou_resposta_ruim_nao_para_a_entrega(self):
        class Ruim:
            def __init__(self, resposta):
                self.resposta = resposta

            def completar(self, *args):
                if self.resposta is None:
                    raise TimeoutError
                return self.resposta

        for resposta in (None, "não sei", '{"tipo_pedido":"apagar"}',
                         '{"tipo_pedido":"atendimento","confianca":5}', '{"tipo_pedido":"novo","confianca":true}'):
            with self.subTest(resposta), self.assertLogs(level="WARNING"):
                amb = self.amb(llm=Ruim(resposta))
                amb.oportunidade("op", "pessoa@empresa-nova.com.br")
                conv = amb.enviar()
                self.assertEqual(conv["estado"], "aguardando_aceite")
                self.assertEqual(conv["analise"]["tipo_pedido"], "indefinido")

    def test_pesquisa_que_chega_depois_vai_para_o_crm(self):
        amb = self.amb()
        amb.oportunidade("op", "pessoa@empresa-nova.com.br")
        amb.servico.receber(amb.mapa, amb.corpo())
        amb.servico.rodar_pendentes("entrega")
        self.assertNotIn("Pesquisa da empresa", amb.canal.mensagens[0].texto)
        amb.servico.rodar_pendentes("pesquisa")
        self.assertIn("Ramo de atuação", amb.crm.campos["op"]["resumo_pesquisa"])

    def test_evento_de_saida_leva_o_executivo_escolhido(self):
        class Saida:
            eventos = []

            def publicar(self, nome, dados):
                self.eventos.append((nome, dados))

        amb = self.amb()
        amb.servico.evento_saida = Saida()
        amb.oportunidade("op", "pessoa@empresa-nova.com.br")
        amb.enviar()
        nome, dados = Saida.eventos[0]
        self.assertEqual((nome, dados["executivo"]["email"]), ("lead.distribuido", "exec-a@exemplo.com"))
        json.dumps(dados)

    def test_retencao_remove_dados_pessoais(self):
        amb = self.amb()
        amb.enviar()
        amb.relogio.momento += timedelta(days=181)
        amb.servico.agendar_rotinas()
        amb.servico.rodar_pendentes()
        conv = amb.ultima()
        self.assertEqual((conv["estado"], conv["email"], conv["bruto"]), ("anonimizado", None, None))


if __name__ == "__main__":
    unittest.main()
