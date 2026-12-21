# Imagem do Meu Dinheiro Analytics: ETL + Prefect (serviço "pipeline") e painel Streamlit (serviço "painel").
# Construída a partir da raiz do repositório (veja analytics/docker-compose.yml). Sem dados/ nem .env (.dockerignore).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PREFECT_SERVER_ANALYTICS_ENABLED=false \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app
COPY requirements.txt .
COPY analytics/requirements.txt analytics/requirements-fluxo.txt analytics/
RUN pip install -r analytics/requirements-fluxo.txt

COPY alembic.ini ./
COPY api/ api/
COPY backend/ backend/
COPY migrations/ migrations/
COPY scripts/ scripts/
COPY analytics/ analytics/

RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

CMD ["python", "-m", "analytics.fluxo", "--help"]
