# Arquitetura

## Visão geral

```mermaid
flowchart TB
  subgraph Externas[Ferramentas externas]
    F[Formulário]
    C[(CRM)]
    M[Modelo de IA]
    A[E-mail ou chat]
  end
  subgraph Servico[Serviço]
    H[Servidor HTTP]
    Q[(SQLite: conversões e fila)]
    E[Trabalhador de entrega]
    P[Trabalhador de pesquisa]
  end
  F -->|webhook| H --> Q
  Q --> E
  Q --> P
  E <--> C
  E --> M
  E --> A
  P --> M
  P --> C
  A -->|aceite| H
```

O servidor só grava e responde. O trabalho acontece depois, em duas trilhas separadas, para a pesquisa da empresa nunca segurar a entrega.

## Etapas

| Tarefa | O que faz | Próxima |
|---|---|---|
| `processar` | Identifica a empresa | `decidir` ou espera do gestor |
| `decidir` | Consulta a carteira, analisa o pedido e escolhe o executivo | `oportunidade` e `pesquisar` |
| `oportunidade` | Procura a oportunidade a cada 5 min, por até 30 min | `gravar` |
| `gravar` | Atualiza a oportunidade e cria a tarefa no CRM | `avisar` |
| `avisar` | Envia o aviso e inicia o prazo | `lembrete`, `alerta` e `evento` |
| `pesquisar` | Roda o agente de pesquisa | – |
| `diario` | Atualiza o índice, remove dados antigos e audita | – |

Quando não há conflito, `processar` já executa a decisão na mesma tarefa.

## Estados da conversão

```mermaid
stateDiagram-v2
  [*] --> recebido
  recebido --> aguardando_gestor: conflito
  aguardando_gestor --> empresa_confirmada: gestor escolhe
  recebido --> atendimento
  empresa_confirmada --> atendimento
  recebido --> aguardando_oportunidade
  empresa_confirmada --> aguardando_oportunidade
  aguardando_oportunidade --> gravado
  gravado --> aguardando_aceite
  aguardando_aceite --> aceito
  aguardando_aceite --> aguardando_oportunidade: redistribuição
  aceito --> [*]
  atendimento --> [*]
```

Depois do prazo de retenção, qualquer estado passa a `anonimizado`.

## Código

| Arquivo | Responsabilidade |
|---|---|
| `servico.py` | Fluxo completo |
| `identificacao.py` | Cruzamento de e-mail, telefone, domínio e nome |
| `repositorio.py` | Banco, fila de tarefas, rodízio e índice |
| `servidor.py` | Webhooks, páginas de aceite e do gestor |
| `entrada.py` | Tradução do webhook para o formato interno |
| `agentes/` | Análise, pesquisa e leitura segura de sites |
| `adaptadores/` | CRM, modelo de IA e canais de aviso |
| `auditoria.py` | Auditoria e relatório |
| `mensagens.py` | Textos dos avisos |
| `demo.py` | Cenários simulados, usados também nos testes |

## Banco

| Tabela | Conteúdo |
|---|---|
| `conversoes` | Uma linha por conversão: lead, decisão, motivo, horários e ligações com o CRM |
| `jobs` | Tarefas pendentes, concluídas e com falha |
| `rodizio` | Último executivo de cada fila |
| `avisos` | O que já foi enviado, por canal |
| `indice_empresas`, `indice_dominios` | Cópia mínima da carteira para busca por domínio e nome |

## O que acontece quando algo falha

| Falha | Comportamento |
|---|---|
| O formulário reenvia o webhook | A chave da conversão barra a repetição |
| CRM, IA ou e-mail fora do ar | Até 6 tentativas em cerca de 30 minutos; depois, aviso ao gestor |
| O processo cai | Ao voltar, as tarefas em andamento são retomadas |
| Um de dois canais de aviso falha | Só o canal que falhou é repetido |
| Não há executivo ativo na fila | Tenta de novo e avisa o gestor |

**Risco que permanece:** se o processo cair depois que o CRM criou a tarefa, ou que o e-mail saiu, mas antes de o serviço registrar isso, a retomada repete a ação. O resultado seria uma tarefa ou um aviso em dobro, nunca um lead perdido.

## Quando trocar o SQLite

Um processo com SQLite atende bem à distribuição de leads, em que cada entrega leva poucas chamadas. Troque por um banco em servidor se precisar de duas cópias do serviço ao mesmo tempo. A mudança fica concentrada em `repositorio.py`.
