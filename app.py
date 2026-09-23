import os
import re
import uuid
import asyncio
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

# In-memory progress tracker
progress_db: Dict[str, Dict[str, Any]] = {}

def check_ffmpeg():
    return shutil.which("ffmpeg") is not None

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
    if not is_valid_instagram_url(req.url):
        raise HTTPException(status_code=400, detail="URL inválida do Instagram. Forneça uma URL HTTPS válida.")
        
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'cookiefile': None, # Não implementar bypass de autenticação
        'extract_flat': False
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(req.url, download=False)
            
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
        if "login" in msg.lower() or "auth" in msg.lower() or "private" in msg.lower():
            raise HTTPException(status_code=403, detail="O Instagram bloqueou o acesso, exige autenticação ou a conta é privada.")
        raise HTTPException(status_code=400, detail=f"Falha ao analisar: {msg}")
    except Exception as e:
        logger.error(f"Erro na análise: {e}")
        raise HTTPException(status_code=500, detail="Erro interno do servidor durante a análise")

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

def start_download_task(download_id: str, url: str, format_type: str):
    progress_db[download_id] = {"status": "starting", "percentage": 0}
    
    task_temp_dir = os.path.join(TEMP_DIR, download_id)
    os.makedirs(task_temp_dir, exist_ok=True)
    
    outtmpl = os.path.join(task_temp_dir, '%(id)s_%(title).50s.%(ext)s')
    
    ydl_opts = {
        'outtmpl': outtmpl,
        'progress_hooks': [make_progress_hook(download_id)],
        'noplaylist': True,
        'quiet': True,
        'restrictfilenames': True,
        'clean_infojson': True,
    }
    
    if format_type == "mp3":
        ydl_opts['format'] = 'bestaudio/best'
        ydl_opts['postprocessors'] = [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }]
    else:
        ydl_opts['format'] = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best'
        ydl_opts['merge_output_format'] = 'mp4'

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            
            filepath = ydl.prepare_filename(info)
            if format_type == "mp3":
                filepath = os.path.splitext(filepath)[0] + '.mp3'
            elif format_type == "mp4":
                # yt-dlp might change the extension during merge
                base_path = os.path.splitext(filepath)[0]
                if os.path.exists(base_path + ".mp4"):
                    filepath = base_path + ".mp4"
            
            if os.path.exists(filepath):
                filename = os.path.basename(filepath)
                final_path = os.path.join(DOWNLOADS_DIR, filename)
                shutil.move(filepath, final_path)
                
                progress_db[download_id] = {
                    "status": "completed",
                    "percentage": 100,
                    "filename": filename
                }
            else:
                raise Exception("Arquivo baixado não encontrado (verifique se o FFmpeg está instalado).")
                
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
    if not is_valid_instagram_url(req.url):
        raise HTTPException(status_code=400, detail="URL inválida do Instagram")
        
    download_id = str(uuid.uuid4())
    background_tasks.add_task(start_download_task, download_id, req.url, req.format)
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
