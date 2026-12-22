# Decisões

Cada linha traz o que foi decidido, o motivo e como mudar. Os valores são um ponto de partida: valide com o seu time comercial.

| # | Decisão | Motivo | Como mudar |
|---|---|---|---|
| 1 | O dono fica na empresa, não no contato | Colegas da mesma empresa vão para a mesma pessoa. O dono do contato só vale quando não há empresa | `leitura.empresa.dono_id` em `crm.json` |
| 2 | O CRM é a fonte da carteira e o serviço só lê | Duas carteiras acabam divergindo | – |
| 3 | O lead de rodízio não coloca a empresa na carteira | Entrar na carteira é uma decisão comercial. A posse provisória evita que a mesma empresa caia com duas pessoas nesse intervalo | `posse_provisoria_dias` |
| 4 | Rodízio por fila simples | É fácil de explicar e conferir | `rodizio.modo: "volume"` |
| 5 | Seis critérios para a pesquisa da empresa | Cobrem o básico de um primeiro contato | `pesquisa.criterios` |
| 6 | Aviso por e-mail, mais a tarefa no CRM | Não tem custo por mensagem e registra o aceite | `avisos.canais` |
| 7 | Índice próprio de domínios | Muitas APIs de CRM não buscam por domínio | – |
| 8 | Espera de 30 min pela oportunidade | Dá tempo à integração sem atrasar demais o contato | `oportunidade.espera_min` |
| 9 | Todas as origens entram pelo mesmo serviço | Um lead que entra por fora escapa da carteira e do rodízio | `entradas.json` |
| 10 | O status da carteira vem do CRM | Mantém uma fonte só | `carteira.status_livres` |
| 11 | Só este serviço escolhe o executivo; as outras ferramentas são informadas | Dois rodízios dariam dois donos | `EVENTO_SAIDA_URL` |
| 12 | O CRM é um adaptador | Trocar de CRM não muda as regras | `crm.json` ou classe própria |
| 13 | O serviço nunca cria oportunidade | A integração do formulário pode criar depois, e ficariam duas | – |
| 14 | A IA não escolhe o executivo | A escolha precisa ser previsível e explicável | – |
| 15 | Só o nome da empresa não identifica ninguém | Nomes se repetem e são digitados de várias formas | `identificacao.nome_exato` |
| 16 | A auditoria usa regras fixas, sem IA | O mesmo dado precisa dar o mesmo resultado | – |
| 17 | Python sem dependências, com SQLite | Instala em qualquer lugar e tem pouco a manter | `repositorio.py` |

## Próximos passos possíveis

- Gestão da carteira: entrada, prazo de posse, transferência com histórico e limite por executivo.
- Fonte de busca na web para o agente de pesquisa.
- Tela de acompanhamento para o gestor.
