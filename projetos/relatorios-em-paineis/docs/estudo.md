# Estudo: de planilha para painel ou consulta

Inventário de exemplo de uma loja virtual com vários parceiros, usado para mostrar o método.

## 1. Inventário

| # | Relatório | Tipo de dado | Destino | Assunto |
|---|---|---|---|---|
| 1 | Pedidos | Evento | Painel | Vendas |
| 2 | Cancelamentos | Evento | Painel, junto com Pedidos | Vendas |
| 3 | Reembolsos | Evento | Painel, junto com Pedidos | Vendas |
| 4 | Estoque atual | Fotografia | Consulta | Produtos |
| 5 | Estoque por dia | Fotografia | Painel, depois de criar a cópia diária | Produtos |
| 6 | Cadastro de produtos | Fotografia | Consulta | Produtos |
| 7 | Cadastro de parceiros | Fotografia | Consulta | Parceiros |
| 8 | Avaliação dos clientes | Evento | Painel | Parceiros |
| 9 | Notas para a contabilidade | Evento | Consulta com exportação | Financeiro |

**Resultado:** 9 planilhas viram 3 painéis (Vendas, Estoque e Avaliações) e 4 consultas.

## 2. Perguntas para quem usa

1. O que você procura quando baixa: um número, uma lista ou um item?
2. Com que frequência baixa?
3. O que faz depois: filtra, soma, envia ou guarda?

A primeira resposta define o destino. A terceira mostra o que a tela precisa fazer sozinha.

## 3. Perguntas para o time de desenvolvimento

1. De quais tabelas o relatório sai, e a consulta pode ser reaproveitada?
2. Quantas linhas tem um mês normal?
3. Toda linha tem data?
4. Há uma cópia do banco só para leitura?
5. Há dados pessoais? Quem pode ver?

## 4. Ordem de trabalho

1. **Cópia diária do estoque.** É o único dado que se perde a cada dia sem gravação.
2. **Painel de Vendas.** Junta três planilhas em uma tela.
3. **Modelo da tela de consulta.** Feito uma vez; os próximos relatórios mudam só colunas, filtros e totais.
4. **Demais relatórios,** começando pelos mais baixados.

## 5. Como saber se funcionou

- Downloads por semana, antes e depois.
- Tempo entre a pergunta e a resposta, medido com quem usa.
- Diferença entre o total do painel e o da planilha antiga: precisa ser zero antes de desligar a planilha.
