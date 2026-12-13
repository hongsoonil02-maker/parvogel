import React, { Suspense, lazy, useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useNavigate, useLocation } from 'react-router-dom';
import { HelmetProvider } from 'react-helmet-async';
import Landing from './pages/Landing';
import { installGlobalKakaoLinkTracker, GA4_MEASUREMENT_ID } from './utils/kakaoPixel';
import { clarityTag } from './utils/clarity';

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

/**
 * SPA 라우트 계측 — GA4 page_view 1회 + Clarity 페이지 태그.
 * index.html에서 GA4 자동 page_view를 끔(send_page_view:false)에 따라
 * 이 컴포넌트가 페이지뷰의 유일한 발생원이다(첫 진입 + 라우트 이동 모두 1회).
 */
function AnalyticsRouteTracker() {
  const location = useLocation();

  useEffect(() => {
    const pagePath = `${location.pathname}${location.search}`;
    // Helmet이 <title>을 갱신한 뒤 보내도록 한 틱 미룸
    const timer = window.setTimeout(() => {
      try {
        if (typeof window.gtag === 'function') {
          window.gtag('event', 'page_view', {
            send_to: GA4_MEASUREMENT_ID,
            page_path: pagePath,
            page_location: window.location.href,
            page_title: document.title,
          });
        }
      } catch (_e) {
        /* ignore */
      }
    }, 0);

    // Clarity는 page 태그가 없으면 블로그 글별 히트맵이 첫 진입 URL로 뭉친다.
    clarityTag('page', pagePath);

    return () => window.clearTimeout(timer);
  }, [location.pathname, location.search]);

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
        <AnalyticsRouteTracker />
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
