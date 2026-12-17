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

FROM base AS media
USER root
COPY requirements-media.txt .
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-ben \
    tesseract-ocr-tam tesseract-ocr-tel tesseract-ocr-mar tesseract-ocr-guj \
    tesseract-ocr-kan tesseract-ocr-mal tesseract-ocr-pan tesseract-ocr-ori \
    tesseract-ocr-urd tesseract-ocr-asm \
    && rm -rf /var/lib/apt/lists/* \
    && pip install -r requirements-media.txt --no-cache-dir
USER polyfact

# Keep the default image free of media tools and models.
FROM base AS production
