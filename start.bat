@echo off
setlocal

echo ===================================================
echo             INICIANDO PRESIDENTE DOWNLOADER
echo ===================================================

cd /d "%~dp0"

IF NOT EXIST ".venv" (
    echo [INFO] Criando ambiente virtual...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERRO] Falha ao criar ambiente virtual. Certifique-se de que o Python 3.12 esta instalado.
        pause
        exit /b 1
    )
)

echo [INFO] Ativando ambiente virtual...
call .venv\Scripts\activate.bat

echo [INFO] Instalando dependencias (pode demorar na primeira vez)...
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERRO] Falha ao instalar dependencias.
    pause
    exit /b 1
)

echo [INFO] Verificando FFmpeg...
ffmpeg -version >nul 2>&1
if errorlevel 1 (
    echo [AVISO] FFmpeg nao encontrado no PATH do sistema. Arquivos mp3 e mesclagem de video/audio podem falhar.
) else (
    echo [INFO] FFmpeg encontrado!
)

echo [INFO] Iniciando o servidor FastAPI...
start "" http://localhost:8000

python -m uvicorn app:app --host 0.0.0.0 --port 8000 --reload
if errorlevel 1 (
    echo [ERRO] Falha ao iniciar o servidor.
    pause
    exit /b 1
)

endlocal
