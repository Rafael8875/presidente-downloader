# Presidente Downloader

Aplicação web para baixar vídeos (MP4) e áudios (MP3) do Instagram, usando FastAPI, yt-dlp e FFmpeg.

## Recursos

- Analisa a URL do Instagram e mostra thumbnail, título e duração.
- Download em MP4 (melhor qualidade) e extração de MP3 (192 kbps).
- Progresso em tempo real (porcentagem, velocidade, ETA).
- Botão **Baixar arquivo para o PC** ao concluir + histórico com abrir/excluir.
- Aceita links sem `https://` e trata bloqueios do Instagram com mensagens claras.
- Suporte opcional a `cookies.txt` (local) ou variável de ambiente (Render).
- Docker pronto para Render/Railway.

## Rodar localmente (Windows)

1. Instale **Python 3.12+** e **FFmpeg** (e deixe o `ffmpeg` no PATH).
2. Execute `start.bat`.
3. Abra <http://localhost:8000>.

Sem FFmpeg o MP3 não funciona e o MP4 cai para o arquivo progressivo (qualidade menor).

## Docker

```bash
docker build -t presidente-downloader .
docker run --rm -p 8000:8000 presidente-downloader
```

## Deploy no Render (onrender.com)

O projeto já tem `Dockerfile` e `render.yaml` prontos.

1. Suba o projeto para um repositório no GitHub.
2. No Render: **New > Blueprint**, selecione o repositório (ele lê o `render.yaml`).
   - Ou **New > Web Service > Docker**, com health check em `/api/health`.
3. A porta é lida de `PORT` automaticamente e o FFmpeg já vem instalado na imagem.
4. (Opcional) Configure a variável `COOKIES_TXT` para posts que exigem login.

Observações do plano gratuito do Render:

- A instância hiberna após alguns minutos sem acesso; o primeiro acesso demora ~30s.
- O disco é efêmero: os arquivos em `downloads/` somem em restart/redeploy. Baixe o
  arquivo pelo botão da interface logo após a conclusão.
- O `progress_db` é em memória, então rode com **1 instância** (padrão).

## Cookies (posts privados / erro de login)

1. Instale a extensão "Get cookies.txt LOCALLY" no navegador.
2. Acesse `instagram.com` logado e exporte o `cookies.txt`.
3. Local: salve como `cookies.txt` na raiz do projeto.
4. Render: cole o conteúdo em `COOKIES_TXT`. Se preferir base64, defina
   `COOKIES_TXT_BASE64=1` e cole o valor codificado.

Sem cookies, o app funciona para posts públicos, mas o Instagram pode limitar
requisições (aguarde alguns minutos e tente de novo).

## Tecnologias

- **Backend:** FastAPI, yt-dlp, uvicorn
- **Frontend:** HTML5, CSS3, JavaScript puro
- **Mídia:** FFmpeg (merge DASH e conversão para MP3)
