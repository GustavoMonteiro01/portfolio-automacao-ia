-- =============================================================================
-- Painel de Saldos dos Programas · 02 · Índices na tabela de extrato
-- -----------------------------------------------------------------------------
-- O saldo de qualquer data é calculado a partir do extrato, então as consultas
-- filtram sempre por data e por programa. Criar na TABELA de origem (não na view).
-- Trocar <tabela_extrato> e os nomes de coluna pelos reais.
-- =============================================================================

CREATE INDEX ix_extrato_programa_data ON <tabela_extrato> (<programa_id>, <data_hora_local>);
CREATE INDEX ix_extrato_data         ON <tabela_extrato> (<data_hora_local>);
CREATE INDEX ix_extrato_codigo       ON <tabela_extrato> (<codigo_tipo>);
