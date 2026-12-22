# Homologação · Saldos dos programas (v2)

Fazer com Financeiro e Operações, no ambiente de homologação com dados reais.

## 1. Dados
- [ ] Consulta de apoio do `01`: todo código de lançamento existente está em `tipo_movimento_mapa`.
- [ ] `04_conferencia.sql`: 4.1, 4.2, 4.3 e 4.5 voltam vazias.
- [ ] 4.6 bate com o relatório de referência baixado no mesmo momento (total, conta principal e áreas).
- [ ] 10 maiores saldos conferidos programa a programa com o relatório baixado.
- [ ] Um programa com transferência para área: os dois lados no extrato, mesmo horário, saldo total sem degrau.

## 2. Saldo histórico
- [ ] Escolher 3 datas passadas com relatório de referência arquivado. O saldo da tela, com "Até" nessa data, é igual ao do arquivo.
- [ ] Indicador "Líquido" = saldo final − saldo inicial em 7, 30 e 90 dias.
- [ ] Cascata: saldo inicial + etapas = saldo final.

## 3. Tela
- [ ] Atalhos 7, 30 e 90 dias e datas livres recalculam indicadores, cascata, série, tabela e movimentações.
- [ ] Cada indicador mostra o comparativo com o período anterior de igual tamanho.
- [ ] Clique numa etapa da cascata abre Movimentações filtrada por aquele tipo.
- [ ] Aviso "fora do escopo" abre a lista; escopo Todos mostra ativos e fora juntos.
- [ ] Tabela: ordenar por coluna, filtrar situação, linha expansível, rodapé com totais.
- [ ] Painel do programa: números, cascata, 52 semanas, conta principal e áreas, linha do tempo, extrato com saldo depois. Fecha com Esc.
- [ ] Movimentações: filtros de tipo, conta, origem e valor mínimo; paginação; total de lançamentos.
- [ ] Exportar CSV de programas, movimentações e extrato abre no Excel com acentos e números certos.
- [ ] Alertas: cada um leva aos programas certos.
- [ ] Usuário sem permissão: menu oculto e API 403. Conferência só com a permissão de TI.
- [ ] Celular: sem rolagem lateral na página; tabelas rolam dentro da caixa.

## 4. Desempenho
- [ ] Visão geral de 90 dias carrega em até 2 s com a base real.
