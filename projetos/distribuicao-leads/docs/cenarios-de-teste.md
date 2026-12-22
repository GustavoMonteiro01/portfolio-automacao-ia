# Cenários de teste

Use como roteiro de homologação. Todos rodam em `demo` e têm teste automático em `tests/test_cenarios.py`.

| # | Cenário | Resultado esperado | Teste |
|---|---|---|---|
| 1 | Cliente da carteira, porte acima de 500 | Vai para o dono; a regra de porte não vale | `test_1_...` |
| 2 | Empresa nova, porte acima de 500 | Fila `grandes_contas` | `test_2_...` |
| 3 | "Sou agência", porte vazio ou desconhecido | Fila `geral` | `test_3_...` |
| 4 | A oportunidade não aparece em 30 min | Tarefa no contato, entrega e aviso ao gestor | `test_4_...` |
| 5 | O formulário reenvia o webhook | Nenhum aviso ou tarefa em dobro | `test_5_...` |
| 6 | E-mail de uma empresa, telefone de outra | O gestor escolhe e o fluxo segue | `test_6_...` |
| 7 | Cliente pede ajuda com algo que já comprou | Dono ou gestor, sem mover o rodízio | `test_7_...` |
| 8 | Ninguém aceita no prazo | Lembrete em 1h30, alerta em 2h e redistribuição | `test_8_...` |

## Casos de borda

| Caso | Resultado esperado |
|---|---|
| Dono inativo | Rodízio e item na auditoria |
| Dono fora de `regras.json` | Rodízio e aviso imediato ao gestor |
| Colega novo de empresa cliente | Reconhecido pelo domínio |
| Grupo com o mesmo domínio em duas empresas | O e-mail desempata; sem ele, o gestor escolhe |
| Só o nome da empresa coincide | O gestor confirma |
| Segunda pessoa da mesma empresa nova | Mesmo executivo por 90 dias |
| Oportunidade antiga do mesmo contato | Não é alterada |
| CRM fora do ar no meio da gravação | Tenta de novo sem avançar a fila |
| IA fora do ar ou com resposta inválida | Entrega normal, sem análise |
| IA cita um trecho que não existe | O achado é descartado |
| Site do lead aponta para a rede interna | Acesso recusado |
| Link antigo depois da redistribuição | "Este lead não está mais com você" |

## O que os testes não cobrem

Os testes usam um CRM falso em HTTP e respostas de IA simuladas. Ficam para a [implantação](implantacao.md): o seu CRM, o seu formulário, o envio real de e-mail e a qualidade das respostas do modelo escolhido.
