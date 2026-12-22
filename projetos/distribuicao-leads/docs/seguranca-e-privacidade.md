# Segurança e privacidade

## Proteções incluídas

| Risco | Proteção |
|---|---|
| Webhook falso | Token no cabeçalho, que pode ser diferente por entrada; sem token configurado, tudo é recusado |
| Link de aceite adulterado | Assinatura HMAC, validade de 7 dias e uso restrito a uma ação |
| Antivírus de e-mail abre o link | Abrir só mostra a página; o aceite exige o botão |
| Formulário aponta para a rede interna | O agente só acessa endereços públicos, por HTTPS, e confere cada redirecionamento |
| Texto do lead ou do site tenta comandar a IA | A IA não escolhe executivo, não tem acesso a ferramentas e tem a resposta validada |
| Código no texto do formulário | Todo valor é escapado no e-mail e nas páginas |
| Fórmula escondida no CSV | Células com início perigoso recebem um apóstrofo |
| Credencial enviada a outro endereço | Chamadas às APIs não seguem redirecionamento |
| Dados pessoais no log | O log não traz o conteúdo do webhook nem o token dos links |

## O que continua sendo sua responsabilidade

- HTTPS e limite de pedidos no proxy.
- Proteger `.env`, `.local.json` e o arquivo do banco. O banco não é criptografado pelo serviço.
- Tratar os links como senha: quem tem o link pode aceitar ou redistribuir.
- Dar à chave do CRM só as permissões necessárias.

Um texto malicioso ainda pode influenciar o resumo ou fazer um lead ser classificado como atendimento. Nesse caso ele chega ao dono ou ao gestor, e não se perde.

## Dados pessoais

O serviço guarda nome, e-mail, telefone, cargo e o texto do formulário. Quem opera responde pelo cumprimento da LGPD ou da lei local.

| Para onde vai | O quê |
|---|---|
| Modelo de IA (análise) | Motivo, cargo, empresa, origem e formulário |
| Modelo de IA (pesquisa) | Empresa, motivo, páginas do site e dados da empresa no CRM |
| Canais de aviso | Dados completos do lead |
| Evento de saída | Nome, e-mail, telefone e empresa |

Antes de ligar a IA, confira se o provedor usa os dados para treinamento e onde eles são processados.

Depois de `retencao_dias`, a rotina diária apaga os dados pessoais do banco. Ficam datas, decisão, nome da empresa no CRM e códigos do CRM, para o relatório. Cópias de segurança, e-mails já enviados e o CRM não são alterados.

Não há comando para apagar os dados de uma única pessoa. Para atender a um pedido desses antes do prazo, é preciso alterar o banco diretamente.

## Antes de publicar um fork

- Rode `git status` e confirme que `.env` e `.local.json` não aparecem.
- Não coloque nomes, e-mails ou ids reais nos arquivos de exemplo.
- Se um segredo já foi publicado, troque-o. Apagar do histórico não basta.
