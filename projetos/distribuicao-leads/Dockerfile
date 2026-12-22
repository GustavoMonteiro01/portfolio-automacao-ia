FROM python:3.13-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home app && mkdir dados && chown app dados
COPY distribuicao_leads ./distribuicao_leads
COPY config ./config
USER app
ENV PYTHONUNBUFFERED=1
VOLUME /app/dados
EXPOSE 8080
CMD ["python", "-m", "distribuicao_leads", "servir", "--endereco", "0.0.0.0"]
