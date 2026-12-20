FROM python:3.13-slim

WORKDIR /app

# Keeps the embedding model in the image, so the container doesn't download it at startup.
ENV FASTEMBED_CACHE_PATH=/app/.fastembed_cache

COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY api/ api/
COPY data/ data/
RUN python api/embed.py

# main.py imports its neighbours (search, answer), so run from api/.
WORKDIR /app/api

# The app only reads its files, so they stay owned by root and it can't change them.
RUN useradd --create-home app
USER app
CMD exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}
