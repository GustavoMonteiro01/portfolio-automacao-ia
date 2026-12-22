# Dados de exemplo

Tudo aqui é fictício, gerado por `scripts/gerar_dados_exemplo.py` com semente fixa.

| Arquivo | Colunas |
|---|---|
| `catalogo_programas.csv` | Catálogo; Vertical; URL |
| `historico_planilha.csv` | data_ref; nome; url; saldo_principal; saldo_areas (uma linha por programa e semana) |

Para testar com o histórico real, salve os dois arquivos, com as mesmas colunas, em `dados/reais/` e rode:

```bash
DADOS_DIR=dados/reais python3 testes/teste_automatico.py
```

O `.gitignore` bloqueia tudo em `dados/` que não seja `exemplo/`. Não force a inclusão: são nomes e saldos de clientes.
