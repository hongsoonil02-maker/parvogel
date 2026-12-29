#!/usr/bin/env python3
"""
Content Formatter — 파보겔(Parvogel) 순수 B2C 멀티채널 최적화 포매터
- 각 채널의 규격과 알고리즘에 맞춘 자동 텍스트 & 해시태그 변환
- 판매처 링크는 store_links.py 단일 소스(카카오 쇼핑하기 1순위, 스마트스토어 일시중지 자동 반영) + UTM 어트리뷰션 자동 주입
- 숏폼 비디오(쇼츠/릴스/틱톡) 메타데이터 및 핀 고정 댓글 생성
- 엄격한 브랜드 분리(타 브랜드·동물병원 전용 라인업/축산/B2B 무료샘플 배제) 및 '응급 상비겔' 용어 통일
"""

import os
import sys
import json
from datetime import datetime
from typing import List, Dict, Any

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
DATA_DIR = os.path.join(FACTORY_DIR, "data")
CONFIG_DIR = os.path.join(FACTORY_DIR, "config")
if FACTORY_DIR not in sys.path:
    sys.path.insert(0, FACTORY_DIR)

try:
    from .humanizer_engine import BlogHumanizer
except (ImportError, ValueError):
    from core.humanizer_engine import BlogHumanizer

try:
    from .threads_generator import ThreadsContentGenerator
except (ImportError, ValueError):
    from core.threads_generator import ThreadsContentGenerator

try:
    from . import store_links as store_links_module
except (ImportError, ValueError):
    from core import store_links as store_links_module

try:
    from .content_compliance import SOCIAL_DISCLAIMER
except (ImportError, ValueError):
    from core.content_compliance import SOCIAL_DISCLAIMER


class ParvogelContentFormatter:
    """멀티채널별 맞춤형 포맷팅 및 트래픽 유도 링크 주입기 (순수 B2C 반려동물 전용)"""

    # (스토어 key, links 키) — 노출 순서. 스마트스토어는 2026-12-14 00:00 KST부터 자동 제외.
    STORE_LINK_FIELDS = (
        ("kakao", "kakao_store"),
        ("smartstore", "smartstore"),
        ("coupang", "coupang"),
        ("gmarket", "gmarket"),
        ("auction", "auction"),
        ("elevenst", "elevenst"),
        ("toss", "toss"),
    )
    STORE_META = {
        "kakao": {"emoji": "💬", "short": "카카오 쇼핑하기", "long": "카카오 쇼핑하기 (톡딜 1순위)"},
        "smartstore": {"emoji": "🟢", "short": "네이버 스마트스토어", "long": "네이버 스마트스토어 공식몰"},
        "coupang": {"emoji": "🚀", "short": "쿠팡 로켓배송", "long": "쿠팡 로켓배송 즉시 구매"},
        "gmarket": {"emoji": "🟡", "short": "G마켓 공식", "long": "G마켓 공식스토어"},
        "auction": {"emoji": "🟠", "short": "옥션 공식", "long": "옥션 공식스토어"},
        "elevenst": {"emoji": "🔴", "short": "11번가 공식", "long": "11번가 공식스토어"},
        "toss": {"emoji": "🔵", "short": "토스쇼핑 공식", "long": "토스쇼핑 공식스토어"},
    }


    # 정보성 콘텐츠 주제 (2026-12-24): 제품 홍보가 아닌 증상 대처 정보로 저장·공유를 유도한다.
    # 효능 단정 없이 "확인할 것 / 병원 가야 하는 신호" 중심으로만 쓴다.
    INFO_TOPICS = [
        ("새끼 강아지가 설사할 때 집에서 먼저 확인할 것", "변 횟수·물 마시는 양·기력을 먼저 기록하세요. 혈변, 반복 구토, 축 늘어짐이 있으면 지체 없이 동물병원으로 가세요."),
        ("강아지가 토할 때 병원 가야 하는 신호", "하루에 여러 번 토하거나, 물도 못 마시고, 배가 빵빵해지면 응급 신호일 수 있어요. 토한 횟수와 시간을 기록해 병원에 알려주세요."),
        ("고양이 무른 변, 사료 때문인지 확인하는 법", "사료를 바꾼 시점과 변 상태를 함께 기록하세요. 식욕 저하·구토가 동반되면 병원 진료를 먼저 받으세요."),
        ("밤에 갑자기 설사가 시작되면", "당황해서 사람 약을 먹이지 마세요. 보온하고, 물은 조금씩 자주, 변 사진과 횟수를 기록해 아침 진료나 야간 병원에 전달하세요."),
        ("설사할 때 무작정 굶기면 안 되는 이유", "어린 강아지·소형견은 오래 굶으면 저혈당 위험이 커요. 금식 시간은 체중·월령에 따라 다르니 수의사 상담이 먼저예요."),
        ("변 상태로 보는 우리 아이 컨디션", "변의 형태·색·냄새 변화를 날짜별로 기록하면 진료 때 큰 도움이 돼요. 갑작스러운 변화가 2일 이상 이어지면 검진을 권해요."),
        ("펫 구급함에 넣어둘 것 체크리스트", "체온계, 전해질 음료, 평소 먹는 사료 소분, 다니는 병원 연락처를 한곳에 모아두세요. 새벽 응급 때 찾는 시간을 줄여줘요."),
    ]
    COMMENT_KEYWORD_LINE = "댓글에 '급여량'이라고 남겨주세요. 우리 아이 체중별 급여량은 프로필 링크의 파보겔 VIP 앱에서 바로 확인할 수 있어요."

    def _info_topic_block(self) -> str:
        now = self._now or datetime.now()
        title, body = self.INFO_TOPICS[now.weekday() % len(self.INFO_TOPICS)]
        return f"📌 오늘의 케어 정보: {title}\n{body}\n저장해 두면 새벽에 당황할 때 도움이 돼요."

    def __init__(self, now=None):
        self._now = now  # 테스트/시뮬레이션용 기준 시각 (None이면 현재 KST)
        self.config = self._load_json(os.path.join(CONFIG_DIR, "channels_config.json"))
        self.keywords = self._load_json(os.path.join(DATA_DIR, "keywords_seo.json"))
        self.papers_data = self._load_json(os.path.join(DATA_DIR, "scientific_papers.json"))
        self.channel_strategy = self._load_json(os.path.join(CONFIG_DIR, "channel_strategy.json"))

        self.landing_base = self.config.get("site_landing_url", "https://parvogel.kr/")
        self.kakao_store_base = self.config.get("kakao_store_url", "https://store.kakao.com/agrowellness/products/800840808")
        self.smartstore_base = self.config.get("smartstore_url", "")
        self.coupang_base = self.config.get("coupang_url", "https://www.coupang.com/vp/products/9690739565?itemId=28983118193&vendorItemId=95912261090")
        self.gmarket_base = self.config.get("gmarket_url", "https://item.gmarket.co.kr/Item?goodscode=4876751217")
        self.auction_base = self.config.get("auction_url", "https://itempage3.auction.co.kr/DetailView.aspx?itemno=F684977056")
        self.elevenst_base = self.config.get("elevenst_url", "https://m.11st.co.kr/products/ma/9715355848")
        self.toss_base = self.config.get("toss_url", "https://toss.shopping/t/2713390059")

    def _load_json(self, path: str) -> Dict[str, Any]:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    # ------------------------------------------------------------------ #
    # 판매처 링크 (store_links.py의 스마트스토어 일시중지 윈도우 준수)
    # ------------------------------------------------------------------ #
    def is_naver_store_paused(self) -> bool:
        return store_links_module.is_naver_store_paused(self._now)

    def active_store_keys(self, links: Dict[str, str]) -> List[str]:
        """지금 노출 가능한 스토어 key 목록 (일시중지된 스마트스토어는 제외)."""
        paused = self.is_naver_store_paused()
        keys: List[str] = []
        for key, link_key in self.STORE_LINK_FIELDS:
            if key == "smartstore" and paused:
                continue
            if str(links.get(link_key) or "").strip():
                keys.append(key)
        return keys

    def _store_line(self, links: Dict[str, str], key: str, style: str = "plain") -> str:
        field = dict(self.STORE_LINK_FIELDS).get(key, key)
        url = str(links.get(field) or "").strip()
        meta = self.STORE_META.get(key)
        if not url or not meta:
            return ""
        if style == "blog":
            return f"- {meta['emoji']} **{meta['long']}**: {url}"
        if style == "inline":
            return f"[{meta['short']}]({url})"
        return f"{meta['emoji']} {meta['short']}: {url}"

    def _store_lines(
        self,
        links: Dict[str, str],
        keys: List[str] = None,
        style: str = "plain",
    ) -> List[str]:
        active = self.active_store_keys(links)
        selected = [k for k in (keys or active) if k in active]
        lines = [self._store_line(links, k, style) for k in selected]
        return [line for line in lines if line]

    def _store_names(self, links: Dict[str, str], keys: List[str] = None) -> str:
        active = self.active_store_keys(links)
        selected = [k for k in (keys or active) if k in active]
        return " / ".join(f"{self.STORE_META[k]['emoji']} {self.STORE_META[k]['short']}" for k in selected)

    def _build_utm_links(self, channel: str, theme_id: str = "daily") -> Dict[str, str]:
        """채널별·테마별 UTM 추적 파라미터가 결합된 공식 B2C 구매 링크 생성"""
        from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse
        ch_lower = channel.lower().replace(" ", "_").replace("(", "").replace(")", "")

        def _append(base: str, extra: Dict[str, str] = None) -> str:
            parsed = urlparse(base)
            qs = dict(parse_qsl(parsed.query))
            qs.update({
                "utm_source": ch_lower,
                "utm_medium": "auto_factory",
                "utm_campaign": "parvogel_b2c_shorts",
                "utm_content": theme_id or "daily"
            })
            if extra:
                qs.update(extra)
            new_q = urlencode(qs)
            return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_q, parsed.fragment))

        links = {
            "landing": _append(self.landing_base),
            "kakao_store": self.kakao_store_base,
            "coupang": _append(self.coupang_base),
            "gmarket": self.gmarket_base,
            "auction": self.auction_base,
            "elevenst": self.elevenst_base,
            "toss": self.toss_base,
        }
        if not self.is_naver_store_paused() and self.smartstore_base:
            links["smartstore"] = _append(self.smartstore_base)
        return links

    def format_all_channels(self, narrative: Dict[str, Any]) -> Dict[str, Any]:
        """모든 활성 채널 포맷 일괄 생성"""
        return {
            "Telegram": self._format_telegram(narrative),
            "Discord": self._format_discord(narrative),
            "Twitter_X": self._format_twitter(narrative),
            "Bluesky": self._format_bluesky(narrative),
            "Naver_Blog": self._format_naver_blog(narrative),
            "YouTube_Shorts": self._format_youtube_shorts(narrative),
            "Instagram_Reels": self._format_instagram_reels(narrative),
            "Facebook_Page": self._format_facebook_page(narrative),
            "TikTok": self._format_tiktok(narrative),
            "Threads": self._format_threads(narrative),
            "LinkedIn_B2B": self._format_linkedin(narrative),
            "Clinic_Cold_DM": self._format_cold_dm(narrative),
        }

    # Bluesky 동적 포맷팅 (요일별·주차별 중복 없는 300자 포스트)
    def _format_bluesky(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("bluesky", n.get("theme_id", "daily"))
        headline = n.get("headline", "우리 집 펫 구급함 1순위 응급 상비겔 파보겔")[:90]
        sub = n.get("subheadline", "주사기 없이 1초 펌프 급여, 체내 흡수 0% 장 점막 보호")[:90]
        text = (
            f"🐾 {headline}\n\n"
            f"{sub}\n\n"
            f"▶ 공식 안내 ((주)한국아그로): {links['landing']}\n"
            "#파보겔 #응급상비겔 #강아지설사 #고양이설사"
        )[:300]
        return {
            "bluesky_text": text,
            "links": links,
        }

    # Facebook 페이지 포맷팅
    def _format_facebook_page(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("facebook_page", n.get("theme_id", "daily"))
        tags = " ".join(self.keywords.get("hashtags", {}).get("b2c_general", [])[:6])
        store_lines = "\n".join(self._store_lines(links))
        text = f"""🐾 {n.get('headline')}

{n.get('subheadline')}

✅ 우리 집 펫 구급함 상비용 보조사료 겔 · 1초 원터치 펌프 급여
✅ 1-deoxinojirimycin(DNJ) 배합 + 나노 몬모릴로나이트 장 점막 물리적 코팅 보조 (비흡수성 원료 설계)
✅ 실온 18개월 보관 · 100ml 주력 표준 용량

📹 실제 진료실 회복 영상 & 공식 안내: {links['landing']}
{store_lines}
☎ 고객센터: 02-6949-5708 ((주)한국아그로)

{SOCIAL_DISCLAIMER}

{tags}"""
        return {
            "title": n.get('headline', '파보겔 1초 펌프 상비용 보조사료 겔'),
            "caption": text,
            "text": text,
            "links": links
        }

    # TikTok 포맷팅 (채널 전략 반영)
    def _format_tiktok(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("tiktok", n.get("theme_id", "daily"))
        
        headline = n.get('headline', '55일령 아기 푸들의 3일 뒤 기적')
        # TikTok은 150자 제한, 해시태그 포함
        base_tags = "#파보겔 #응급상비겔 #강아지설사 #고양이설사 #펫구급함 #shorts"
        title = f"{headline} {base_tags}"[:150]
        
        return {
            "title": title,
            "description": f"{n.get('subheadline', '')}\n댓글에 '급여량' 남겨주세요. 체중별 급여량은 앱에서 확인 👉 https://parvogel.kr/app/\n{SOCIAL_DISCLAIMER}".strip(),
            "hashtags": base_tags.split(),
            "links": links
        }

    # Threads(스레드) 포맷팅 — 본문 링크 0개 + 3줄 질문형 + 답글에만 parvogel.kr UTM 1개 (MKT-009)
    def _format_threads(self, n: Dict[str, Any]) -> Dict[str, Any]:
        theme_id = n.get("theme_id", "daily")
        links = self._build_utm_links("threads", theme_id)
        try:
            from .threads_generator import (
                build_parvogel_threads_url,
                sanitize_threads_reply,
                strip_urls_from_main_post,
            )
        except (ImportError, ValueError):
            from core.threads_generator import (
                build_parvogel_threads_url,
                sanitize_threads_reply,
                strip_urls_from_main_post,
            )

        reply_url = build_parvogel_threads_url(theme_id=theme_id, now=self._now)

        # 채널 전략에서 콘텐츠 필라 가져오기
        th_strategy = self.channel_strategy.get("platformStrategies", {}).get("threads", {})
        content_pillars = th_strategy.get("contentPillars", [])

        try:
            gen = ThreadsContentGenerator(now=self._now)
            thread_data = gen.generate_single_thread(theme_id=theme_id)
            if thread_data:
                main_post = strip_urls_from_main_post(str(thread_data.get("main_post") or ""))
                if SOCIAL_DISCLAIMER not in main_post:
                    main_post = f"{main_post}\n\n{SOCIAL_DISCLAIMER}".strip()
                thread_data["main_post"] = main_post
                thread_data["first_comment"] = sanitize_threads_reply(
                    str(thread_data.get("first_comment") or ""),
                    fallback_url=reply_url,
                    now=self._now,
                )
                thread_data["reply_url"] = reply_url
                thread_data["links"] = links
                return thread_data
        except Exception:
            pass

        # 콘텐츠 필라에 따라 다른 스레드 생성 (3줄 공식 + 질문형 마무리, 본문 링크 0개)
        pillar = content_pillars[0] if content_pillars else "임상 실화 스레드"

        if "임상" in pillar:
            headline = n.get("headline", "생후 55일 0.6kg 아기 푸들의 7일 기록, 보호자님들도 기억하실까요?")
            main_post = f"""{headline}

수액 라인 잡기도 버거웠던 작은 체구라, 수의사 진료와 병행하며 입가에 1초 펌프로 덜어주는 나노 몬모릴로나이트 보조사료 관리를 이어갔습니다.

아픈 아이를 돌보면서 가장 먼저 기록해 두게 된 변화는 무엇이었나요?"""
        elif "수의사" in pillar:
            headline = n.get("headline", "강아지 설사에 사람 지사제를 먼저 찾으시면 오히려 주의가 필요합니다.")
            main_post = f"""{headline}

장 운동을 억지로 멈추기보다 수분·전해질과 배변 상태를 살피고, 필요하면 비흡수성 원료의 보조사료로 장 점막 보호를 보조하는 게 우선입니다.

혹시 급한 상황에서 먼저 확인하시는 아이의 컨디션 기준이 있으신가요?"""
        else:
            headline = n.get("headline", "어린 강아지가 설사를 시작했다고 무작정 오래 굶기면 조심해야 합니다.")
            main_post = f"""{headline}

2~3개월령 자견이나 소형견은 금식이 길어지면 저혈당 위험이 커지므로, 월령·체중을 먼저 확인하고 수의사 상담을 받는 게 안전합니다.

우리 아이가 속이 불편할 때 집에서 가장 먼저 챙겨두시는 체크 항목은 무엇인가요?"""

        first_comment = f"""증상별 기본 체크와 파보겔 공식 안내는 아래 페이지에 정리되어 있습니다.

👉 공식 안내: {reply_url}
(혈변·반복 구토·무기력이 동반되면 지체 없이 동물병원 진료를 받으세요.)"""

        main_post = strip_urls_from_main_post(main_post)
        if SOCIAL_DISCLAIMER not in main_post:
            main_post = f"{main_post}\n\n{SOCIAL_DISCLAIMER}"

        return {
            "content_id": f"thread_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            "main_post": main_post,
            "first_comment": sanitize_threads_reply(first_comment, fallback_url=reply_url, now=self._now),
            "reply_url": reply_url,
            "delay_seconds": 90,
            "links": links,
        }

    # 1. 텔레그램 (내부 공지용)
    def _format_telegram(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("telegram", n.get("theme_id", "daily"))
        telegram_coupang_link = f"{self.landing_base}?target=coupang&utm_source=telegram&utm_medium=auto_factory&utm_campaign=parvogel_b2c_shorts"
        tags = " ".join(self.keywords.get("hashtags", {}).get("b2c_general", [])[:5])
        tg_store_lines = self._store_lines(links, keys=["kakao", "smartstore"])
        if "coupang" in self.active_store_keys(links):
            tg_store_lines.append(f"🚀 쿠팡 로켓배송: {telegram_coupang_link}")
        tg_store_block = "\n".join(tg_store_lines)
        msg = f"""🚨 *[긴급 케어 속보]* {n.get('headline')}

💡 *{n.get('badge', '우리 집 펫 구급함 1순위 응급 상비겔')}*
{n.get('subheadline')}

⚠️ *보호자가 반드시 알아야 할 골든타임:*
{n.get('pain_point')}

🛡️ *파보겔 핵심 케어 기전:*
• 1-deoxinojirimycin & 특허균주(Patent No. 2011B0042620.8)
• 초미세 몬모릴로나이트 장 점막 즉각 물리적 코팅 (체내 흡수 0%)
• 주사기 없이 원터치 펌프 1초 급여 (스트레스 0)

📹 *실제 진료실 회복 기록 & 공식 안내:*
{links['landing']}

🛒 *공식 직영 구매처:*
{tg_store_block}

{tags}
"""
        return {"content": msg.strip(), "links": links}

    # 2. 디스코드 (웹훅 임베드용)
    def _format_discord(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("discord", n.get("theme_id", "daily"))
        store_inline = self._store_lines(links, keys=["kakao", "smartstore", "coupang"], style="inline")
        store_inline.append(f"[공식몰]({links['landing']})")
        return {
            "title": f"🐾 {n.get('headline')}",
            "description": f"**{n.get('subheadline')}**\n\n{n.get('video_highlight')}",
            "fields": [
                {"name": "⚠️ 위급 증상 & 고민", "value": n.get('pain_point', '')[:200], "inline": False},
                {"name": "🔬 1초 펌프 응급 상비겔 원리", "value": n.get('clinical_solution', '')[:200], "inline": False},
                {"name": "🛒 공식 스토어 바로가기", "value": " | ".join(store_inline), "inline": False}
            ],
            "color": 0x10b981,
            "url": links["landing"],
            "links": links
        }

    # 3. 트위터 / X (드래프트 보관용)
    def _format_twitter(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("twitter", n.get("theme_id", "daily"))
        tags = " #파보겔 #응급상비겔 #강아지설사 #고양이설사"

        tweet1 = f"""🚨 {n.get('headline')}

{n.get('pain_point', '')[:110]}...

주사기 실랑이 없이 1초 만에 해결하는 우리 집 펫 구급함 1순위 케어 비결을 공개합니다. 👇 (1/3)"""

        tweet2 = f"""💡 주사기 없이 입가에 대고 1초 펌프 누르면 꿀꺽!

• 1-deoxinojirimycin + Patent No. 2011B0042620.8
• 초미세 몬모릴로나이트 장 점막 실크 코팅 (체내 흡수 0%)
• 급여 3일 만에 밥그릇까지 싹싹 비워낸 실제 진료실 회복 기록! 👇 (2/3)"""

        tweet3 = f"""📹 55일령 아기 푸들 실제 회복 영상 & 공식 안내 ((주)한국아그로):
{links['landing']}

{chr(10).join(self._store_lines(links, keys=['kakao', 'smartstore']))}
{tags} (3/3)"""

        return {
            "thread": [tweet1, tweet2, tweet3],
            "first_tweet": tweet1,
            "links": links
        }

    # 4. 네이버 블로그 (C-Rank / D.I.A.+ / GEO AI브리핑 최적화 5단계 전문 포스팅)
    def _format_naver_blog(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("naver_blog", n.get("theme_id", "daily"))

        geo_keyword = n.get("geo_keyword", "강아지 급성 설사 응급처치")
        geo_topic = n.get("geo_topic", "급성 설사 대처 및 파보겔을 활용한 장 점막 보호 관리")
        sub_keywords = n.get("sub_keywords", ["강아지 설사", "파보겔", "몬모릴로나이트"])
        symptom_keywords = ["강아지 설사", "강아지 구토", "고양이 설사", "고양이 구토", "새끼 강아지 설사"]
        all_keywords = list(dict.fromkeys([geo_keyword] + symptom_keywords + sub_keywords + self.keywords.get("search_intent_groups", {}).get("emergency_care", [])[:3]))
        keywords_str = ", ".join(all_keywords[:8])

        badge = n.get('badge', '임상 수의학 리포트')
        title = f"[{badge}] {geo_keyword}: {geo_topic}"
        pain_point = n.get('pain_point', f'{geo_keyword} 상황에서 갑작스러운 수양성 설사와 기력 저하로 보호자의 불안감이 극에 달하는 순간입니다.')
        clinical_solution = n.get('clinical_solution', '초미세 나노 몬모릴로나이트와 특허균주 복합체가 장 점막을 즉시 물리적으로 실크 코팅합니다.')

        theme_id = n.get("theme_id", "dog_emergency_2040")
        if theme_id == "bird_parrot_special":
            species_label = "앵무새·반려조"
            case_journal_block = """> 📅 **[실제 반려조 앵무새 '꼬미' 24시간 배변 회복 관찰 일지]:**
> - **급여 직전:** 급성 수양성 물변으로 바닥 휴지가 흥건히 젖고 깃털을 부풀린 채 횃대에서 기력 저하 (낙조 위기)
> - **부리 끝 1방울 급여:** 기도 질식 위험이 있는 강제 주사기 대신 부리 끝에 파보겔 1방울(약 0.1~0.2ml) 도포 및 음수 희석
> - **24시간 경과:** 수양성 물변이 멈추고 초록빛 단단한 변 알맹이와 하얀 정상 요산이 선명하게 분리되며 모이 섭취 회복 관찰"""
        elif theme_id == "cat_stress_free_2040":
            species_label = "예민한 고양이·다묘 가정"
            case_journal_block = """> 📅 **[실제 사료 교체기 무른 변 & 헤어볼 구토 반려묘 회복 관찰 일지]:**
> - **1일 차:** 헤어볼 구토 후 공복 노란 위산 토와 무른 변 반복, 가루약 급여 시 극심한 거품 침 흘림 거부
> - **1초 펌프 급여:** 주사기 없이 파보겔 1펌프를 입가와 앞발에 살짝 묻혀주자 그루밍하며 스트레스 없이 자가 완식
> - **3일 차:** 위산(pH 2.0 → pH 4.5~5.5) 완충으로 구토 반사 진정 및 맛동산(정상 변 Type 3~4) 회복"""
        else:
            species_label = "어린 강아지·소형견"
            case_journal_block = """> 📅 **[실제 55일령 토이푸들(0.6kg) 회복 관찰 일지]:**
> - **1일 차:** 기립 불능, 수양성 설사 -> 파보겔 1초 펌프 급여 후 탈수 방지 안정화
> - **3일 차:** 복통 경감, 구토 반사 멈춤, 캔사료 밥그릇 싹싹 비워내며 기력 회복
> - **7일 차:** 단단한 정상 황금변 형성, 네 발로 활발히 보행하며 퇴원 판정"""

        # 판매처 목록은 store_links의 일시중지 윈도우를 따른다 (12/14 KST부터 스마트스토어 자동 제외)
        blog_store_lines = self._store_lines(links, style="blog")
        mall_count = len(blog_store_lines) + 1  # +1 = 공식 홈페이지

        post_content = f"""# {title}

{n.get('subheadline', f'동물병원 응급 내원 전 보호자가 반드시 확인해야 할 {geo_keyword} 골든타임 응급처치 수칙')}

---

## 1. {geo_keyword} 발생 시 즉시 체크해야 할 3대 위험 신호
**{geo_keyword} 상황에서 가장 먼저 무엇을 확인해야 할까요?** 단순 식이성 트러블과 응급 장염을 구분하는 기준은 '탈수 속도와 활력'이며, 보호자는 즉시 생체 징후를 체크해야 합니다.

{pain_point}
{species_label}의 경우 체내 수분 보유량이 적어 단 몇 시간의 수양성 설사(Bristol Stool Scale Type 7)만으로도 치명적인 순환 혈액량 감소를 겪을 수 있습니다.

> 🩺 **[가정 내 1분 자가진단 3대 체크포인트]:**
> 1. **탈수 및 탄력도 검사:** 피부 텐팅(등덜미 피부 원복 속도) 또는 배변 주변 수분 소실량이 급격히 늘어났다면 중등도 이상의 탈수 상태입니다.
> 2. **점막 색 & 순환 확인:** 잇몸이나 부리·발바닥 색이 창백해지고 말초 순환이 느려진다면 즉각적인 보온과 점막 보호가 필요합니다.
> 3. **체온 유지 확인:** 귀나 발끝이 차가워지는 저체온 징후가 나타나면 담요와 보온등으로 체온을 먼저 확보해야 합니다.

[사진/영상 배치 지점 1: {n.get('focus_scene', '진료실 및 가정 내 응급 케어 실사')}]

---

## 2. 수의학적 병태생리: 융모(Villi) 손상과 단순 금식·강제 투약의 위험
**설사한다고 무작정 굶기거나 쓴 가루약을 억지로 밀어 넣는 것이 안전할까요?** 체구가 작은 {species_label}는 장기간 금식 시 장 융모 위축과 치명적인 저혈당 쇼크를 유발할 수 있습니다.

병원성 세균 독소나 바이러스는 장 상피세포의 융모(Villi)를 공격하여 점막 장벽을 무너뜨립니다. 이로 인해 장관 내 삼투압이 깨지며 수양성 설사가 발생합니다.

- **단순 맹물 급여의 위험:** 장 상피세포가 손상된 상태에서 맹물만 과도하게 급여하면 삼투성 설사가 악화될 수 있습니다.
- **강제 주사기 투약 스트레스:** 구토 반사가 올라오거나 예민한 아이에게 쓴 가루약을 주사기로 강제 주입하면 기도 흡인 위험과 극심한 거품 구토 쇼크가 발생할 수 있습니다.

---

## 3. 파보겔(ParvoGel)의 과학적 작용 메커니즘과 체중별 급여 기준표
**파보겔은 화학 지사제와 무엇이 다르며 장을 어떻게 보호할까요?** 화학적으로 장 운동을 억지로 마비시키는 것이 아니라, 체내 흡수율 0%의 초미세 나노 몬모릴로나이트가 짓무른 장 점막에 물리적 실크 코팅막을 형성하여 독소와 바이러스 부산물만 자석처럼 흡착 배출합니다.

{clinical_solution}
- **체내 흡수 0%의 안전성:** 혈액이나 간·신장으로 대사되지 않고 장관 내에서만 물리적으로 작용한 뒤 변과 함께 100% 안전하게 배출됩니다.
- **1-deoxinojirimycin (DNJ) & Patent No. 2011B0042620.8 특허균주:** 장내 유해 세균 증식을 억제하고 장내 미생물총 정상화를 지원합니다.
- **1초 에어리스 오일펌프:** 쓴맛 없는 고기호성 겔 제형으로, 주사기 없이 입가나 부리 끝에 가볍게 도포해주면 스스로 핥아먹습니다.

### 📋 [파보겔 체중·축종별 1일 권장 급여량 기준표]
(1펌핑 = 약 2ml 기준)

| 반려동물 구분 / 체중 | 1일 권장 급여량 | 1회 권장 급여 방식 | 급여 팁 및 관리 요령 |
| :--- | :---: | :---: | :--- |
| **초소형견 (1kg 미만 ~ 3kg)** | 1 ~ 2 ml | 1회 (0.5 ~ 1펌프) | 입가에 톡 발라주거나 주둥이에 도포 |
| **소형견 (3kg ~ 5kg)** | 2 ~ 4 ml | 1 ~ 2회 펌핑 | 아침·저녁 1펌프씩 2회 분할 급여 |
| **중·대형견 (5kg ~ 15kg 이상)** | 4 ~ 8 ml | 2 ~ 4회 펌핑 | 체중 5kg당 2~4ml 비례 급여 |
| **고양이 (전 연령)** | 1 ~ 2 ml | 1회 펌핑 | 잇몸 또는 앞발에 살짝 묻혀주면 자가 완식 |
| **앵무새 · 반려조 (소형~중대형)** | 0.1 ~ 0.3 ml | 부리 끝 1~2방울 | 부리 끝에 톡 묻혀주거나 이유식·음수에 혼합 |

[사진/영상 배치 지점 2: 파보겔 실물 1초 펌핑 장면 및 축종별 급여 사진]

---

## 4. 임상 케이스 관찰 흐름 & 동물병원 응급 내원 골든타임
**파보겔 급여 후 분변 상태는 어떻게 회복되며, 언제 즉시 병원으로 달려가야 할까요?** 실제 관찰 케이스에서는 급여 24~48시간 내에 수양성 설사(Type 7)가 연변(Type 6)을 거쳐 빠르게 식욕을 회복하고 단단한 정상변(Type 3~4)으로 전환되는 흐름이 확인됩니다.

{case_journal_block}

🚨 **[즉시 24시 동물병원 응급실로 가야 하는 3대 레드 플래그]:**
1. **출혈성 구토 동반:** 설사뿐 아니라 커피색 또는 붉은 피를 연속으로 토하는 경우
2. **급격한 저체온증:** 사지나 발끝이 차갑게 식고 담요 보온에도 체온이 회복되지 않는 경우
3. **완전 기립 불능:** 불러도 반응이 없고 고개를 들지 못하는 탈진 상태

---

## 5. 증상별 대처 정보: 강아지 설사·강아지 구토·고양이 설사
보호자분들이 가장 많이 검색하는 증상별로, 집에서 먼저 확인할 것과 병원 진료가 필요한 신호를 정리합니다.

- **강아지 설사**: 변 횟수와 형태, 물 마시는 양, 기력을 기록하세요. 혈변·반복 구토·축 늘어짐이 있으면 지체 없이 동물병원 진료를 받으세요.
- **강아지 구토**: 토한 횟수와 시간, 마지막으로 먹은 것을 기록하세요. 물도 못 마시거나 배가 빵빵해지면 응급 신호일 수 있습니다.
- **고양이 설사·고양이 구토**: 사료를 바꾼 시점과 함께 기록하세요. 식욕 저하가 동반되면 병원 검진을 먼저 권합니다.
- **새끼 강아지 설사**: 어린 강아지는 탈수와 저혈당이 빨리 올 수 있어, 무작정 굶기지 말고 수의사 상담을 먼저 받으세요.

사람 먹는 지사제·소화제를 임의로 먹이는 것은 위험할 수 있습니다. 증상이 이어지면 자가 판단보다 동물병원 진료가 우선입니다.

---

## 6. 💡 핵심 3줄 요약 (네이버 AI 브리핑 스니펫)
> 1. {geo_keyword} 대처 시 무작정 굶기면 저혈당 쇼크 위험이 있으므로, 탈수 징후를 체크하고 장 점막을 보호하는 1차 응급 대처가 필수적입니다.
> 2. 파보겔(ParvoGel)은 체내 흡수 0%의 초미세 나노 몬모릴로나이트 복합체로 장벽을 실크 코팅하고 유해 독소를 물리적으로 흡착 배출하는 우리 집 펫 구급함 1순위 응급 상비겔입니다.
> 3. 출혈성 구토, 저체온, 기립 불능 등 3대 위험 신호가 동반될 경우 지체 없이 동물병원 응급 진료를 병행해야 합니다.

---

### 🏥 파보겔 공식 정보 및 {mall_count}개 온라인몰 안내 ((주)한국아그로)
{chr(10).join(blog_store_lines)}
- 📹 **실제 회복 직캠 & 학술 데이터 확인**: {links['landing']}
- ☎ **고객센터 문의**: 02-6949-5708 ((주)한국아그로)

*본 제품은 동물용 정식등록 보조사료이며 질병의 예방 및 치료를 위한 의약품이 아닙니다. 응급 시 수의사 진료를 권장합니다.*

*연관 검색어 키워드: {keywords_str}*
"""
        raw_draft = {
            "title": title,
            "body": post_content.strip(),
            "links": links
        }

        citations = []
        if self.papers_data and "papers" in self.papers_data:
            for p in self.papers_data.get("papers", []):
                fmt = p.get("blog_citation_format")
                if fmt:
                    citations.append(fmt)

        return BlogHumanizer.enhance_naver_draft(raw_draft, paper_citations=citations)

    # 5. 유튜브 쇼츠 메타데이터 (채널 전략 반영)
    def _format_youtube_shorts(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("youtube_shorts", n.get("theme_id", "daily"))
        raw_title = n.get('headline', '생후 55일 아기 푸들의 3일 뒤 기적')
        if "#shorts" not in raw_title.lower():
            title = f"{raw_title[:88]} #shorts"
        else:
            title = raw_title[:100]

        # 채널 전략에서 해시태그/키워드 가져오기
        yt_strategy = self.channel_strategy.get("platformStrategies", {}).get("youtube_shorts", {})
        seo_keywords = yt_strategy.get("seoKeywords", ["파보겔", "응급상비겔", "강아지설사", "고양이설사", "강아지구토", "펫구급함", "동물병원"])
        tags_str = " ".join([f"#{k}" for k in seo_keywords[:15]])

        description = f"""{n.get('subheadline', '우리 집 펫 구급함 1순위 응급 상비겔 파보겔 실제 진료실 회복 기록!')}
주사기 없이 입가에 1초 펌프로 스스로 핥아먹는 장 점막 보호 응급 상비겔 (체내 흡수 0%)

📹 실제 회복 풀영상 & 공식 안내 ((주)한국아그로): {links['landing']}
{chr(10).join(self._store_lines(links))}
☎ 고객센터: 02-6949-5708 ((주)한국아그로)

{SOCIAL_DISCLAIMER}
{tags_str}"""
        return {
            "title": title,
            "description": description[:5000],
            "pinned_comment": f"우리 집 펫 구급함 1순위 응급 상비겔 파보겔 100ml 공식 안내: {links['landing']} | 카카오 쇼핑하기: {links['kakao_store']}",
            "tags": seo_keywords[:20],
            "links": links
        }

    # 6. 인스타그램 릴스 (채널 전략 반영)
    def _format_instagram_reels(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("instagram_reels", n.get("theme_id", "daily"))
        
        # 채널 전략에서 실제 해시태그 리스트 추출 (절대 전략 설명 문자열 노출 금지)
        ig_strategy = self.channel_strategy.get("platformStrategies", {}).get("instagram_reels", {})
        strategy_tags = ig_strategy.get("hashtags")
        if isinstance(strategy_tags, list) and strategy_tags:
            tags = " ".join(t if str(t).startswith("#") else f"#{t}" for t in strategy_tags)
        else:
            tags = " ".join(self.keywords.get("hashtags", {}).get("b2c_general", []) + self.keywords.get("hashtags", {}).get("b2c_story", []))
        
        headline = n.get("headline", "쓰러진 55일령 아기 푸들의 7일 회복 실화")
        subheadline = n.get("subheadline", "주사기 없이 입가에 대고 1초 펌프 누르면 꿀꺽!")
        pain_point = n.get("pain_point", "갑작스러운 구토와 물설사로 기력이 빠진 아이, 억지 주사기 투약 대신 1초 펌프로 안전하게 케어하세요.")
        video_hl = n.get("video_highlight", "투약 3일 차에 밥그릇까지 싹싹 비워내고 건강을 되찾은 실제 진료실 기록")
        
        caption = f"""🐾 {headline}
{subheadline}

{pain_point}

✨ {video_hl}

{self._info_topic_block()}

{self.COMMENT_KEYWORD_LINE}

프로필 링크에서 실제 회복 기록 및 공식 안내를 확인하세요!
👉 @parvogel.official | https://parvogel.kr

우리 아이 체중별 1초 급여량 AI 가이드 · 10칸 VIP 스탬프는 '파보겔 VIP 앱'에서!
📱 https://parvogel.kr/app/

구매처 안내 (공식 온라인 쇼핑몰 입점):
{self._store_names(links)}에서 '파보겔' 검색!
문의: 02-6949-5708 | (주)한국아그로

{SOCIAL_DISCLAIMER}

.
.
.
{tags}
"""
        first_comment = (
            "💬 카카오 채널 친구 추가하시면 급여량 가이드와 재구매 안내를 받아보실 수 있어요.\n"
            "👉 https://pf.kakao.com/_rqxnJX"
        )
        return {"caption": caption.strip(), "first_comment": first_comment, "links": links}

    # 7. 링크드인 (수의학 임상 관찰 브리프 — 드래프트 보관 전용)
    def _format_linkedin(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("linkedin_clinical", n.get("theme_id", "daily"))
        headline = n.get("headline", "Canine Acute Enteritis & Mucosal Protection Protocol")
        solution = n.get("clinical_solution", "1-deoxinojirimycin (DNJ), Bacillus subtilis MORI (Patent No. 2011B0042620.8), and ultra-fine nano-Montmorillonite mucosal protectant.")
        highlight = n.get("video_highlight", "Rapid stabilization of stool consistency and appetite recovery within 48-72 hours via zero-stress 1-second airless pump administration.")
        text = f"""[Veterinary Clinical Case Brief: {headline}]

Clinical Focus:
{n.get('subheadline', 'Non-absorbed physical mucosal coating and toxin adsorption protocol for companion animals.')}

Mechanism & Formulation:
- {solution}
- Field Observation: {highlight}

Official Product Information (Korea Agro Co., Ltd.):
{links['landing']}

#VeterinaryMedicine #CanineEnteritis #CompanionAnimalCare #ClinicalCase #AnimalHealth #ParvoGel"""
        return {"content": text.strip(), "links": links}

    # 8. 임상 관찰 요약 브리프 (드래프트 보관 전용 — B2B 무료샘플 제거, 키 호환 유지)
    def _format_cold_dm(self, n: Dict[str, Any]) -> Dict[str, Any]:
        links = self._build_utm_links("clinical_brief", n.get("theme_id", "daily"))
        badge = n.get('badge', '🐾 우리 집 펫 구급함 1순위')
        l1 = n.get('line1', '새벽에 갑자기 노란 토와 물설사 할 때')
        l2 = n.get('line2', '당황하지 말고 입에 대고 1초 톡!')
        l3 = n.get('line3', '스스로 핥아먹는 응급 상비겔 파보겔')

        letter = f"""[파보겔 임상 관찰 요약 브리프 — (주)한국아그로]

📌 [{badge}]
- {l1}
- {l2}
- {l3}

💡 [파보겔 핵심 특장점]:
1. [주사기 스트레스 ZERO]: 가루약 거품 토해냄 없이 에어리스 오일펌프로 1초 만에 급여 완료
2. [체내 흡수 0% 안전성]: 간·신장 대사 부담 없이 장 점막 물리적 코팅 및 유해 독소 흡착 배출
3. [과학적 특허 조성물]: 1-deoxinojirimycin(DNJ) + 특허 제2011B0042620.8호 유익균 + 초미세 나노 몬모릴로나이트
4. [실온 18개월 보관]: 거실 서랍 속 우리 집 펫 구급함 1순위 응급 상비겔 (100ml 표준 주력)

🛒 [공식 온라인몰 바로가기]:
- 공식 홈페이지: {links['landing']}
{chr(10).join(self._store_lines(links, keys=['kakao', 'smartstore', 'coupang'], style='blog'))}

고객센터: 02-6949-5708 ((주)한국아그로)"""
        return {"content": letter.strip(), "links": links}


if __name__ == "__main__":
    formatter = ParvogelContentFormatter()
    sample_narrative = {
        "headline": "새벽 강아지 물설사 골든타임 1초 펌프 대처법",
        "subheadline": "쓰러진 55일령 강아지의 실제 7일 회복 기록 — 1초 펌프로 입안에 꿀꺽!",
        "pain_point": "급성 장염과 탈진으로 쓰러진 아기 강아지, 가루약을 억지로 먹이다 거품을 물 때 보호자의 가슴은 무너집니다.",
        "clinical_solution": "파보겔은 1-deoxinojirimycin과 특허균주(Patent No. 2011B0042620.8) 성분이 무너진 장 점막을 즉시 코팅합니다.",
        "video_highlight": "김동준 원장님 진료실 직캠 속 주사기 없이 한 손 펌핑으로 꿀꺽 삼키는 감동의 순간.",
        "cta_text": "카카오 쇼핑하기·쿠팡 로켓배송·G마켓 공식몰에서 바로 준비해 두세요."
    }
    res = formatter.format_all_channels(sample_narrative)
    print("Formatted channels:", list(res.keys()))
