# API v2 do Meu Dinheiro (FastAPI) servindo também o site. Usado pelo docker-compose.yml,
# que sobe junto um PostgreSQL e liga o MODO=demo (login e visitante).
# O .dockerignore deixa dados/ e .env de fora: nenhum dado pessoal entra na imagem.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt "psycopg[binary]>=3.2"

COPY alembic.ini index.html ./
COPY api/ api/
COPY backend/ backend/
COPY migrations/ migrations/
COPY css/ css/
COPY js/ js/

# sem root dentro do contêiner
RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/', timeout=2)"
# sobe as migrações do Alembic e a API (0.0.0.0 dentro do contêiner; o compose só publica em 127.0.0.1)
CMD ["python", "-m", "api", "8000", "--host", "0.0.0.0"]
