import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import './i18n'
import './index.css'
import { saveUtmFromUrl } from './utils/utmManager'

// 새 배포 직후 구버전 탭에서 동적 import 청크(404) 실패 시 1회 자동 새로고침 복구 (15초 쿨다운으로 무한 루프 방지)
const CHUNK_RELOAD_KEY = 'parvogel_chunk_reload_ts';
const CHUNK_RELOAD_COOLDOWN_MS = 15000;

window.addEventListener('vite:preloadError', (event) => {
    if (typeof navigator !== 'undefined' && navigator.onLine === false) return;
    try {
        const lastReload = Number(sessionStorage.getItem(CHUNK_RELOAD_KEY) || 0);
        if (Date.now() - lastReload < CHUNK_RELOAD_COOLDOWN_MS) return;
        sessionStorage.setItem(CHUNK_RELOAD_KEY, String(Date.now()));
        event.preventDefault();
        window.location.reload();
    } catch (_e) {
        /* ignore */
    }
});

// 앱 시작 시 UTM 파라미터 즉시 저장
saveUtmFromUrl();

ReactDOM.createRoot(document.getElementById('root')).render(
    <React.StrictMode>
        <App />
    </React.StrictMode>,
)
