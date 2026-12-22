# Regras de entrega

As regras são aplicadas nesta ordem. A primeira que servir encerra a escolha.

| Ordem | Situação | Quem recebe | Decisão registrada |
|---|---|---|---|
| 1 | O mesmo webhook já chegou antes | Ninguém; só conta como reenvio | – |
| 2 | As chaves apontam para empresas diferentes | O gestor escolhe a empresa e o fluxo continua | – |
| 3 | O pedido é de atendimento, não de compra | Dono ativo da empresa ou, sem dono, o gestor | `atendimento` |
| 4 | A empresa tem dono ativo | O dono, seja qual for o porte | `carteira` |
| 5 | Alguém recebeu lead da mesma empresa há menos de 90 dias | O mesmo executivo | `posse_provisoria` |
| 6 | Porte acima de 500 | Próximo da fila `grandes_contas` | `rodizio` |
| 7 | Demais casos: até 500, "Sou agência", porte vazio ou desconhecido | Próximo da fila `geral` | `rodizio` |

O limite de 500, os 90 dias e as filas são configuráveis em `config/regras.json`.

## Como a empresa é identificada

O formulário não pede CNPJ. O serviço cruza quatro informações:

| Chave | Onde procura | Peso |
|---|---|---|
| E-mail | Contatos do CRM | Define a empresa |
| Telefone | Contatos do CRM | Define a empresa |
| Domínio do e-mail ou do site | Índice próprio, atualizado todo dia a partir do CRM | Define a empresa |
| Nome da empresa | O mesmo índice | Não define; só pede confirmação ao gestor |

- Se todas as chaves encontradas têm **uma única empresa em comum**, ela é a empresa do lead.
- Se não há empresa em comum, ou há mais de uma, é **conflito**.
- Domínios como gmail.com são ignorados. A lista fica em `identificacao.dominios_genericos`.
- O índice de domínios existe para reconhecer um colega novo de uma empresa que já é cliente.

## O que é um dono ativo

As três condições precisam ser verdadeiras:

1. O dono está em `executivos` com `"ativo": true`.
2. O CRM também o considera ativo, quando essa consulta está configurada.
3. A empresa não está com status de carteira livre.

Se o dono existe no CRM, mas não está em `regras.json`, o lead segue para o rodízio e o gestor recebe um aviso na hora. Isso evita que um cadastro esquecido passe despercebido.

## Porte

O porte do cadastro no CRM prevalece sobre o do formulário. "Acima de 500" quer dizer mais de 500: uma empresa com exatamente 500 pessoas fica na fila geral.

## Rodízio

- `"modo": "fila"`: segue a ordem da lista. Cada fila lembra quem foi o último.
- `"modo": "volume"`: escolhe quem recebeu menos leads de rodízio nos últimos 30 dias. O empate segue a ordem da lista.

Executivos inativos são pulados. A escolha e o avanço da fila são gravados juntos, então repetir uma etapa não faz ninguém perder a vez.

Leads de carteira, posse provisória, atendimento e redistribuição não movem a fila.

## Oportunidade no CRM

O serviço supõe que outra integração cria a oportunidade. Ele procura a cada 5 minutos, por até 30 minutos.

- **Caminho A, encontrada:** define o responsável, grava a decisão e cria a tarefa de primeiro contato.
- **Caminho B, não encontrada:** cria a tarefa no contato, entrega o lead assim mesmo e avisa o gestor. Sem contato no CRM, não há tarefa.

Só vale oportunidade criada a partir de 10 minutos antes da conversão. Uma negociação antiga do mesmo contato não é alterada.

## Prazos

Contados em horas úteis, a partir do aviso:

| Momento | O que acontece |
|---|---|
| 1h30 sem aceite | Lembrete ao executivo |
| 2h sem aceite | Alerta ao gestor, com botão para redistribuir |

Na redistribuição, o link de aceite anterior deixa de valer e uma nova tarefa é criada. A tarefa antiga continua no CRM e precisa ser encerrada lá.
