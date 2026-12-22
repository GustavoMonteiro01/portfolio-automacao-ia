.PHONY: instalar teste lint formatar kpis auditoria coleta painel

instalar:
	python -m pip install -e ".[dev]"

teste:
	python -m pytest --cov --cov-report=term-missing

lint:
	ruff check . && ruff format --check .

formatar:
	ruff check --fix . && ruff format .

kpis:
	python -m exemplos.sql.kpis

auditoria:
	python -m exemplos.auditoria_markup.auditoria exemplos/auditoria_markup/dados_exemplo.csv

coleta:
	python -m exemplos.api_coleta.demo

painel:
	python -m exemplos.sql.painel exemplos/sql/painel.svg
