# Ambiente de demonstração e teste. Não usar em produção: a API não tem login.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home app
USER app
EXPOSE 8090
CMD ["sh", "-c", "python testes/teste_automatico.py --sem-desempenho && exec python api/referencia/servidor.py --host 0.0.0.0 --porta 8090"]
