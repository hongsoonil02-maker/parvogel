// 검색 노출용 메타 문구 단일 출처.
// - src/components/SEO.jsx (브라우저 렌더링·Helmet)
// - scripts/prerender_blogs.js (빌드 시 정적 프리렌더 HTML)
// 두 곳이 같은 제목·설명을 쓰도록 여기서만 정의한다.
// (정적 HTML과 JS 렌더링 후 DOM의 title/description이 달라지면 네이버가 색인 갱신을 보류할 수 있음)

export const BRAND_NAME = '파보겔(Parvogel)';
export const BRAND_TITLE_SUFFIX = BRAND_NAME;

// 홈('/') — index.html의 정적 <title>·<meta name="description">과 동일한 값
export const HOME_TITLE =
    '파보겔(Parvogel) 공식몰 — 강아지·고양이 급성설사·파보장염 1초 펌프 보조사료 | 한국아그로';
export const HOME_DESCRIPTION =
    '파보겔(Parvogel) 공식 온라인 스토어. 강아지·고양이·앵무새(반려조) 급성 묽은 변·구토·혈변·파보장염 증상 시 1초 펌프로 장 점막을 즉각 코팅하고 장내 유해 독소를 물리적으로 흡착 배출하는 특허 복합 포뮬러 보조사료. 쿠팡 로켓배송 · 톡스토어 · G마켓 공식 판매.';
export const HOME_KEYWORDS =
    '강아지설사, 강아지묽은변, 강아지장케어, 강아지파보장염, 새끼강아지설사, 강아지물설사, 강아지혈변, 강아지구토설사, 강아지장염, 강아지비상약, 고양이설사, 고양이묽은변, 앵무새설사, 새설사, 소낭정체, 파보겔, parvogel, 한국아그로, 1초펌프, 쿠팡파보겔, 톡스토어파보겔, G마켓파보겔, 파보겔앱, 파보겔펫케어VIP, 펫케어앱, 반려동물급여앱';

// 블로그 목록('/blog/')
export const BLOG_LIST_TITLE = '수의학 칼럼 & 회복 사례';
export const BLOG_LIST_DESCRIPTION =
    '파보겔 학술자문단 수의사 칼럼 및 강아지·고양이·반려조 장 건강 안심 케어 사례 모음. 수의학적 원인 분석과 실전 응급 가이드.';

// 블로그 글: `${post.title} | 파보겔(Parvogel)`
export const withBrandSuffix = (title) => `${title} | ${BRAND_TITLE_SUFFIX}`;
