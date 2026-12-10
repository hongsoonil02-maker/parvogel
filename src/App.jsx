import React, { Suspense, lazy, useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useNavigate, useLocation } from 'react-router-dom';
import { HelmetProvider } from 'react-helmet-async';
import Landing from './pages/Landing';
import { installGlobalKakaoLinkTracker } from './utils/kakaoPixel';

// Lazy loading for Blog components
const BlogList = lazy(() => import('./pages/BlogList'));
const BlogPost = lazy(() => import('./pages/BlogPost'));

// GitHub Pages 404.html SPA 리다이렉트 복구 + 구 HashRouter(#/...) URL 호환 핸들러
function SpaRedirectHandler() {
  const navigate = useNavigate();
  const { pathname, hash } = useLocation();

  useEffect(() => {
    try {
      const redirect = sessionStorage.getItem('__spa_redirect');
      if (redirect) {
        sessionStorage.removeItem('__spa_redirect');
        const target = redirect.startsWith('/') ? redirect : `/${redirect}`;
        navigate(target, { replace: true });
        return;
      }
      if (window.location.hash && window.location.hash.startsWith('#/')) {
        const hashTarget = window.location.hash.slice(1);
        navigate(hashTarget, { replace: true });
      }
    } catch (_e) {
      /* ignore */
    }
  }, [navigate]);

  useEffect(() => {
    if (!hash) {
      window.scrollTo(0, 0);
    }
  }, [pathname, hash]);

  return null;
}

function App() {
  useEffect(() => {
    return installGlobalKakaoLinkTracker();
  }, []);

  return (
    <HelmetProvider>
      <BrowserRouter>
        <SpaRedirectHandler />
        <Suspense fallback={<div className="flex items-center justify-center min-h-screen bg-gray-50"><div className="w-10 h-10 border-4 border-primary-200 border-t-primary-600 rounded-full animate-spin"></div></div>}>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/blog" element={<BlogList />} />
            <Route path="/blog/:id" element={<BlogPost />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </HelmetProvider>
  );
}

export default App;
