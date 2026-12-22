# 04 · Conciliação com parceiros: o grão certo muda o número

**Status:** rotina mensal ativa · **Área:** financeiro / dados · **Meu papel:** desenho do processo, estrutura de dados e investigação

## Objetivo
Conferir todo mês as transações de produtos digitais da base interna contra o relatório oficial de cada parceiro, num processo padronizado que qualquer pessoa do time consiga repetir.

## O que eu fiz
1. **Padronizei a estrutura** por parceiro e mês: carga semanal, consolidado interno, relatório do parceiro e conferidos.
2. Defini a **chave de cruzamento**: o ID da transação no parceiro é o ID externo na base interna.
3. Defini a **ordem de validação**: primeiro o acumulado semanal contra o consolidado mensal interno, depois a base interna validada contra o relatório do parceiro.
4. Mantive a tabela de comissões como **fonte única**, sem cópias por parceiro.

```mermaid
flowchart LR
    S[Cargas semanais] --> V1{Acumulado semanal<br/>= consolidado mensal?}
    V1 -->|Sim| V2{Base interna<br/>= relatório do parceiro?}
    V1 -->|Não| A[Investigar carga]
    V2 -->|Sim| OK[Conferido]
    V2 -->|Não| D[Lista de divergências<br/>por chave]
```

## A decisão de dados: o grão é a transação, não a tentativa
No arquivo do parceiro, cada **retentativa** de uma transação é uma linha nova. Contando linhas, uma transação que falhou duas vezes e deu certo na terceira entra como duas falhas, e a taxa de falha sai **muitas vezes maior** que a real.

**Regra adotada:** considerar só o **status final** de cada transação. Com o grão certo, a conferência de valor fecha e o que sobra são divergências pontuais, tratadas uma a uma.

A mesma regra em SQL:

```sql
SELECT pedido_id, status
FROM (
    SELECT pedido_id, status,
           ROW_NUMBER() OVER (PARTITION BY pedido_id ORDER BY tentativa_em DESC) AS rn
    FROM fato_tentativa_emissao
)
WHERE rn = 1;
```

## Resultado
- A conferência mensal segue o mesmo passo a passo para cada parceiro e mês, e qualquer pessoa do time consegue repetir.
- Com o grão certo, a taxa de falha passa a contar transações, e o que sobra de divergência é tratado caso a caso.

## Código de exemplo
- **Python:** [`exemplos/conciliacao`](../exemplos/conciliacao), com status final, desempate determinístico, taxa por linha × taxa real e conciliação por chave e valor.
- **SQL:** [`exemplos/sql`](../exemplos/sql), em que a coluna "taxa por linha" mostra quanto a métrica infla. Um teste confere se o SQL e o Python chegam ao mesmo status final.
- Os números dos exemplos são simulados.

## Stack
Python · SQL · CSV · planilhas · estrutura de pastas no Google Drive
