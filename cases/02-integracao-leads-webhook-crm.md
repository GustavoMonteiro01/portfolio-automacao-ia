# 02 · Integração de leads por webhook com o CRM

**Status:** em uso · **Área:** comercial / integração de sistemas · **Meu papel:** mapeamento do fluxo, regra de negócio e especificação; **a implementação foi feita pelo time de desenvolvimento**

## Objetivo
Todo lead que entra pela plataforma de atendimento deve ter registro no CRM, em qualquer etapa, inclusive quando a conversa termina no atendimento automático. E o mesmo cliente não pode gerar cadastro repetido.

## O que eu fiz
1. Mapeei os eventos que a plataforma de atendimento dispara por **webhook** e os campos do payload JSON de cada um.
2. Defini a regra de **criar ou atualizar (upsert)**:
   - a chave natural do lead é o **e-mail normalizado**;
   - se existe oportunidade aberta desse e-mail dentro da janela de dias, **atualiza** a etapa;
   - se não existe, **cria** uma oportunidade nova;
   - todo evento, inclusive o encerramento pelo atendimento automático, vira registro no CRM.
3. Documentei o fluxo **campo por campo** (origem, destino e regra), com as tabelas de criar e de atualizar, e entreguei a especificação ao desenvolvimento. A integração foi feita em código próprio, sem ferramenta no-code.

**Regra especificada (a que está em uso):**

```mermaid
flowchart TD
    W[Evento de lead<br/>webhook JSON] --> B{Oportunidade do mesmo<br/>e-mail nos últimos dias?}
    B -->|Sim| U[Atualiza a oportunidade]
    B -->|Não| C[Cria oportunidade]
```

## Resultado
- **Objetivo do desenho:** todo lead que entra vira registro no CRM, inclusive os encerrados no atendimento automático, e o comercial passa a enxergar o funil inteiro.
- **A regra evita duplicidade dentro da janela configurável.** Depois da janela, um novo contato do mesmo e-mail abre uma oportunidade nova, de propósito.
- O funil completo no CRM é a base para medir conversão por etapa.

## Código de exemplo
O exemplo didático em [`exemplos/webhook_crm`](../exemplos/webhook_crm), com testes em [`tests/test_webhook_crm.py`](../tests/test_webhook_crm.py), implementa a mesma regra e **acrescenta** os cuidados que eu levaria a qualquer integração desse tipo (não fazem parte da especificação descrita acima):

```mermaid
flowchart TD
    W[Corpo bruto do webhook] --> S{Assinatura HMAC confere?}
    S -->|Não| X1[Recusa e registra no log]
    S -->|Sim| V{JSON e campos válidos?}
    V -->|Não| X2[Recusa e registra no log]
    V -->|Sim| R{event_id já processado?}
    R -->|Sim| I[Ignora - idempotência]
    R -->|Não| B{Oportunidade aberta do mesmo<br/>e-mail dentro da janela?}
    B -->|Sim| O{Evento mais antigo que<br/>o último aplicado?}
    O -->|Sim| H[Só registra no histórico]
    O -->|Não| U[Atualiza etapa]
    B -->|Não| C[Cria oportunidade]
    U --> L[Log com e-mail mascarado]
    H --> L
    C --> L
```

O que o exemplo cobre:
- verificação de assinatura **HMAC-SHA256** com comparação em tempo constante, e o JSON lido do **mesmo corpo** que foi assinado;
- validação de campos, tipos, e-mail, formato do `event_id` e data do evento (data no futuro é recusada);
- e-mail normalizado como chave natural;
- **idempotência** por `event_id`;
- **eventos fora de ordem** (pelo campo `ocorrido_em`) não fazem a etapa voltar;
- log estruturado com e-mail mascarado.

```bash
python -m pytest tests/test_webhook_crm.py -v
```

## Decisões e limites do exemplo
- A idempotência fica num `set` em memória para o exemplo ser legível. Em produção ela fica no banco, com **restrição de chave única** em `event_id`, o que também resolve dois eventos iguais chegando ao mesmo tempo.
- O exemplo não tem camada HTTP. Num endpoint, `PayloadInvalido` vira resposta 400 e `AssinaturaInvalida` vira 401; as duas recusas ficam registradas no log.

## Stack
Webhook · JSON · API REST do CRM · Python (exemplo) · especificação técnica para o desenvolvimento
