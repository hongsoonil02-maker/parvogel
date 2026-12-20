/**
 * Kakao Pixel + GA4 + Clarity Conversion Tracking Utility for parvogel.kr
 * Tracks outbound marketplace purchase-intent clicks (Coupang, Naver SmartStore,
 * Kakao Shopping, Gmarket, Auction, 11st, Toss Shopping), Kakao Channel consultations,
 * direct consumer order form submissions, and comprehensive funnel events.
 */

import { captureInboundSource, decorateMallUrl, getPlacement, detectContentPillar, detectVersion, getCurrentUtmParams } from './attribution';
import { initClarity, clarityTag, clarityEvent } from './clarity';

export const KAKAO_PIXEL_ID = '9019188145294848683';
export const GA4_MEASUREMENT_ID = import.meta.env.VITE_GA4_MEASUREMENT_ID || 'G-TCS7K95KBC';

export const PRODUCT_UNIT_PRICES = {
    'parvogel-100ml': 18000,
    'parvogel-200ml': 30000,
    'parvogel-500ml': 60000,
};

function getUnitPrice(productId) {
    return PRODUCT_UNIT_PRICES[productId] || 18000;
}

function getPixel() {
    try {
        if (typeof window !== 'undefined' && typeof window.kakaoPixel === 'function') {
            return window.kakaoPixel(KAKAO_PIXEL_ID);
        }
    } catch {
        /* ignore */
    }
    return null;
}

/**
 * Execute a Kakao Pixel callback immediately when kp.js is ready,
 * or enqueue into window.__kakaoPixelQueue so fast clicks before SDK load are never lost.
 */
function runWithKakaoPixel(fn) {
    const px = getPixel();
    if (px) {
        try {
            fn(px);
        } catch {
            /* ignore */
        }
        return true;
    }
    if (typeof window !== 'undefined') {
        window.__kakaoPixelQueue = window.__kakaoPixelQueue || [];
        let executed = false;
        const wrapped = (loadedPx) => {
            if (executed) return;
            executed = true;
            try {
                fn(loadedPx);
            } catch {
                /* ignore */
            }
        };
        window.__kakaoPixelQueue.push(wrapped);
        setTimeout(() => {
            if (executed) return;
            const latePx = getPixel();
            if (latePx) wrapped(latePx);
        }, 350);
    }
    return false;
}

function getGA4() {
    try {
        if (typeof window !== 'undefined' && typeof window.gtag === 'function') {
            return window.gtag;
        }
    } catch {
        /* ignore */
    }
    return null;
}

function getGTM() {
    try {
        if (typeof window !== 'undefined' && typeof window.dataLayer !== 'undefined') {
            return window.dataLayer;
        }
    } catch {
        /* ignore */
    }
    return null;
}

function pushGTM(eventName, parameters = {}) {
    const gtm = getGTM();
    if (gtm) {
        try {
            gtm.push({ event: eventName, ...parameters });
        } catch {
            /* dataLayer를 사용할 수 없는 환경에서도 클릭 이동은 막지 않는다 */
        }
    }
}

export function trackKakaoViewContent(contentId = 'parvogel_golden_time') {
    runWithKakaoPixel((px) => {
        if (typeof px.viewContent === 'function') {
            px.viewContent({
                products: [
                    {
                        id: contentId,
                        name: '파보겔 100ml (ParvoGel)',
                        quantity: '1',
                        price: '18000',
                    },
                ],
            });
        }
    });
    
    // GA4 view_item (independent of Kakao Pixel availability)
    const ga4 = getGA4();
    if (ga4) {
        ga4('event', 'view_item', {
            currency: 'KRW',
            value: 18000,
            items: [{
                item_id: contentId,
                item_name: '파보겔 100ml (ParvoGel)',
                item_category: '반려동물 보조사료',
                price: 18000,
                quantity: 1,
            }]
        });
    }
}

/**
 * Outbound marketplace link click (Coupang, SmartStore, Kakao Shopping, etc.).
 *
 * ⚠️ 마켓으로 나가는 클릭은 '구매 의사 표시'일 뿐 장바구니·구매가 아니다.
 * 이 사이트에는 장바구니가 없고 마켓 결제는 카카오 픽셀이 볼 수 없으므로,
 * px.addToCart / px.participation / px.purchase 같은 카카오 픽셀 전환 신호는
 * 이 함수에서 일절 발화하지 않는다(가짜 전환이 캠페인 학습·상품 카탈로그를 오염시킴).
 * 남기는 계측: GA4 select_item + outbound_market_click, GTM dataLayer outbound_market_click, Clarity 클릭 이벤트.
 * 모든 호출은 try/catch로 감싸 추적 스크립트 미로드·차단 환경에서도 마켓 이동을 막지 않는다.
 */
export function trackKakaoMallClick(mallKey, productId = 'parvogel-100ml', placement = 'unknown', platform = 'unknown') {
    const unitPrice = getUnitPrice(productId);

    let utm = {};
    try {
        utm = getCurrentUtmParams() || {};
    } catch {
        utm = {};
    }

    // GA4: select_item(향상된 전자상거래) + outbound_market_click(마켓 이탈 핵심 지표)
    // 상품 ID는 마켓별로 쪼개지 않고 단일 상품 ID 유지
    const ga4 = getGA4();
    if (ga4) {
        try {
            ga4('event', 'select_item', {
                item_list_id: 'official_stores',
                item_list_name: '공식 입점 쇼핑몰',
                items: [{
                    item_id: productId,
                    item_name: `파보겔 (${mallKey})`,
                    item_category: '반려동물 보조사료',
                    item_variant: mallKey,
                    price: unitPrice,
                    quantity: 1,
                    index: 0,
                }]
            });
            ga4('event', 'outbound_market_click', {
                market_name: mallKey,
                product_id: productId,
                button_location: placement,
                platform,
                value: unitPrice,
                currency: 'KRW',
                ...utm,
            });
        } catch {
            /* ignore */
        }
    }
    pushGTM('outbound_market_click', {
        market_name: mallKey,
        product_id: productId,
        button_location: placement,
        platform,
        value: unitPrice,
        currency: 'KRW',
        ...utm,
    });

    // Clarity with enhanced context
    try {
        const pillar = detectContentPillar();
        const version = detectVersion();
        clarityEvent(`mall_click_${mallKey}`, {
            placement,
            productId,
            platform,
            pillar,
            version
        });
    } catch {
        /* ignore */
    }
}

export function trackKakaoChannelChat() {
    const ga4 = getGA4();
    runWithKakaoPixel((px) => {
        // 카카오 픽셀 표준 잠재고객 태그(Consulting)만 집계된다. 임의 문자열은 태그 미집계.
        if (typeof px.participation === 'function') {
            px.participation('Consulting');
        }
    });
    if (ga4) {
        ga4('event', 'contact', {
            method: 'kakao_channel',
            currency: 'KRW',
        });
    }
    clarityEvent('kakao_channel_chat');
}

export function trackKakaoFormSubmit(requestType = 'consumer', quantity = 1, productId = 'parvogel-100ml') {
    clarityEvent(`order_submit_${requestType}`);
    const ga4 = getGA4();
    const qty = Math.max(1, Number(quantity) || 1);
    const unitPrice = getUnitPrice(productId);
    const totalPrice = qty * unitPrice;
    
    const isOrder = requestType === 'consumer' || requestType === 'wholesale';
    const leadType = isOrder ? 'order_request' : 'consultation';
    const itemName = `파보겔 직영 주문 (${productId || '100ml'})`;

    // Kakao Pixel: 이 폼은 결제가 아니라 '무통장 주문/상담 접수'다.
    // 따라서 purchase 를 절대 발화하지 않고, 신청 완료(completeRegistration)와
    // 표준 잠재고객 태그(Consulting)만 남긴다.
    runWithKakaoPixel((px) => {
        if (typeof px.completeRegistration === 'function') {
            px.completeRegistration(`submit_${requestType}`);
        }
        if (typeof px.participation === 'function') {
            px.participation('Consulting');
        }
    });

    // GA4: 미결제 리드이므로 generate_lead (매출 아님)
    if (ga4) {
        ga4('event', 'generate_lead', {
            currency: 'KRW',
            value: totalPrice,
            lead_type: leadType,
            form_id: `order_form_${requestType}`,
            items: [{
                item_id: productId,
                item_name: itemName,
                item_category: '반려동물 보조사료',
                price: unitPrice,
                quantity: qty,
            }]
        });
    }

    // GTM
    pushGTM('generate_lead', {
        form_id: `order_form_${requestType}`,
        form_type: requestType,
        lead_type: leadType,
        value: totalPrice,
        currency: 'KRW',
        success: true,
    });

    // Clarity: 주문/상담 퍼널의 마지막 단계
    clarityEvent(`order_complete_${requestType}`);
}

// New funnel tracking functions
export function trackVideoPlay(videoId, videoTitle, progress = 0) {
    const ga4 = getGA4();
    if (ga4) {
        ga4('event', 'video_play', {
            video_id: videoId,
            video_title: videoTitle,
            video_progress: progress,
        });
    }
    pushGTM('video_play', { video_id: videoId, video_title: videoTitle, video_progress: progress });
    clarityEvent('video_play', { videoId, videoTitle, progress });
}

export function trackVideoProgress(videoId, videoTitle, progressPercent) {
    const ga4 = getGA4();
    if (ga4) {
        ga4('event', 'video_progress', {
            video_id: videoId,
            video_title: videoTitle,
            video_percent: progressPercent,
        });
    }
    pushGTM('video_progress', { video_id: videoId, video_title: videoTitle, video_percent: progressPercent });
    if (progressPercent >= 25) clarityEvent('video_25', { videoId });
    if (progressPercent >= 50) clarityEvent('video_50', { videoId });
    if (progressPercent >= 75) clarityEvent('video_75', { videoId });
    if (progressPercent >= 100) clarityEvent('video_complete', { videoId });
}

export function trackCTAClick(ctaId, ctaLabel, ctaLocation, destination) {
    const ga4 = getGA4();
    if (ga4) {
        ga4('event', 'cta_click', {
            cta_id: ctaId,
            cta_label: ctaLabel,
            cta_location: ctaLocation,
            destination: destination,
        });
    }
    pushGTM('cta_click', { cta_id: ctaId, cta_label: ctaLabel, cta_location: ctaLocation, destination: destination });
    clarityEvent('cta_click', { ctaId, ctaLabel, ctaLocation, destination });
}

export function trackScrollDepth(percent) {
    const ga4 = getGA4();
    if (ga4) {
        ga4('event', 'scroll', {
            percent_scrolled: percent,
        });
    }
    pushGTM('scroll', { percent_scrolled: percent });
    if (percent >= 25) clarityEvent('scroll_25');
    if (percent >= 50) clarityEvent('scroll_50');
    if (percent >= 75) clarityEvent('scroll_75');
    if (percent >= 100) clarityEvent('scroll_100');
}

export function trackFormStart(formId, formType) {
    const ga4 = getGA4();
    if (ga4) {
        ga4('event', 'form_start', {
            form_id: formId,
            form_type: formType,
        });
    }
    pushGTM('form_start', { form_id: formId, form_type: formType });
    clarityEvent('form_start', { formId, formType });
}

export function trackFormFieldFocus(formId, fieldName) {
    pushGTM('form_field_focus', { form_id: formId, field_name: fieldName });
    clarityEvent('form_field_focus', { formId, fieldName });
}

export function trackFormError(formId, fieldName, errorType) {
    const ga4 = getGA4();
    if (ga4) {
        ga4('event', 'form_error', {
            form_id: formId,
            field_name: fieldName,
            error_type: errorType,
        });
    }
    pushGTM('form_error', { form_id: formId, field_name: fieldName, error_type: errorType });
    clarityEvent('form_error', { formId, fieldName, errorType });
}

export function trackSearch(query, resultsCount) {
    const ga4 = getGA4();
    if (ga4) {
        ga4('event', 'search', {
            search_term: query,
            results_count: resultsCount,
        });
    }
    clarityEvent('search', { query, resultsCount });
}

export function trackBlogRead(postId, postTitle, readTime) {
    const ga4 = getGA4();
    if (ga4) {
        ga4('event', 'blog_read', {
            post_id: postId,
            post_title: postTitle,
            engagement_time_msec: readTime,
        });
    }
    clarityEvent('blog_read', { postId, postTitle, readTime });
}

export function trackShare(platform, contentId, contentType) {
    const ga4 = getGA4();
    if (ga4) {
        ga4('event', 'share', {
            method: platform,
            content_id: contentId,
            content_type: contentType,
        });
    }
    clarityEvent('share', { platform, contentId, contentType });
}

const MALL_MATCHERS = [
    { match: 'coupang.com', key: 'coupang', platform: 'coupang' },
    { match: 'smartstore.naver.com', key: 'smartstore', platform: 'naver_blog' },
    { match: 'store.kakao.com', key: 'kakao_store', platform: 'kakao_channel' },
    { match: 'gmarket.co.kr', key: 'gmarket', platform: 'gmarket' },
    { match: 'auction.co.kr', key: 'auction', platform: 'auction' },
    { match: '11st.co.kr', key: '11st', platform: '11st' },
    { match: 'toss.shopping', key: 'toss', platform: 'toss' },
];

function matchMall(href) {
    const lower = (href || '').toLowerCase();
    for (const { match, key, platform } of MALL_MATCHERS) {
        if (lower.includes(match)) return { key, platform };
    }
    return null;
}

/**
 * 외부몰 <a> 태그의 href에 추적 파라미터 부여 (이미 부여된 경우 그대로 반환).
 * 클릭/가운데클릭/길게누르기/우클릭 직전에 실행되어
 * 새 탭 열기, 링크 복사 등 모든 이동 경로에 파라미터가 포함됩니다.
 */
function decorateAnchor(anchor) {
    const href = anchor.getAttribute('href') || '';
    const matchResult = matchMall(href);
    if (!matchResult) return null;
    
    const { key: mallKey, platform: detectedPlatform } = matchResult;
    const platform = detectedPlatform || 'unknown';
    
    const decorated = decorateMallUrl(href, mallKey, getPlacement(anchor), platform);
    if (decorated !== href) anchor.setAttribute('href', decorated);
    return mallKey;
}

export function installGlobalKakaoLinkTracker() {
    if (typeof document === 'undefined') return () => {};

    const inbound = captureInboundSource();
    initClarity();
    clarityTag('traffic_source', inbound.source);
    clarityTag('traffic_campaign', inbound.campaign);
    if (inbound.content) clarityTag('traffic_content', inbound.content);

    const handlePreNavigate = (e) => {
        const anchor = e.target?.closest?.('a[href]');
        if (anchor) {
            const matchResult = matchMall(anchor.getAttribute('href') || '');
            if (matchResult) {
                decorateAnchor(anchor);
            }
        }
    };

    const handleClick = (e) => {
        const anchor = e.target?.closest?.('a[href]');
        if (!anchor) return;
        const href = anchor.getAttribute('href') || '';
        if (!href || href.startsWith('#')) return;

        const matchResult = matchMall(href);
        if (matchResult) {
            // 같은 클릭 이벤트가 중복 발화되지 않도록 이벤트 단위 가드
            if (e.__pvOutboundTracked) return;
            e.__pvOutboundTracked = true;
            const { key: mallKey, platform } = matchResult;
            const productId = anchor.getAttribute('data-product-id') || 'parvogel-100ml';
            const placement = getPlacement(anchor);
            try {
                trackKakaoMallClick(mallKey, productId, placement, platform);
            } catch {
                /* 추적 실패가 마켓 이동을 막지 않게 한다 */
            }
            return;
        }
        
        // 카카오 채널 채팅 링크 별도 처리
        if (href.toLowerCase().includes('pf.kakao.com')) {
            trackKakaoChannelChat();
        }
    };

    const preEvents = ['pointerdown', 'touchstart', 'contextmenu', 'auxclick', 'focusin'];
    preEvents.forEach((type) => document.addEventListener(type, handlePreNavigate, { capture: true, passive: true }));
    document.addEventListener('click', handleClick, { capture: true });
    return () => {
        preEvents.forEach((type) => document.removeEventListener(type, handlePreNavigate, { capture: true }));
        document.removeEventListener('click', handleClick, { capture: true });
    };
}
