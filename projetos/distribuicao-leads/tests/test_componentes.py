"""Normalização, prazos, agente de pesquisa, segurança, servidor e adaptadores HTTP."""

import json
import os
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from distribuicao_leads import mensagens
from distribuicao_leads.adaptadores.crm import CRMHttp
from distribuicao_leads.adaptadores.http import ErroExterno
from distribuicao_leads.adaptadores.llm import LLMHttp
from distribuicao_leads.agentes import navegador
from distribuicao_leads.agentes.pesquisa_empresa import FonteSite, pesquisar
from distribuicao_leads.assinatura import Assinador, TokenInvalido
from distribuicao_leads.auditoria import _celula, relatorio_csv
from distribuicao_leads.config import Config, ConfigErro
from distribuicao_leads.demo import Ambiente
from distribuicao_leads.entrada import Mapeamento
from distribuicao_leads.modelos import Documento
from distribuicao_leads.normalizacao import dominio_de, normalizar_empresa, normalizar_telefone
from distribuicao_leads.servidor import criar_servidor
from distribuicao_leads.tempo import Expediente

RAIZ = Path(__file__).parent.parent
CONFIG = RAIZ / "config"


def ler(nome):
    return json.loads((CONFIG / nome).read_text(encoding="utf-8"))


class Normalizacao(unittest.TestCase):
    def test_telefone(self):
        for bruto in ("(11) 90000-0001", "011 90000-0001", "+55 11 90000-0001", "5511900000001"):
            self.assertEqual(normalizar_telefone(bruto), "+5511900000001")
        self.assertEqual(normalizar_telefone("+1 202 555 0100"), "+12025550100")
        self.assertIsNone(normalizar_telefone("123"))

    def test_empresa(self):
        self.assertEqual(normalizar_empresa("Alfa Serviços S.A."), "alfa servicos")
        self.assertEqual(normalizar_empresa("ALFA SERVICOS LTDA."), "alfa servicos")
        self.assertIsNone(normalizar_empresa("  "))

    def test_dominio(self):
        self.assertEqual(dominio_de("https://www.Alfa.com.br/sobre"), "alfa.com.br")
        self.assertEqual(dominio_de("a@alfa.com.br"), "alfa.com.br")
        for ruim in ("localhost", "", None, "http://[::1"):
            self.assertIsNone(dominio_de(ruim))


class Prazos(unittest.TestCase):
    def setUp(self):
        self.exp = Expediente([0, 1, 2, 3, 4], "09:00", "18:00", ["2030-01-14"], "America/Sao_Paulo")

    def test_atravessa_fim_de_semana_e_feriado(self):
        sexta_17h30 = datetime(2030, 1, 11, 20, 30, tzinfo=timezone.utc)
        self.assertEqual(self.exp.somar(sexta_17h30, 120), datetime(2030, 1, 15, 13, 30, tzinfo=timezone.utc))

    def test_fora_do_expediente_conta_da_abertura(self):
        domingo = datetime(2030, 1, 6, 15, 0, tzinfo=timezone.utc)
        self.assertEqual(self.exp.somar(domingo, 90), datetime(2030, 1, 7, 13, 30, tzinfo=timezone.utc))


class Configuracao(unittest.TestCase):
    def test_erros_sao_apontados_juntos(self):
        regras = ler("regras.json")
        regras["filas"]["geral"].append("fantasma")
        regras["gestor"]["email"] = "invalido"
        with self.assertRaises(ConfigErro) as contexto:
            Config(regras, CONFIG)
        self.assertIn("fantasma", str(contexto.exception))
        self.assertIn("Gestor", str(contexto.exception))


class Pesquisa(unittest.TestCase):
    CRITERIOS = [
        {"id": "ramo", "nome": "Ramo", "pergunta": "?"}, {"id": "porte", "nome": "Porte", "pergunta": "?"},
    ]

    def rodar(self, resposta, documentos=None):
        class Modelo:
            def completar(self, *args):
                return resposta

        class Fonte:
            def coletar(self, lead, empresa):
                return documentos if documentos is not None else [
                    Documento("site", "https://alfa.com.br", "A Alfa vende seguros para frotas.")
                ]

        return pesquisar({"empresa": "Alfa"}, None, Modelo(), [Fonte()], self.CRITERIOS, "", 1)

    def test_achado_com_evidencia_entra_e_inventado_sai(self):
        resultado = self.rodar(json.dumps({
            "achados": [
                {"criterio": "ramo", "valor": "Seguros", "documento": 0, "trecho": "vende seguros para frotas"},
                {"criterio": "porte", "valor": "5 mil pessoas", "documento": 0, "trecho": "tem 5 mil colaboradores"},
            ],
            "sugestao_abordagem": "Fale de frotas.",
        }))
        self.assertEqual([a["criterio"] for a in resultado["achados"]], ["Ramo"])
        self.assertEqual(resultado["nao_encontrado"], ["Porte"])

    def test_formatos_errados_nao_quebram(self):
        for achados in (None, "x", [1], [{"criterio": ["ramo"]}], [{"criterio": "ramo", "valor": "v", "documento": 9, "trecho": "vende seguros"}]):
            with self.subTest(achados):
                resultado = self.rodar(json.dumps({"achados": achados, "sugestao_abordagem": "x"}))
                self.assertEqual((resultado["achados"], resultado["sugestao_abordagem"]), ([], ""))

    def test_sem_fontes_nao_chama_a_ia(self):
        self.assertEqual(self.rodar("", documentos=[])["situacao"], "sem_fontes")


class Navegador(unittest.TestCase):
    def test_recusa_rede_interna(self):
        for ip in ("127.0.0.1", "10.0.0.5", "169.254.169.254", "192.168.0.1", "::1", "::ffff:127.0.0.1"):
            with self.subTest(ip), mock.patch.object(
                navegador.socket, "getaddrinfo", return_value=[(0, 0, 0, "", (ip, 443))]
            ), self.assertRaises(navegador.PaginaRecusada):
                navegador.ip_publico("alfa.com.br")

    def test_redirecionamento_e_conferido(self):
        nav = navegador.NavegadorSeguro()
        for destino in ("http://alfa.com.br/", "https://alfa.com.br:8443/"):
            with mock.patch.object(nav, "_pedir", return_value=(302, {"location": destino}, b"")):
                with self.assertRaises(navegador.PaginaRecusada):
                    nav._baixar("https://alfa.com.br/")

    def test_le_paginas_e_respeita_robots(self):
        nav = navegador.NavegadorSeguro()
        paginas = {
            "/robots.txt": (200, {}, b"User-agent: *\nDisallow: /sobre"),
            "/": (200, {"content-type": "text/html"}, "<style>x</style><p>Olá</p><script>y</script>".encode()),
            "/sobre": (200, {"content-type": "text/html"}, b"<p>secreto</p>"),
        }
        with mock.patch.object(nav, "_pedir", side_effect=lambda u: paginas[urllib.parse.urlsplit(u).path]):
            documentos = FonteSite(["/", "/sobre"], nav).coletar({"dominio": "alfa.com.br"}, None)
        self.assertEqual([d.texto for d in documentos], ["Olá"])


class Seguranca(unittest.TestCase):
    AGORA = datetime(2030, 1, 7, tzinfo=timezone.utc)

    def test_token(self):
        assinador = Assinador("x" * 32)
        token = assinador.assinar("aceite", 1, 0, self.AGORA, "exec-a")
        self.assertEqual(assinador.abrir(token, "aceite", self.AGORA)["c"], 1)
        with self.assertRaises(TokenInvalido):
            assinador.abrir(token, "redistribuir", self.AGORA)
        with self.assertRaises(TokenInvalido):
            assinador.abrir(token[:-1] + ("0" if token[-1] != "0" else "1"), "aceite", self.AGORA)
        with self.assertRaises(TokenInvalido):
            assinador.abrir(token, "aceite", self.AGORA.replace(month=2))
        with self.assertRaises(ValueError):
            Assinador("curto")

    def test_html_do_aviso_e_escapado(self):
        mensagem = mensagens.montar("a@b.co", "<b>", [("Pedido", "<script>alert(1)</script>")], ["<i>"])
        self.assertNotIn("<script>", mensagem.html)
        self.assertNotIn("<i>", mensagem.html)

    def test_csv_sem_formula(self):
        self.assertEqual(_celula("=1+1"), "'=1+1")


class Servidor(unittest.TestCase):
    def setUp(self):
        self.amb = Ambiente(CONFIG)
        self.addCleanup(self.amb.repo.fechar)
        ambiente = mock.patch.dict(os.environ, {"WEBHOOK_TOKEN": "token-de-teste"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.srv = criar_servidor(self.amb.servico, ler("entradas.json"), ("127.0.0.1", 0))
        thread = threading.Thread(target=self.srv.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def pedir(self, caminho, dados=None, token="token-de-teste"):
        pedido = urllib.request.Request(
            f"http://127.0.0.1:{self.srv.server_port}{caminho}", data=dados, headers={"X-Webhook-Token": token}
        )
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                return resposta.status, resposta.read().decode()
        except urllib.error.HTTPError as erro:
            with erro:
                return erro.code, erro.read().decode()

    def test_webhook(self):
        corpo = json.dumps(self.amb.corpo()).encode()
        self.assertEqual(self.pedir("/webhook/generico", corpo, "errado")[0], 401)
        self.assertEqual(self.pedir("/webhook/outro", corpo)[0], 404)
        self.assertEqual(self.pedir("/webhook/generico", b"{")[0], 422)
        self.assertEqual(self.pedir("/webhook/generico", b'{"lead":{}}')[0], 422)
        self.assertIn("recebido", self.pedir("/webhook/generico", corpo)[1])
        self.assertIn("reenvio", self.pedir("/webhook/generico", corpo)[1])
        with mock.patch.dict(os.environ, {"WEBHOOK_TOKEN": ""}):
            self.assertEqual(self.pedir("/webhook/generico", corpo, "")[0], 401)

    def test_exemplo_de_automacao_de_marketing(self):
        corpo = (RAIZ / "exemplos/webhook-automacao-marketing.json").read_bytes()
        self.assertIn("recebido", self.pedir("/webhook/automacao-marketing", corpo)[1])
        self.assertEqual(self.amb.ultima()["lead"]["porte"], "Acima de 500")
        outro = {**json.loads(corpo), "tipo_evento": "outro"}
        self.assertIn("ignorado", self.pedir("/webhook/automacao-marketing", json.dumps(outro).encode())[1])

    def test_abrir_o_link_nao_aceita_e_o_botao_aceita(self):
        self.amb.oportunidade("op", "pessoa@empresa-nova.com.br")
        self.amb.enviar()
        token = self.amb.canal.mensagens[0].texto.rsplit("token=", 1)[1]
        self.assertEqual(self.pedir(f"/aceite?token={token}")[0], 200)
        self.assertIsNone(self.amb.ultima()["aceito_em"])
        self.assertIn("Lead aceito", self.pedir("/aceite", f"token={token}&escolha=sim".encode())[1])
        self.assertIsNotNone(self.amb.ultima()["aceito_em"])
        self.assertEqual(self.pedir("/aceite?token=falso")[0], 403)
        self.assertEqual(self.pedir("/empresa?token=" + token)[0], 403)

        evento = json.dumps({"tarefa": {"id": "T1", "situacao": "concluida"}}).encode()
        self.assertIn("registrado", self.pedir("/webhook/crm", evento)[1])
        self.assertIsNotNone(self.amb.ultima()["primeiro_contato_em"])

    def test_paginas_do_gestor(self):
        amb = self.amb
        amb.empresa("20", "Vita <Norte>", "102")
        amb.empresa("21", "Vita Sul", "103")
        amb.contato("c2", "fabi@vita.com.br", empresa="20")
        amb.contato("c3", telefone="+5531900000002", empresa="21")
        amb.oportunidade("op", "fabi@vita.com.br")
        amb.enviar(email="fabi@vita.com.br", telefone="31900000002")
        token = amb.canal.mensagens[0].texto.rsplit("token=", 1)[1]
        pagina = self.pedir(f"/empresa?token={token}")[1]
        self.assertIn("Vita &lt;Norte&gt;", pagina)
        self.assertEqual(self.pedir("/empresa", f"token={token}&escolha=20".encode())[0], 200)
        self.assertEqual(self.pedir("/empresa", f"token={token}&escolha=21".encode())[0], 409)
        amb.servico.rodar_pendentes()
        amb.passar(120)
        token = amb.canal.mensagens[-1].texto.rsplit("token=", 1)[1]
        self.assertNotIn("Executivo B", self.pedir(f"/redistribuir?token={token}")[1])
        self.assertEqual(self.pedir("/redistribuir", f"token={token}&escolha=exec-c".encode())[0], 200)
        amb.servico.rodar_pendentes()
        self.assertEqual(amb.ultima()["executivo_id"], "exec-c")


class AdaptadoresHttp(unittest.TestCase):
    """Usa um CRM falso de verdade, em HTTP, com a configuração entregue em config/."""

    def setUp(self):
        self.pedidos = pedidos = []

        class Falso(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _tratar(self):
                tamanho = int(self.headers.get("Content-Length") or 0)
                corpo = json.loads(self.rfile.read(tamanho)) if tamanho else None
                pedidos.append((self.command, self.path, corpo, self.headers.get("Authorization")))
                partes = urllib.parse.urlsplit(self.path)
                consulta = urllib.parse.parse_qs(partes.query)
                codigo, dados = 200, {}
                if partes.path == "/contatos":
                    dados = {"itens": [{"id": 7, "empresa": {"id": 10}, "responsavel": {"id": 101}}]}
                elif partes.path == "/empresas":
                    pagina = int(consulta["pagina"][0])
                    dados = {"itens": [{"id": pagina, "nome": f"E{pagina}", "dominios": "a.com, b.com"}] if pagina < 3 else []}
                elif partes.path == "/empresas/10":
                    dados = {"id": 10, "nome": "Alfa", "responsavel": {"id": 101}, "porte": 800}
                elif partes.path == "/usuarios/101":
                    dados = {"ativo": True}
                elif partes.path == "/oportunidades":
                    dados = {"itens": [{"id": 5, "criada_em": "2030-01-07T09:00:00"}]}
                elif partes.path == "/tarefas":
                    dados = {"id": 88}
                elif partes.path == "/llm":
                    dados = {"choices": [{"message": {"content": corpo["messages"][1]["content"]}}]}
                elif partes.path == "/quebrado":
                    codigo = 500
                elif not partes.path.startswith("/oportunidades/"):
                    codigo = 404
                resposta = json.dumps(dados).encode()
                self.send_response(codigo)
                self.send_header("Content-Length", str(len(resposta)))
                self.end_headers()
                self.wfile.write(resposta)

            do_GET = do_POST = do_PATCH = _tratar

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Falso)
        thread = threading.Thread(target=self.srv.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_port}"
        ambiente = mock.patch.dict(os.environ, {
            "CRM_URL": self.base, "CRM_TOKEN": "t", "LLM_URL": self.base + "/llm", "LLM_CHAVE": "k", "LLM_MODELO": "m",
        })
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def test_crm(self):
        crm = CRMHttp(ler("crm.json"), "America/Sao_Paulo")
        self.assertEqual(crm.buscar_contatos(email="a+b@x.com")[0].empresa_id, "10")
        self.assertIn("email=a%2Bb%40x.com", self.pedidos[-1][1])
        self.assertEqual(self.pedidos[-1][3], "Bearer t")
        self.assertEqual(crm.obter_empresa("10").dono_id, "101")
        self.assertIsNone(crm.obter_empresa("404"))
        self.assertEqual([e.dominios for e in crm.listar_empresas()], [["a.com", "b.com"]] * 2)
        self.assertTrue(crm.usuario_ativo("101"))
        self.assertFalse(crm.usuario_ativo("999"))
        self.assertEqual(crm.buscar_oportunidades("a@x.com", None)[0].criada_em.utcoffset().total_seconds(), -10800)
        crm.atualizar_oportunidade("5", None, {"resumo_pesquisa": "texto {titulo}"})
        self.assertEqual(self.pedidos[-1][2], {"campos": {"pesquisa_empresa": "texto {titulo}"}})
        id_ = crm.criar_tarefa("T", "D", datetime(2030, 1, 7, tzinfo=timezone.utc), "101", "7", None)
        self.assertEqual(id_, "88")
        self.assertEqual(self.pedidos[-1][2]["responsavel"], {"id": 101})
        self.assertNotIn("oportunidade", self.pedidos[-1][2])

    def test_erro_nao_expoe_dados_do_lead(self):
        dados = ler("crm.json")
        dados["operacoes"]["contatos_por_email"]["caminho"] = "/quebrado?email={email}"
        with self.assertRaises(ErroExterno) as contexto:
            CRMHttp(dados, "UTC").buscar_contatos(email="segredo@x.com")
        self.assertNotIn("segredo", str(contexto.exception))

    def test_llm(self):
        self.assertEqual(LLMHttp(ler("llm.json")).completar("s", 'texto "com" {modelo}', 5), 'texto "com" {modelo}')

    def test_fluxo_completo_pelo_crm_http(self):
        amb = Ambiente(CONFIG)
        self.addCleanup(amb.repo.fechar)
        amb.servico.crm = CRMHttp(ler("crm.json"), "America/Sao_Paulo")
        conv = amb.enviar()
        self.assertEqual((conv["decisao"], conv["executivo_id"]), ("carteira", "exec-a"))
        self.assertEqual((conv["oportunidade_id"], conv["tarefa_id"], conv["estado"]), ("5", "88", "aguardando_aceite"))


class Relatorio(unittest.TestCase):
    def test_csv(self):
        amb = Ambiente(CONFIG)
        self.addCleanup(amb.repo.fechar)
        amb.enviar(empresa="=cmd()")
        texto = relatorio_csv(amb.cfg, amb.repo, amb.relogio().replace(year=2029))
        self.assertIn("'=cmd()", texto)
        self.assertNotIn("pessoa@", texto)


class Entrada(unittest.TestCase):
    def test_sem_identificador_o_conteudo_vira_chave(self):
        mapa = Mapeamento("generico", ler("entradas.json")["formularios"]["generico"])
        chave = [mapa.converter({"lead": {"email": "a@b.co", "nome": n}})[0] for n in ("x", "x", "y")]
        self.assertEqual(chave[0], chave[1])
        self.assertNotEqual(chave[0], chave[2])


if __name__ == "__main__":
    unittest.main()
