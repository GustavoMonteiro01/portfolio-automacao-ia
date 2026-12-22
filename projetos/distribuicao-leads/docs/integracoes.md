# Integrações

Quatro pontos ligam o serviço ao mundo externo. Os três primeiros são configurados em JSON.

| Ponto | Arquivo | Obrigatório |
|---|---|---|
| Formulário ou automação de marketing | `config/entradas.json` | Sim |
| CRM | `config/crm.json` | Sim |
| Modelo de IA | `config/llm.json` | Não |
| Avisos e evento de saída | `.env` e `avisos.canais` | Pelo menos um canal |

Os arquivos entregues são exemplos: os caminhos e campos precisam ser trocados pelos da sua ferramenta. Para não publicar os seus dados, crie uma cópia com final `.local.json`, como `crm.local.json`. Quando ela existe, substitui a original por inteiro.

**Caminhos com ponto** indicam onde está o dado: `contato.empresa.nome` lê `{"contato": {"empresa": {"nome": "..."}}}`. Número indica posição em lista: `itens.0.id`.

## Formulário

Cada item de `formularios` vira um endereço `POST /webhook/NOME`.

```json
"meu-formulario": {
  "cabecalho_token": "X-Webhook-Token",
  "variavel_token": "WEBHOOK_TOKEN",
  "aceitar": { "tipo": ["conversao"] },
  "chave": ["id", "data"],
  "campos": {
    "email": "dados.email",
    "telefone": ["dados.celular", "dados.fixo"]
  }
}
```

| Campo | Uso |
|---|---|
| `cabecalho_token` | Cabeçalho em que a ferramenta envia o segredo |
| `variavel_token` | Variável do `.env` com o valor esperado |
| `aceitar` | Opcional. Só processa se os campos tiverem esses valores |
| `chave` | Campos que identificam a conversão. Se algum faltar, o conteúdo inteiro vira a chave |
| `campos` | De onde sai cada dado. Uma lista usa o primeiro preenchido |

Campos aceitos: `email`, `telefone`, `nome`, `cargo`, `empresa`, `site`, `porte`, `motivo`, `origem` e `formulario`. É preciso ter e-mail ou telefone.

Escolha uma `chave` que mude a cada conversão e se repita no reenvio. Só o identificador do contato não serve: a segunda conversão da mesma pessoa seria descartada.

| Resposta | Significado |
|---|---|
| 200 `recebido`, `reenvio` ou `ignorado` | Tudo certo |
| 401 | Token errado ou não configurado |
| 404 | Nome de entrada inexistente |
| 422 | JSON inválido ou lead sem e-mail e telefone |

## CRM

### Operações

| Operação | Obrigatória | Para quê |
|---|---|---|
| `contatos_por_email`, `contatos_por_telefone` | Sim | Identificar a empresa |
| `obter_empresa` | Sim | Dono, status e porte |
| `listar_empresas` | Sim | Índice de domínios e auditoria |
| `oportunidades_por_email` | Sim | Encontrar a oportunidade |
| `atualizar_oportunidade` | Sim | Responsável e campos |
| `criar_tarefa` | Sim | Primeiro contato |
| `oportunidades_por_telefone` | Não | Busca extra quando o e-mail não encontra |
| `obter_usuario` | Não | Saber se o dono está ativo |
| `listar_oportunidades` | Não | Auditoria de oportunidade sem responsável |

### Como descrever uma operação

- `{variavel}` é trocada pelo valor. Em `caminho`, ele é codificado para URL.
- Campo do `corpo` com valor vazio não é enviado. Assim, atualizar só o resumo não apaga o responsável.
- `lista` diz onde estão os itens. Sem ela, a resposta inteira é o item.
- `${NOME}` lê uma variável de ambiente.
- Resposta 404 em consultas quer dizer "nada encontrado".

| Operação | Variáveis disponíveis |
|---|---|
| `contatos_por_email`, `oportunidades_por_email` | `email` |
| `contatos_por_telefone`, `oportunidades_por_telefone` | `telefone` (+5511...), `telefone_digitos` (5511...) |
| `obter_empresa`, `obter_usuario` | `id` |
| `listar_*` | `pagina`, `deslocamento`, `tamanho` |
| `atualizar_oportunidade` | `id`, `dono_id`, `decisao`, `motivo_decisao`, `resumo_analise`, `resumo_pesquisa` |
| `criar_tarefa` | `titulo`, `descricao`, `prazo` (ISO 8601, UTC), `dono_id`, `contato_id`, `oportunidade_id` |

Em `leitura`, informe onde estão os campos de contato, empresa e oportunidade. **Confira `oportunidade.criada_em` com atenção:** sem a data, o serviço não diferencia uma oportunidade nova de uma antiga.

Crie no CRM os campos que vão receber a decisão, o motivo e os textos da IA.

### CRM que não cabe na configuração

APIs com OAuth, GraphQL ou atualização que exige o objeto completo precisam de uma classe própria:

1. Crie uma classe com os métodos do contrato `CRM`, em `distribuicao_leads/adaptadores/crm.py`.
2. Troque `CRMHttp` por ela em `_servico`, no arquivo `distribuicao_leads/__main__.py`.

Nada mais muda: regras, agentes, avisos e relatório continuam iguais.

### Tarefa concluída

Para registrar o primeiro contato, configure no CRM um webhook para `POST /webhook/crm`. A seção `crm` de `entradas.json` diz onde estão o id da tarefa e a situação.

## Modelo de IA

O exemplo segue o formato `chat/completions`, aceito por vários provedores e servidores locais. Preencha `LLM_URL`, `LLM_CHAVE` e `LLM_MODELO` no `.env`.

Para outro formato, ajuste `llm.json`. Exemplo com a instrução em campo separado e a resposta em blocos:

```json
{
  "url": "${LLM_URL}",
  "modelo": "${LLM_MODELO}",
  "cabecalhos": { "x-api-key": "${LLM_CHAVE}" },
  "corpo": {
    "model": "{modelo}",
    "max_tokens": 1500,
    "system": "{sistema}",
    "messages": [{ "role": "user", "content": "{usuario}" }]
  },
  "resposta": "content.0.text"
}
```

Alguns provedores pedem outros cabeçalhos, como a versão da API. Confira na documentação deles.

## Avisos

| Canal | Uso |
|---|---|
| `email` | SMTP com conexão segura (portas 587 ou 465) |
| `webhook` | POST para chat, bot ou ferramenta de automação |
| `console` | Só para desenvolvimento |

Dá para usar mais de um: `"canais": ["email", "webhook"]`.

O canal `webhook` envia:

```json
{"evento": "aviso", "dados": {"para": "exec-a@exemplo.com", "assunto": "...", "texto": "..."}}
```

O texto inclui o link de aceite e dados do lead. Em um grupo, qualquer participante pode clicar em aceitar, e o aceite será registrado em nome do executivo escolhido.

## Evento de saída

Se outra ferramenta também atribui o lead a alguém, preencha `EVENTO_SAIDA_URL`. A cada entrega ela recebe `lead.distribuido`, com o executivo já escolhido:

```json
{
  "evento": "lead.distribuido",
  "dados": {
    "id": 1,
    "rodada": 0,
    "decisao": "rodizio",
    "executivo": { "id": "exec-a", "email": "exec-a@exemplo.com" },
    "lead": { "nome": "...", "email": "...", "telefone": "...", "empresa": "..." },
    "oportunidade_id": "5"
  }
}
```

Só um sistema pode decidir. Desligue o rodízio da outra ferramenta para esses leads.

O canal `webhook` e o evento levam o cabeçalho `X-Assinatura: sha256=...`, um HMAC-SHA256 do corpo feito com `SAIDA_SEGREDO`. Quem recebe deve conferir.
