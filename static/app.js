let currentUrl = '';
let checkProgressInterval = null;

document.addEventListener('DOMContentLoaded', () => {
    loadHistory();
});

function showToast(message, type = 'success') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.innerHTML = `
        <i class="fa-solid ${type === 'success' ? 'fa-check-circle' : 'fa-circle-exclamation'}"></i>
        <span>${message}</span>
    `;
    container.appendChild(toast);
    
    setTimeout(() => {
        if (container.contains(toast)) {
            container.removeChild(toast);
        }
    }, 3300);
}

function formatBytes(bytes, decimals = 2) {
    if (!+bytes) return '0 Bytes';
    const k = 1024;
    const dm = decimals < 0 ? 0 : decimals;
    const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${parseFloat((bytes / Math.pow(k, i)).toFixed(dm))} ${sizes[i]}`;
}

function formatTime(seconds) {
    if (!seconds) return '00:00';
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = Math.floor(seconds % 60);
    if (h > 0) return `${h.toString().padStart(2, '0')}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
    return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
}

async function analyzeUrl() {
    const urlInput = document.getElementById('url-input').value.trim();
    if (!urlInput) {
        showToast('Por favor, insira uma URL do Instagram', 'error');
        return;
    }

    currentUrl = urlInput;
    
    document.getElementById('result-area').classList.add('hidden');
    document.getElementById('progress-area').classList.add('hidden');
    document.getElementById('loading-area').classList.remove('hidden');
    
    try {
        const response = await fetch('/api/analyze', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url: currentUrl })
        });
        
        const data = await response.json();
        
        if (!response.ok) {
            throw new Error(data.detail || 'Erro ao analisar a URL');
        }
        
        if (data.thumbnail) {
            document.getElementById('result-thumb').src = data.thumbnail;
        } else {
            document.getElementById('result-thumb').src = 'https://via.placeholder.com/300x300?text=Sem+Imagem';
        }
        
        document.getElementById('result-title').textContent = data.title;
        document.getElementById('result-duration').innerHTML = `<i class="fa-regular fa-clock"></i> <span>${formatTime(data.duration)}</span>`;
        
        document.getElementById('loading-area').classList.add('hidden');
        document.getElementById('result-area').classList.remove('hidden');
        
    } catch (error) {
        document.getElementById('loading-area').classList.add('hidden');
        showToast(error.message, 'error');
    }
}

async function startDownload(format) {
    document.getElementById('result-area').classList.add('hidden');
    document.getElementById('progress-area').classList.remove('hidden');
    
    document.getElementById('progress-bar').style.width = '0%';
    document.getElementById('progress-percentage').textContent = '0%';
    document.getElementById('progress-speed').textContent = '0 MB/s';
    document.getElementById('progress-size').textContent = '0 MB';
    document.getElementById('progress-eta').textContent = 'ETA: --';
    document.getElementById('progress-status-text').textContent = 'Iniciando...';
    document.getElementById('progress-bar').style.backgroundColor = 'var(--primary)';
    document.getElementById('download-link').classList.add('hidden');
    
    try {
        const response = await fetch('/api/download', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url: currentUrl, format: format })
        });
        
        const data = await response.json();
        
        if (!response.ok) {
            throw new Error(data.detail || 'Erro ao iniciar download');
        }
        
        if (checkProgressInterval) clearInterval(checkProgressInterval);
        checkProgressInterval = setInterval(() => checkProgress(data.download_id), 1000);
        
    } catch (error) {
        document.getElementById('progress-area').classList.add('hidden');
        showToast(error.message, 'error');
    }
}

async function checkProgress(downloadId) {
    try {
        const response = await fetch(`/api/progress/${downloadId}`);
        if (!response.ok) return;
        
        const data = await response.json();
        
        if (data.status === 'downloading') {
            const perc = data.percentage.toFixed(1);
            document.getElementById('progress-bar').style.width = `${perc}%`;
            document.getElementById('progress-percentage').textContent = `${perc}%`;
            
            document.getElementById('progress-speed').textContent = `${formatBytes(data.speed)}/s`;
            
            if (data.total_bytes) {
                document.getElementById('progress-size').textContent = `${formatBytes(data.downloaded_bytes)} / ${formatBytes(data.total_bytes)}`;
            } else {
                document.getElementById('progress-size').textContent = `${formatBytes(data.downloaded_bytes)}`;
            }
            
            document.getElementById('progress-eta').textContent = `ETA: ${formatTime(data.eta)}`;
            document.getElementById('progress-status-text').textContent = 'Baixando arquivo...';
            
        } else if (data.status === 'processing') {
            document.getElementById('progress-bar').style.width = `100%`;
            document.getElementById('progress-percentage').textContent = `100%`;
            document.getElementById('progress-status-text').textContent = data.message || 'Processando arquivo...';
        } else if (data.status === 'completed') {
            clearInterval(checkProgressInterval);
            document.getElementById('progress-bar').style.width = `100%`;
            document.getElementById('progress-percentage').textContent = `100%`;
            document.getElementById('progress-status-text').textContent = 'Concluído!';
            showToast('Download concluído com sucesso!');

            if (data.filename) {
                const link = document.getElementById('download-link');
                link.href = `/api/file/${encodeURIComponent(data.filename)}`;
                link.classList.remove('hidden');
            }

            document.getElementById('url-input').value = '';
            loadHistory();
            
        } else if (data.status === 'error') {
            clearInterval(checkProgressInterval);
            document.getElementById('progress-status-text').textContent = 'Erro: ' + (data.message || 'Falha no download');
            document.getElementById('progress-bar').style.backgroundColor = 'var(--danger)';
            showToast(data.message || 'Erro no download', 'error');
            
            setTimeout(() => {
                document.getElementById('progress-area').classList.add('hidden');
            }, 5000);
        }
        
    } catch (error) {
        console.error('Error checking progress:', error);
    }
}

async function loadHistory() {
    try {
        const response = await fetch('/api/history');
        const data = await response.json();
        
        const historyList = document.getElementById('history-list');
        historyList.innerHTML = '';
        
        if (data.history.length === 0) {
            historyList.innerHTML = '<p style="color: var(--text-muted); text-align: center;">Nenhum download recente.</p>';
            return;
        }
        
        data.history.forEach(item => {
            const date = new Date(item.created_at * 1000).toLocaleString('pt-BR');
            const size = formatBytes(item.size);
            
            const div = document.createElement('div');
            div.className = 'history-item';
            div.innerHTML = `
                <div class="history-info">
                    <span class="history-name">${item.filename}</span>
                    <span class="history-meta">${size} • ${date}</span>
                </div>
                <div class="history-actions">
                    <a href="/api/file/${encodeURIComponent(item.filename)}" target="_blank" download>
                        <i class="fa-solid fa-folder-open"></i> Abrir
                    </a>
                    <button class="btn-danger" onclick="deleteFile('${item.filename}')" title="Excluir">
                        <i class="fa-solid fa-trash"></i>
                    </button>
                </div>
            `;
            historyList.appendChild(div);
        });
        
    } catch (error) {
        console.error('Erro ao carregar histórico:', error);
    }
}

async function deleteFile(filename) {
    if (!confirm(`Deseja realmente excluir ${filename}?`)) return;
    
    try {
        const response = await fetch(`/api/file/${encodeURIComponent(filename)}`, {
            method: 'DELETE'
        });
        
        if (response.ok) {
            showToast('Arquivo excluído com sucesso');
            loadHistory();
        } else {
            const data = await response.json();
            throw new Error(data.detail || 'Erro ao excluir arquivo');
        }
    } catch (error) {
        showToast(error.message, 'error');
    }
}
