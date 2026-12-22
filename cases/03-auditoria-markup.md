# 03 · Controle preventivo de margem (auditoria de markup)

**Status:** rotina diária ativa · **Área:** controle financeiro / qualidade de dados · **Meu papel:** idealização, regra de cálculo e rotina

## Objetivo
Cada catálogo de cliente tem um markup definido sobre o custo dos produtos digitais que ele oferece. O objetivo é conferir todos os itens de dezenas de catálogos todos os dias e avisar o time só do que sai da regra, com antecedência.

## O que eu fiz
1. Defini a regra: markup aplicado = (preço de venda ÷ custo − 1) × 100, comparado ao markup esperado do catálogo, com tolerância em pontos percentuais.
2. Montei uma rotina diária que combina um **script de verificação** com uma **análise por IA**. O script calcula e classifica cada item. A IA resume os achados e destaca padrões, como um catálogo inteiro afetado ou o mesmo produto em vários catálogos.
3. O resultado chega ao time como relatório, só com o que precisa de ação.

```mermaid
flowchart LR
    A[Base de produtos<br/>custo, preço, markup esperado] --> B[Script de verificação]
    B --> C{Desvio dentro<br/>da tolerância?}
    C -->|Sim| D[OK]
    C -->|Não| E[ABAIXO / ACIMA]
    B --> F[DADO_INVALIDO<br/>quarentena]
    E --> G[Resumo por IA<br/>padrões e prioridade]
    F --> G
    G --> H[Relatório diário ao time]
```

## Resultado
- A conferência passou a ser uma **rotina automática diária**.
- Item fora do markup esperado é apontado **no mesmo dia**.
- **Regra de qualidade de dados com quarentena:** custo zerado, campo vazio ou valor inválido aparecem separados e não quebram a rotina.

## Código de exemplo
[`exemplos/auditoria_markup`](../exemplos/auditoria_markup) traz a regra de cálculo, a classificação (OK, ABAIXO, ACIMA, DADO_INVALIDO), um CSV fictício e os testes em [`tests/test_auditoria_markup.py`](../tests/test_auditoria_markup.py).

```bash
python -m exemplos.auditoria_markup.auditoria exemplos/auditoria_markup/dados_exemplo.csv
```

- Lê o CSV exportado pelo Excel brasileiro (`;`, vírgula decimal, milhar com ponto e BOM).
- Valores em dinheiro com `Decimal`, nunca `float`.
- O **código de saída** é 1 quando há problemas: é o sinal para a orquestração (rotina agendada, CI) disparar alerta.

## Stack
Python · CSV / base do sistema · LLM para sumarização · rotina agendada
