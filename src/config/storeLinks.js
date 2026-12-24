// 온라인 판매 채널 링크
// ⚠️ 상품 페이지 주소가 바뀌면 아래 productUrl만 교체하면 전체 사이트에 반영됩니다.
// ⏸️ 네이버 스마트스토어 휴지 일정
//    기존 스토어(smartstore.naver.com/petschury)는 2026-12-14 00:00 KST에 폐쇄됐고,
//    2027-01-15 새 이름으로 재오픈 예정입니다.
//    새 스토어 주소가 확인되기 전까지는 링크를 비워 두고, 재오픈 주소가 확정되면
//    naver.productUrl을 채운 뒤 NAVER_PAUSE_START_KST = null 로 변경하세요.
export const NAVER_PAUSE_START_KST = '2026-12-14T00:00:00+09:00';
export const isNaverStorePaused = () =>
    Boolean(NAVER_PAUSE_START_KST) && Date.now() >= Date.parse(NAVER_PAUSE_START_KST);

export const STORE_LINKS = {
    coupang: {
        id: 'coupang',
        productUrl: 'https://www.coupang.com/vp/products/9690739565?itemId=28983118193&vendorItemId=95912261090',
        fallbackUrl: 'https://www.coupang.com',
    },
    naver: {
        id: 'smartstore',
        // 구 petschury 스토어 URL은 폐기됨 — 2027-01-15 새 스토어 재오픈 시 새 주소를 입력
        productUrl: '',
        fallbackUrl: 'https://shopping.naver.com',
    },
    gmarket: {
        id: 'gmarket',
        productUrl: 'https://item.gmarket.co.kr/Item?goodscode=4876751217',
        fallbackUrl: 'https://www.gmarket.co.kr',
    },
    auction: {
        id: 'auction',
        productUrl: 'https://itempage3.auction.co.kr/DetailView.aspx?itemno=F684977056',
        fallbackUrl: 'https://www.auction.co.kr',
    },
    elevenst: {
        id: 'elevenst',
        productUrl: 'https://m.11st.co.kr/products/ma/9715355848',
        fallbackUrl: 'https://www.11st.co.kr',
    },
    kakaoStore: {
        id: 'kakaostore',
        productUrl: 'https://store.kakao.com/agrowellness/products/800840808',
        storeHomeUrl: 'https://store.kakao.com/agrowellness',
    },
    toss: {
        id: 'toss',
        productUrl: 'https://toss.shopping/t/2713390059',
        fallbackUrl: 'https://toss.shopping/i/2724270331',
    },
    kakao: {
        id: 'kakao',
        channelChatUrl: 'https://pf.kakao.com/_rqxnJX/chat',
        channelHomeUrl: 'https://pf.kakao.com/_rqxnJX',
    },
}

export const getStoreUrl = (store) =>
    STORE_LINKS[store]?.productUrl || STORE_LINKS[store]?.fallbackUrl || '#'

// 2026-12-22 검증된 공식 판매처 6곳 (쿠팡·G마켓·톡스토어·토스쇼핑·옥션·11번가).
// 첫 화면·구매 섹션·푸터·프리렌더(llms.txt/정적 HTML)가 같은 순서와 이름을 쓰도록 단일 목록으로 관리합니다.
// ⚠️ 네이버 스마트스토어는 2027-01-15 재오픈 예정이므로 이 목록에 넣지 않습니다(링크 금지).
export const OFFICIAL_STORES = [
    { key: 'coupang', name: '쿠팡 로켓배송' },
    { key: 'gmarket', name: 'G마켓 공식몰' },
    { key: 'kakaoStore', name: '톡스토어' },
    { key: 'toss', name: '토스쇼핑' },
    { key: 'auction', name: '옥션' },
    { key: 'elevenst', name: '11번가' },
];

export const getKakaoChannelUrl = () =>
    STORE_LINKS.kakao.channelChatUrl

// 파보겔 펫케어 VIP 앱 (2026-12-14 Google Play 정식 출시 / kr.parvogel.vip)
// - VIP_APP_PLAY_URL: Android 정식 앱 스토어 (hl=ko 고정으로 영문 브라우저/크롤러에서도 한국어 설명 노출)
// - VIP_APP_URL: iOS·PC용 웹앱(PWA). 설치 없이 같은 기능 사용
// ⚠️ 앱 패키지명이 바뀌면 VIP_APP_PLAY_URL의 id 값과 public/app/index.html도 함께 교체할 것.
export const VIP_APP_PLAY_URL = 'https://play.google.com/store/apps/details?id=kr.parvogel.vip&hl=ko'
export const VIP_APP_URL = 'https://parvogel-petcare-vip.web.app'

