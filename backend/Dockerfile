# ===== Dockerfile multi-stage — Backend (FastAPI + MongoDB) =====

# Stage 1 : dépendances
FROM python:3.11-slim AS deps
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# Stage 2 : runtime léger
FROM python:3.11-slim AS runtime
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=deps /install /usr/local
COPY . .
EXPOSE 8001
# La connexion DB est fournie uniquement via la variable d'environnement MONGO_URL / DATABASE_URL
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8001"]
