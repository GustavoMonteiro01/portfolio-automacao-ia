-- =============================================================================
-- Painel de Saldos dos Programas · 01 · Mapa de tipos e views de origem
-- -----------------------------------------------------------------------------
-- ÚNICO arquivo ligado às tabelas atuais do sistema. Todo o resto do pacote lê
-- apenas a tabela tipo_movimento_mapa e as cinco views abaixo.
-- Os nomes entre <> são exemplos: trocar pelos nomes reais.
-- Referência para mapear: um relatório de saldos já validado pelo Financeiro.
-- SQL de referência: PostgreSQL 16 (validado). Diferenças para MySQL 8 em docs/implantacao.md.
-- =============================================================================


-- -----------------------------------------------------------------------------
-- tipo_movimento_mapa · liga cada código de lançamento do sistema a um tipo do
-- painel. Preencher com TODOS os códigos existentes (consulta de apoio no fim).
-- Código que não estiver aqui aparece no painel como NAO_MAPEADO e gera alerta.
--
--   tipo_painel      sentido esperado   o que é
--   CREDITO          +                  pontos comprados/creditados pelo cliente
--   ESTORNO_RESGATE  +                  devolução de um resgate (pedido cancelado)
--   RESGATE          −                  consumo de pontos (pedido, voucher, cartão)
--   ESTORNO_CREDITO  −                  crédito cancelado ou devolvido ao cliente
--   EXPIRACAO        −                  pontos vencidos
--   AJUSTE           + ou −             correção manual
--   TRANSFERENCIA    + e −              entre conta principal e áreas, ou entre áreas
--                                      (gravada com os dois lados; soma zero)
-- -----------------------------------------------------------------------------
CREATE TABLE tipo_movimento_mapa (
    codigo_origem     VARCHAR(60)  NOT NULL PRIMARY KEY,
    descricao_origem  VARCHAR(200) NOT NULL,
    tipo_painel       VARCHAR(20)  NOT NULL,
    CONSTRAINT ck_tipo_painel CHECK (tipo_painel IN
      ('CREDITO','ESTORNO_RESGATE','RESGATE','ESTORNO_CREDITO','EXPIRACAO','AJUSTE','TRANSFERENCIA'))
);

-- Exemplo de carga (trocar pelos códigos reais):
-- INSERT INTO tipo_movimento_mapa VALUES
--   ('<cod_credito>',        'Crédito de pontos',            'CREDITO'),
--   ('<cod_resgate_pedido>', 'Resgate em pedido',            'RESGATE'),
--   ('<cod_cancelamento>',   'Cancelamento de pedido',       'ESTORNO_RESGATE'),
--   ('<cod_transf_area>',    'Distribuição para área',       'TRANSFERENCIA');


-- -----------------------------------------------------------------------------
-- vw_programa · cadastro, 1 linha por programa
-- -----------------------------------------------------------------------------
CREATE VIEW vw_programa AS
SELECT
    h.<id>        AS programa_id,
    h.<nome>      AS nome,
    h.<vertical>  AS vertical,
    h.<url>       AS url,
    CASE WHEN h.<ativo> THEN 1 ELSE 0 END AS ativo
FROM <tabela_programas> h;


-- -----------------------------------------------------------------------------
-- vw_area · áreas de cada programa
-- -----------------------------------------------------------------------------
CREATE VIEW vw_area AS
SELECT a.<id> AS area_id, a.<programa_id> AS programa_id, a.<nome> AS nome
FROM <tabela_areas> a;


-- -----------------------------------------------------------------------------
-- vw_saldo_programa_atual · saldo agora, 1 linha por programa
--   MESMA regra das relatório de referência (conferência no 04).
-- -----------------------------------------------------------------------------
CREATE VIEW vw_saldo_programa_atual AS
SELECT
    h.<id>                                  AS programa_id,
    COALESCE(<saldo_conta_principal>, 0)    AS saldo_principal,
    COALESCE(<soma_saldo_areas>, 0)         AS saldo_areas
FROM <tabela_programas> h
LEFT JOIN <tabela_saldos> s ON s.<programa_id> = h.<id>;


-- -----------------------------------------------------------------------------
-- vw_saldo_area_atual · saldo agora de cada área
-- -----------------------------------------------------------------------------
CREATE VIEW vw_saldo_area_atual AS
SELECT a.<programa_id> AS programa_id, a.<id> AS area_id, COALESCE(a.<saldo>, 0) AS saldo
FROM <tabela_areas> a;


-- -----------------------------------------------------------------------------
-- vw_extrato_programa · 1 linha por lançamento, desde o primeiro
--   valor com sinal: entrada positiva, saída negativa
--   data_hora no fuso America/Sao_Paulo; data_lancamento = data dela
--   conta = 'AREAS' quando o lançamento é de uma área (area_id preenchido)
-- -----------------------------------------------------------------------------
CREATE VIEW vw_extrato_programa AS
SELECT
    e.<id>                                         AS lancamento_id,
    e.<programa_id>                                 AS programa_id,
    e.<data_hora_local>                            AS data_hora,
    CAST(e.<data_hora_local> AS DATE)              AS data_lancamento,
    CASE WHEN e.<area_id> IS NULL THEN 'PRINCIPAL' ELSE 'AREAS' END AS conta,
    e.<area_id>                                    AS area_id,
    CAST(e.<codigo_tipo> AS VARCHAR(60))           AS codigo_origem,
    COALESCE(m.tipo_painel, 'NAO_MAPEADO')         AS tipo,
    e.<valor_com_sinal>                            AS valor,
    e.<descricao>                                  AS descricao,
    e.<pedido_id>                                  AS pedido_id,      -- opcional: NULL se não existir
    e.<destino_resgate>                            AS destino,        -- opcional: VOUCHER, DIGITAL, PRODUTO, SERVICO, OUTRO
    e.<origem>                                     AS origem,         -- opcional: ADMIN, API, IMPORTACAO, SISTEMA
    e.<usuario>                                    AS usuario         -- opcional: quem lançou (ajustes)
FROM <tabela_extrato> e
LEFT JOIN tipo_movimento_mapa m ON m.codigo_origem = CAST(e.<codigo_tipo> AS VARCHAR(60));


-- -----------------------------------------------------------------------------
-- Apoio ao mapeamento: todos os códigos que existem hoje no extrato, com
-- quantidade, sinal e período. Toda linha precisa ir para tipo_movimento_mapa.
-- -----------------------------------------------------------------------------
-- SELECT e.<codigo_tipo> AS codigo, COUNT(*) AS lancamentos,
--        SUM(CASE WHEN e.<valor_com_sinal> > 0 THEN 1 ELSE 0 END) AS positivos,
--        SUM(CASE WHEN e.<valor_com_sinal> < 0 THEN 1 ELSE 0 END) AS negativos,
--        MIN(e.<data_hora_local>) AS primeiro, MAX(e.<data_hora_local>) AS ultimo
-- FROM <tabela_extrato> e
-- GROUP BY e.<codigo_tipo>
-- ORDER BY lancamentos DESC;
