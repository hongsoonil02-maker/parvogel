// 온라인 판매 채널 링크
// ⚠️ 상품 페이지 주소가 바뀌면 아래 productUrl만 교체하면 전체 사이트에 반영됩니다.
// ⏸️ 네이버 스마트스토어 자동 휴지 일정 (신젠 -> 아그로웰니스 사업자 전환 약 1개월)
//    2026-12-14 00:00 KST(월요일)부터 자동 휴지 처리됩니다.
//    아그로웰니스 전환 완료 후 NAVER_PAUSE_START_KST = null 로 변경하고 naver.productUrl을 교체하세요.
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
        productUrl: 'https://smartstore.naver.com/petschury/products/13718496355',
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

export const getKakaoChannelUrl = () =>
    STORE_LINKS.kakao.channelChatUrl

// 파보겔 펫케어 VIP 앱 (2026-12-14 Google Play 정식 출시 / kr.parvogel.vip)
// - VIP_APP_PLAY_URL: Android 정식 앱 스토어 (다운로드 배지 링크)
// - VIP_APP_URL: iOS·PC용 웹앱(PWA). 설치 없이 같은 기능 사용
// ⚠️ 앱 패키지명이 바뀌면 VIP_APP_PLAY_URL의 id 값도 함께 교체할 것.
export const VIP_APP_PLAY_URL = 'https://play.google.com/store/apps/details?id=kr.parvogel.vip'
export const VIP_APP_URL = 'https://parvogel-petcare-vip.web.app'

