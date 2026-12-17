FROM python:3.12-slim AS base

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt --no-cache-dir

RUN useradd --create-home polyfact && install -d -o polyfact /app/.cache
COPY src/ src/
COPY data/ data/
USER polyfact

EXPOSE 8000
HEALTHCHECK --timeout=5s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/healthz', timeout=3)"]

# Gunicorn reads WEB_CONCURRENCY. Leave proxy header handling to the app.
CMD ["sh", "-c", "export WEB_CONCURRENCY=${WEB_CONCURRENCY:-2}; exec gunicorn -k uvicorn.workers.UvicornWorker src.app:app --bind 0.0.0.0:8000 --forwarded-allow-ips ''"]

