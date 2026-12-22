# Distribuição automática de leads

Serviço que recebe o lead do formulário, descobre se a empresa já tem dono, escolhe o executivo certo, pesquisa a empresa com IA e cobra o primeiro contato.

Funciona com qualquer ferramenta de formulário, CRM ou modelo de IA que tenha API HTTP em JSON. A ligação é feita por arquivos de configuração. O código é Python, sem dependências externas.

**Status:** projeto em andamento, testado com CRM e IA simulados; ainda não está em produção.

**Como foi feito:** as regras, os casos de borda e as decisões são do projeto que eu conduzo; o código foi escrito em par com IA, e eu reviso e decido o que entra. Os dados são simulados e os nomes, inventados.

## O que ele garante

Cada empresa tem um dono só, o aceite do lead fica registrado e dois executivos não recebem a mesma empresa.

## Como funciona

```mermaid
flowchart LR
  A[Formulário] --> B[Recepção]
  B --> C[Identificação da empresa]
  C -->|chaves em conflito| G[Gestor escolhe]
  G --> D
  C --> D{Tem dono ativo?}
  D -->|sim| E[Dono da carteira]
  D -->|não| F[Fila por porte]
  E --> H[CRM: oportunidade e tarefa]
  F --> H
  H --> I[Aviso com botão Aceitar]
  I --> J[Prazo, lembrete e alerta]
  C -.-> K[Agente de IA pesquisa a empresa]
  K -.-> I
```

- **Carteira primeiro.** Empresa com dono ativo vai para o dono, seja qual for o porte.
- **Rodízio justo.** Sem dono, o porte define a fila. Uma falha no meio do caminho não faz a fila andar duas vezes.
- **IA que informa, regra que decide.** Os agentes classificam o pedido e pesquisam a empresa. Quem escolhe o executivo é sempre a regra.
- **Pesquisa com evidência.** Cada achado do agente precisa citar um trecho que exista na fonte. O que não tem prova aparece como "não encontrado".
- **Nenhum lead some em silêncio.** Se uma ferramenta cai, o serviço tenta de novo. Se não der, avisa o gestor.

## Teste em 1 minuto

Os comandos deste README rodam dentro de `projetos/distribuicao-leads`.

Precisa só do Python 3.11 ou mais novo. No Windows, rode antes `pip install tzdata`.

```bash
python -m distribuicao_leads demo
```

O comando roda 8 cenários com dados simulados. CRM, IA e relógio também são simulados, e nada sai da sua máquina.

Para rodar os testes:

```bash
python -m unittest discover -s tests
```

## Coloque no ar

1. Copie `.env.example` para `.env` e preencha.
2. Copie `config/regras.json` para `config/regras.local.json` e coloque seus executivos, filas e prazos. Arquivos `.local.json` ficam fora do Git.
3. Ajuste a ligação com o CRM e com o formulário, conforme [Integrações](docs/integracoes.md).
4. Confira e inicie:

```bash
python -m distribuicao_leads verificar
python -m distribuicao_leads servir
```

5. Envie um lead de teste, com o token que está no `.env`:

```bash
curl -H "X-Webhook-Token: SEU_TOKEN" -d @exemplos/webhook-generico.json http://localhost:8080/webhook/generico
```

O roteiro completo, com as validações antes da produção, está em [Implantação](docs/implantacao.md).

## Comandos

| Comando | O que faz |
|---|---|
| `demo` | Roda os 8 cenários simulados |
| `verificar` | Confere a configuração sem chamar ferramentas externas |
| `servir` | Inicia o serviço (`--endereco`, `--porta`) |
| `pesquisar --empresa "Nome" --site empresa.com.br` | Roda só o agente de pesquisa |
| `auditar` | Lista as divergências da carteira e das entregas |
| `relatorio --dias 7 --csv semana.csv` | Mostra o resumo e grava as linhas em CSV |
| `reprocessar` | Reabre as tarefas que pararam por erro |

Todos começam com `python -m distribuicao_leads`. Para usar outra pasta de configuração, passe `--config PASTA` antes do comando.

## Documentação

| Documento | Conteúdo |
|---|---|
| [Regras de entrega](docs/regras-de-entrega.md) | Quem recebe cada lead e por quê |
| [Agentes de IA](docs/agentes-de-ia.md) | Análise do pedido, pesquisa da empresa e auditoria |
| [Arquitetura](docs/arquitetura.md) | Etapas, estados, dados e falhas |
| [Integrações](docs/integracoes.md) | Como ligar formulário, CRM, IA e avisos |
| [Configuração](docs/configuracao.md) | Todos os campos e variáveis |
| [Implantação](docs/implantacao.md) | Passo a passo até a produção |
| [Operação](docs/operacao.md) | Rotina, problemas comuns e cópia de segurança |
| [Segurança e privacidade](docs/seguranca-e-privacidade.md) | Proteções, dados pessoais e limites |
| [Cenários de teste](docs/cenarios-de-teste.md) | Os 8 cenários e onde cada um é testado |
| [Decisões](docs/decisoes.md) | O que foi decidido, o motivo e como mudar |

## Limites conhecidos

- Se o CRM criar a tarefa e a resposta se perder (tempo esgotado), a nova tentativa pode criar uma segunda. Resolver isso depende de o CRM aceitar chave de idempotência ou busca por referência.
- Roda em um único processo com SQLite. Não inicie duas cópias com o mesmo banco.
- Os testes usam CRM e IA simulados. A ligação com as suas ferramentas precisa ser validada na implantação.
- O serviço não cria oportunidades nem muda o dono da empresa no CRM.
- CRMs com renovação automática de token (OAuth) exigem um adaptador próprio. Veja [Integrações](docs/integracoes.md#crm-que-não-cabe-na-configuração).
