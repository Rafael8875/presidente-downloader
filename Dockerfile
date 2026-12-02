# Imagem oficial do Python 3.12 (leve)
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

# FFmpeg é essencial: o Instagram entrega vídeo e áudio separados (DASH)
# e o MP3 precisa de conversão.
RUN apt-get update && \
    apt-get install -y --no-install-recommends ffmpeg ca-certificates && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependências primeiro (melhor cache de build)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Código da aplicação
COPY . .

# Pastas graváveis (downloads/temp são efêmeros no Render)
RUN mkdir -p downloads temp static && \
    chmod 777 downloads temp

EXPOSE 8000

# Render injeta a porta em $PORT; localmente usa 8000
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
