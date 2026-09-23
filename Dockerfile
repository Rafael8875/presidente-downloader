# Use a imagem oficial do Python 3.12 (leve)
FROM python:3.12-slim

# Instala o FFmpeg (Essencial para o yt-dlp juntar video e converter para mp3)
RUN apt-get update && \
    apt-get install -y ffmpeg && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Define o diretório de trabalho
WORKDIR /app

# Copia e instala as dependências
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia todo o projeto para dentro do container
COPY . .

# Garante que as pastas existam e tenham permissão de escrita
RUN mkdir -p downloads temp && \
    chmod 777 downloads temp

# A plataforma (Render/Railway) normalmente injeta a porta na variável PORT
ENV PORT=8000
EXPOSE $PORT

# Inicia o servidor
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT}"]
