import React, { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { getStoreUrl, isNaverStorePaused } from '../config/storeLinks';
import { trackCTAClick } from '../utils/kakaoPixel';

/**
 * 모바일·데스크톱 하단 고정 CTA 바.
 * - onOpenOrder: 직영 주문/상담 모달을 여는 함수 (Landing.jsx에서 전달).
 * - 모바일에서도 쿠팡·G마켓·톡스토어 3대 마켓에 한 번에 닿을 수 있게 5칸(주문·쿠팡·G마켓·톡스토어·상담)으로 배치.
 * - 모바일(<768px)에서는 히어로(첫 화면)에 이미 구매 CTA 3곳과 카톡 상담이 있으므로,
 *   스크롤이 히어로를 완전히 지나간 뒤에만 하단 고정바를 노출한다(첫 화면 버튼 중복·본문 가림 방지).
 *   데스크톱은 항상 노출한다.
 * - 마켓 링크 클릭 계측은 전역 트래커(installGlobalKakaoLinkTracker → select_item + outbound_market_click)가
 *   이미 잡으므로 여기서 outbound 이벤트를 한 번 더 보내지 않는다(2중 집계 방지).
 */
export default function StickyBottomCTA({ onOpenOrder }) {
  const { t } = useTranslation();
  const naverPaused = isNaverStorePaused();

  const [isMobile, setIsMobile] = useState(() => (
    typeof window !== 'undefined' && window.matchMedia('(max-width: 767px)').matches
  ));
  const [pastHero, setPastHero] = useState(() => {
    if (typeof window === 'undefined') return false;
    if (!window.matchMedia('(max-width: 767px)').matches) return true;
    return window.scrollY > 0;
  });

  useEffect(() => {
    const mq = window.matchMedia('(max-width: 767px)');
    const syncMobile = () => setIsMobile(mq.matches);
    syncMobile();
    if (mq.addEventListener) mq.addEventListener('change', syncMobile);
    else mq.addListener(syncMobile);
    return () => {
      if (mq.removeEventListener) mq.removeEventListener('change', syncMobile);
      else mq.removeListener(syncMobile);
    };
  }, []);

  useEffect(() => {
    if (!isMobile) {
      setPastHero(true);
      return undefined;
    }
    const check = () => {
      const hero = document.getElementById('hero');
      if (!hero) {
        setPastHero(window.scrollY > 0);
        return;
      }
      setPastHero(hero.getBoundingClientRect().bottom <= 0);
    };
    check();
    window.addEventListener('scroll', check, { passive: true });
    window.addEventListener('resize', check);
    return () => {
      window.removeEventListener('scroll', check);
      window.removeEventListener('resize', check);
    };
  }, [isMobile]);

  const handleOpenOrder = () => {
    if (typeof onOpenOrder === 'function') onOpenOrder();
    trackCTAClick('sticky_order_open', '직영 주문·상담', 'sticky_bottom', 'order_modal');
  };

  // 모바일 첫 화면(히어로)에서는 노출하지 않는다.
  if (isMobile && !pastHero) return null;

  const itemClass = 'min-w-0 min-h-[44px] md:flex-initial px-0.5 sm:px-4 py-1.5 sm:py-2 rounded-xl shadow-sm transition-all flex flex-col sm:flex-row items-center justify-center gap-0.5 sm:gap-1.5 overflow-hidden focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-1';
  const iconClass = 'shrink-0 text-xs sm:text-sm leading-none';
  const labelClass = 'max-w-full truncate text-xs sm:text-sm leading-tight font-black';

  return (
    <nav
      aria-label={t('stickyCta.navAria', '빠른 구매 및 상담 하단 메뉴')}
      data-placement="sticky_bottom"
      className="fixed bottom-0 left-0 right-0 z-40 bg-white/95 backdrop-blur-md border-t border-slate-200 shadow-[0_-4px_24px_rgba(15,23,42,0.08)] px-2 sm:px-6 py-2 pb-[calc(0.5rem+env(safe-area-inset-bottom,0px))] text-slate-900"
    >
      <div className="max-w-6xl mx-auto flex items-center justify-between gap-3">
        <div className="hidden md:flex items-center gap-3">
          <div className="w-10 h-10 rounded-2xl bg-sky-100 text-primary-700 flex items-center justify-center font-black text-lg border border-sky-200" aria-hidden="true">
            🐾
          </div>
          <div>
            <div className="font-extrabold text-slate-900 text-sm">
              {t('stickyCta.title', '파보겔 100ml (18,000원) — 우리 아이 1초 펌프 응급 장 케어')}
            </div>
            <div className="text-xs text-primary-700 font-semibold">
              {t('stickyCta.sub', '수의사 자문 · 체내 흡수 0% 고순도 나노 몬모릴로나이트 · 실온 18개월 보관')}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-5 md:flex items-center gap-1 sm:gap-2 w-full md:w-auto">
          <button
            type="button"
            onClick={handleOpenOrder}
            aria-label={t('stickyCta.orderAria', '직영 주문·상담 신청서 열기')}
            className={`${itemClass} bg-primary-800 hover:bg-primary-900 text-white focus-visible:ring-primary-900`}
          >
            <span className={iconClass} aria-hidden="true">📝</span>
            <span className={labelClass}>{t('stickyCta.orderShort', '주문')}</span>
          </button>

          <a
            href={getStoreUrl('coupang')}
            target="_blank"
            rel="noopener noreferrer"
            referrerPolicy="no-referrer-when-downgrade"
            data-product-id="parvogel-100ml"
            aria-label={t('stores.coupangAria', '쿠팡 로켓배송 구매 페이지로 이동 (새 창)')}
            className={`${itemClass} bg-slate-900 hover:bg-slate-800 text-white focus-visible:ring-slate-900`}
          >
            <span className={iconClass} aria-hidden="true">🚀</span>
            <span className={labelClass}>{t('stickyCta.coupangShort', '쿠팡')}</span>
          </a>

          {naverPaused ? (
            <a
              href={getStoreUrl('gmarket')}
              target="_blank"
              rel="noopener noreferrer"
              referrerPolicy="no-referrer-when-downgrade"
              data-product-id="parvogel-100ml"
              aria-label={t('stores.gmarketAria', 'G마켓 공식몰 구매 페이지로 이동 (새 창)')}
              className={`${itemClass} bg-[#028A3D] hover:bg-[#027734] text-white focus-visible:ring-emerald-700`}
            >
              <span className={iconClass} aria-hidden="true">🛒</span>
              <span className={labelClass}>{t('stickyCta.gmarketShort', 'G마켓')}</span>
            </a>
          ) : (
            <a
              href={getStoreUrl('naver')}
              target="_blank"
              rel="noopener noreferrer"
              referrerPolicy="no-referrer-when-downgrade"
              data-product-id="parvogel-100ml"
              aria-label={t('stores.naverAria', '네이버 스마트스토어 구매 페이지로 이동 (새 창)')}
              className={`${itemClass} bg-[#028A3D] hover:bg-[#027734] text-white focus-visible:ring-emerald-700`}
            >
              <span className={iconClass} aria-hidden="true">🛍️</span>
              <span className={labelClass}>{t('stickyCta.naverShort', '네이버')}</span>
            </a>
          )}

          <a
            href={getStoreUrl('kakaoStore')}
            target="_blank"
            rel="noopener noreferrer"
            referrerPolicy="no-referrer-when-downgrade"
            data-product-id="parvogel-100ml"
            aria-label={t('stores.kakaoAria', '톡스토어 구매 페이지로 이동 (새 창)')}
            className={`${itemClass} bg-[#FEE500] hover:bg-[#FDD800] text-[#191919] border border-amber-300 focus-visible:ring-amber-500`}
          >
            <span className={iconClass} aria-hidden="true">🟡</span>
            <span className={labelClass}>{t('stickyCta.kakaoShort', '톡스토어')}</span>
          </a>

          <a
            href="https://pf.kakao.com/_rqxnJX/chat"
            target="_blank"
            rel="noopener noreferrer"
            aria-label={t('stickyCta.chatAria', '카카오톡 1:1 맞춤 상담 (새 창)')}
            className={`${itemClass} bg-slate-100 hover:bg-slate-200 text-slate-900 border border-slate-300 focus-visible:ring-slate-500`}
          >
            <span className={iconClass} aria-hidden="true">💬</span>
            <span className={labelClass}>{t('stickyCta.chatShort', '상담')}</span>
          </a>
        </div>
      </div>
    </nav>
  );
}
