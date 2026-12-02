import os
import re
import uuid
import asyncio
import base64
import logging
import shutil
from typing import Dict, Any, Optional
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from pydantic import BaseModel
import yt_dlp

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Presidente Downloader")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOADS_DIR = os.path.join(BASE_DIR, "downloads")
TEMP_DIR = os.path.join(BASE_DIR, "temp")
STATIC_DIR = os.path.join(BASE_DIR, "static")

os.makedirs(DOWNLOADS_DIR, exist_ok=True)
os.makedirs(TEMP_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

# cookies.txt exportado do navegador (opcional) resolve posts que exigem login
COOKIES_FILE = os.path.join(BASE_DIR, "cookies.txt")

def bootstrap_cookies_from_env():
    """Em produção (ex.: Render) o cookies.txt pode vir de variável de ambiente."""
    if os.path.isfile(COOKIES_FILE):
        return
    raw = os.getenv("COOKIES_TXT")
    if not raw:
        return
    if os.getenv("COOKIES_TXT_BASE64") == "1":
        raw = base64.b64decode(raw).decode("utf-8")
    with open(COOKIES_FILE, "w", encoding="utf-8") as fh:
        fh.write(raw)
    logger.info("cookies.txt criado a partir da variável de ambiente.")

bootstrap_cookies_from_env()

# In-memory progress tracker
progress_db: Dict[str, Dict[str, Any]] = {}

def check_ffmpeg():
    return shutil.which("ffmpeg") is not None

def normalize_instagram_url(url: str) -> str:
    url = (url or "").strip()
    if url and not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    return url

def cookie_opts() -> Dict[str, Any]:
    if os.path.isfile(COOKIES_FILE):
        return {"cookiefile": COOKIES_FILE}
    return {}

class AnalyzeRequest(BaseModel):
    url: str

class DownloadRequest(BaseModel):
    url: str
    format: str = "mp4" # mp4 or mp3

def is_valid_instagram_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ["http", "https"]:
            return False
        if "instagram.com" not in parsed.netloc:
            return False
        return True
    except Exception:
        return False

@app.get("/api/health")
def health_check():
    return {"status": "ok", "ffmpeg_installed": check_ffmpeg()}

@app.post("/api/analyze")
def analyze(req: AnalyzeRequest):
    url = normalize_instagram_url(req.url)
    if not is_valid_instagram_url(url):
        raise HTTPException(status_code=400, detail="URL inválida do Instagram. Forneça uma URL HTTPS válida.")

    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'noplaylist': True,
        'extract_flat': False,
        **cookie_opts(),
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
            title = info.get('title') or info.get('description', '')[:50]
            if not title:
                title = f"Instagram Content {info.get('id', '')}"
                
            return {
                "id": info.get('id'),
                "title": title,
                "thumbnail": info.get('thumbnail'),
                "duration": info.get('duration'),
                "extractor": info.get('extractor')
            }
    except yt_dlp.utils.DownloadError as e:
        msg = str(e)
        low = msg.lower()
        if any(k in low for k in ("login", "auth", "private", "rate-limit", "rate limit", "wait a few minutes")):
            raise HTTPException(
                status_code=403,
                detail=("O Instagram bloqueou o acesso: post privado, login obrigatorio ou limite de "
                        "requisicoes. Tente de novo em alguns minutos. Se o post for publico, coloque um "
                        "arquivo cookies.txt na pasta do projeto para autenticar.")
            )
        raise HTTPException(status_code=400, detail=f"Falha ao analisar: {msg}")
    except Exception as e:
        logger.error(f"Erro na análise: {e}")
        raise HTTPException(status_code=500, detail=f"Erro interno do servidor durante a análise: {e}")

def make_progress_hook(download_id: str):
    def progress_hook(d):
        if d['status'] == 'downloading':
            total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
            downloaded = d.get('downloaded_bytes', 0)
            speed = d.get('speed', 0)
            eta = d.get('eta', 0)
            
            percentage = 0
            if total > 0:
                percentage = (downloaded / total) * 100
                
            progress_db[download_id] = {
                "status": "downloading",
                "percentage": percentage,
                "downloaded_bytes": downloaded,
                "total_bytes": total,
                "speed": speed,
                "eta": eta
            }
        elif d['status'] == 'finished':
            progress_db[download_id] = {
                "status": "processing",
                "percentage": 100,
                "message": "Finalizando arquivo e convertendo (se necessário)..."
            }
        elif d['status'] == 'error':
            progress_db[download_id] = {
                "status": "error",
                "message": "Falha no download"
            }
    return progress_hook

def find_downloaded_file(task_temp_dir: str) -> Optional[str]:
    """Localiza o arquivo final mesmo quando o yt-dlp muda a extensão (merge/extração)."""
    candidates = []
    for name in os.listdir(task_temp_dir):
        path = os.path.join(task_temp_dir, name)
        if not os.path.isfile(path):
            continue
        if name.endswith(('.part', '.ytdl', '.temp', '.json')):
            continue
        candidates.append(path)
    if not candidates:
        return None
    return max(candidates, key=os.path.getsize)

def friendly_download_error(msg: str) -> str:
    low = msg.lower()
    if "rate-limit" in low or "rate limit" in low or "wait a few minutes" in low:
        return ("O Instagram limitou as requisições. Aguarde alguns minutos e tente de novo. "
                "Se persistir, coloque um cookies.txt na pasta do projeto para autenticar.")
    if "login" in low or "auth" in low or "private" in low:
        return ("O Instagram exigiu login (post privado ou bloqueio de acesso). "
                "Coloque um cookies.txt na pasta do projeto para baixar este conteúdo.")
    if "ffmpeg" in low:
        return "FFmpeg não encontrado no servidor. Instale o FFmpeg para mesclar o vídeo ou converter o áudio."
    return msg

def start_download_task(download_id: str, url: str, format_type: str):
    progress_db[download_id] = {"status": "starting", "percentage": 0, "message": "Preparando download..."}

    task_temp_dir = os.path.join(TEMP_DIR, download_id)
    os.makedirs(task_temp_dir, exist_ok=True)

    outtmpl = os.path.join(task_temp_dir, '%(id)s_%(title).50s.%(ext)s')

    ydl_opts = {
        'outtmpl': outtmpl,
        'progress_hooks': [make_progress_hook(download_id)],
        'noplaylist': True,
        'quiet': True,
        'no_warnings': True,
        'restrictfilenames': True,
        'clean_infojson': True,
        'retries': 3,
        'fragment_retries': 3,
        **cookie_opts(),
    }

    has_ffmpeg = check_ffmpeg()

    if format_type == "mp3":
        if not has_ffmpeg:
            progress_db[download_id] = {
                "status": "error",
                "message": "FFmpeg não encontrado no servidor. Sem ele não é possível extrair MP3."
            }
            shutil.rmtree(task_temp_dir, ignore_errors=True)
            return
        ydl_opts['format'] = 'bestaudio/best'
        ydl_opts['postprocessors'] = [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }]
    else:
        if has_ffmpeg:
            # Instagram entrega vídeo e áudio separados (DASH); o FFmpeg faz o merge.
            ydl_opts['format'] = (
                'bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best[ext=mp4]/best'
            )
            ydl_opts['merge_output_format'] = 'mp4'
        else:
            # Sem FFmpeg só é possível baixar um arquivo progressivo já pronto.
            ydl_opts['format'] = 'best[ext=mp4]/best'

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)

            filepath = None
            for downloaded in info.get('requested_downloads') or []:
                candidate = downloaded.get('filepath')
                if candidate and os.path.isfile(candidate):
                    filepath = candidate
                    break

            if not filepath:
                filepath = ydl.prepare_filename(info)
                if format_type == "mp3":
                    filepath = os.path.splitext(filepath)[0] + '.mp3'
                else:
                    base_path = os.path.splitext(filepath)[0]
                    for ext in ('.mp4', '.mkv', '.webm', '.mov'):
                        if os.path.exists(base_path + ext):
                            filepath = base_path + ext
                            break

            if not filepath or not os.path.isfile(filepath):
                filepath = find_downloaded_file(task_temp_dir)

            if not filepath:
                raise Exception(
                    "O download terminou mas o arquivo não foi encontrado. "
                    "Verifique se o FFmpeg está instalado no servidor."
                )

            filename = os.path.basename(filepath)
            final_path = os.path.join(DOWNLOADS_DIR, filename)
            if os.path.exists(final_path):
                # Não sobrescreve um download anterior com o mesmo nome
                root, ext = os.path.splitext(filename)
                filename = f"{root}_{download_id[:8]}{ext}"
                final_path = os.path.join(DOWNLOADS_DIR, filename)

            shutil.move(filepath, final_path)

            progress_db[download_id] = {
                "status": "completed",
                "percentage": 100,
                "filename": filename
            }

    except yt_dlp.utils.DownloadError as e:
        logger.error(f"Erro na tarefa de download: {e}")
        progress_db[download_id] = {
            "status": "error",
            "message": friendly_download_error(str(e))
        }
    except Exception as e:
        logger.error(f"Erro na tarefa de download: {e}")
        progress_db[download_id] = {
            "status": "error",
            "message": str(e)
        }
    finally:
        if os.path.exists(task_temp_dir):
            shutil.rmtree(task_temp_dir, ignore_errors=True)

@app.post("/api/download")
def download(req: DownloadRequest, background_tasks: BackgroundTasks):
    url = normalize_instagram_url(req.url)
    if not is_valid_instagram_url(url):
        raise HTTPException(status_code=400, detail="URL inválida do Instagram")

    if req.format not in ("mp4", "mp3"):
        raise HTTPException(status_code=400, detail="Formato inválido. Use mp4 ou mp3.")

    download_id = str(uuid.uuid4())
    background_tasks.add_task(start_download_task, download_id, url, req.format)
    return {"download_id": download_id}

@app.get("/api/progress/{download_id}")
def get_progress(download_id: str):
    data = progress_db.get(download_id)
    if not data:
        raise HTTPException(status_code=404, detail="ID de download não encontrado")
    return data

@app.get("/api/file/{filename}")
def get_file(filename: str):
    safe_filename = os.path.basename(filename)
    filepath = os.path.join(DOWNLOADS_DIR, safe_filename)
    
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Arquivo não encontrado")
        
    return FileResponse(filepath, filename=safe_filename)

@app.delete("/api/file/{filename}")
def delete_file(filename: str):
    safe_filename = os.path.basename(filename)
    filepath = os.path.join(DOWNLOADS_DIR, safe_filename)
    
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Arquivo não encontrado")
        
    try:
        os.remove(filepath)
        return {"status": "success", "message": "Arquivo excluído"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/history")
def get_history():
    files = []
    for f in os.listdir(DOWNLOADS_DIR):
        if f.startswith('.'):
            continue
        filepath = os.path.join(DOWNLOADS_DIR, f)
        if os.path.isfile(filepath):
            files.append({
                "filename": f,
                "size": os.path.getsize(filepath),
                "created_at": os.path.getctime(filepath)
            })
    files.sort(key=lambda x: x["created_at"], reverse=True)
    return {"history": files}

# Mount static files at root
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")

if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
