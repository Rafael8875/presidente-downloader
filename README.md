# Presidente Downloader

Uma aplicação web completa e profissional para baixar vídeos e áudios do Instagram em alta qualidade, usando Python (FastAPI), yt-dlp e FFmpeg.

## Recursos
- Análise de URL do Instagram com exibição de thumbnail, título e duração.
- Download na melhor qualidade disponível (MP4) e extração de áudio (MP3).
- Interface moderna, responsiva, tema escuro com efeitos neon verde/azul.
- Acompanhamento de progresso em tempo real (porcentagem, velocidade, ETA).
- Histórico de arquivos baixados com opção de abrir ou excluir.
- Tratamento rigoroso de segurança e erros de autenticação (não tenta burlar proteções do Instagram).
- Separação de diretórios para arquivos temporários (`temp/`) e finais (`downloads/`).

## Como rodar (Windows)

1. Certifique-se de que o **Python 3.12** e o **FFmpeg** estão instalados e configurados no PATH do Windows.
2. Execute o arquivo `start.bat`.
3. O script criará o ambiente virtual automaticamente, instalará as dependências e abrirá o navegador na página da aplicação.

## Tecnologias
- **Backend:** FastAPI, yt-dlp, uvicorn.
- **Frontend:** HTML5, CSS3, JavaScript Vanilla.
- **Outros:** FFmpeg (necessário no sistema operacional).
