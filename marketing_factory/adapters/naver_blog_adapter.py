#!/usr/bin/env python3
"""
Naver Blog Browser Automation Adapter (Playwright Engine)
- marketing_factory/data/naver_user_profile 에 저장된 세션을 사용하여 로그인 없이 바로 포스팅
- 네이버 스마트에디터 ONE (SmartEditor ONE) 자동 포맷팅 및 발행 지원
"""

import os
import sys
import time
import json
from typing import Dict, Any

# Windows 콘솔 UTF-8 강제
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
sys.path.insert(0, FACTORY_DIR)

try:
    from .base_adapter import BaseMarketingAdapter
except (ImportError, ValueError):
    from adapters.base_adapter import BaseMarketingAdapter

try:
    from core.store_links import is_naver_store_paused
except ImportError:  # pragma: no cover - 최후 폴백
    def is_naver_store_paused(now=None):
        return False

DATA_DIR = os.path.join(FACTORY_DIR, "data")
USER_PROFILE_DIR = os.path.join(DATA_DIR, "naver_user_profile")
SESSION_FLAG = os.path.join(DATA_DIR, "naver_session_ready.json")
COOKIES_FILE = os.path.join(DATA_DIR, "naver_cookies.json")
OUTPUT_DIR = os.path.join(FACTORY_DIR, "output")

# 글쓰기(에디터) URL 판별 마커 — 이 URL에 머물러 있으면 발행이 완료되지 않은 상태
WRITE_URL_MARKERS = ("GoBlogWrite", "PostWriteForm", "Redirect=Write")

class NaverBlogBrowserAdapter(BaseMarketingAdapter):
    name = "Naver_Blog"

    # 발행 결과 메타 (run_local_naver_worker가 큐에 되돌려 쓴다)
    last_post_url = None
    last_error = None
    last_error_kind = None  # "session_expired" | "publish_failed" | "session_missing"

    def validate_config(self) -> bool:
        """세션 프로필 및 준비 플래그 확인"""
        if os.path.exists(SESSION_FLAG) and os.path.exists(USER_PROFILE_DIR):
            return True
        return False

    def _convert_markdown_to_smart_html(self, title: str, body: str, links: Dict[str, str]) -> str:
        """스마트에디터 ONE 친화적 고품질 리치 HTML 변환"""
        import re

        kakao_url = links.get("kakao_store", "https://store.kakao.com/agrowellness/products/800840808")
        coupang_url = links.get("coupang", "https://www.coupang.com/vp/products/9690739565")
        landing_url = links.get("landing", "https://parvogel.kr/")

        # 네이버 스마트스토어는 2026-12-14 00:00 KST부터 일시중지 — 기간 중에는 CTA 카드에서 제외
        naver_paused = is_naver_store_paused()
        smartstore_url = "" if naver_paused else str(links.get("smartstore") or "").strip()
        smartstore_card = ""
        if smartstore_url:
            smartstore_card = f"""
          <div style="background-color: #ffffff; border: 1.5px solid #03C75A; border-radius: 10px; padding: 16px 20px; margin-bottom: 14px;">
            <a href="{smartstore_url}" target="_blank" style="text-decoration: none; color: inherit; display: block;">
              <div style="font-size: 17px; font-weight: 700; color: #03C75A; margin-bottom: 4px;">🟢 네이버 스마트스토어 (펫츄리 공식몰) 바로가기 &gt;</div>
              <div style="font-size: 13.5px; color: #475569;">네이버페이 포인트 적립 · 최우선 신속 출고 지원</div>
            </a>
          </div>
"""
        # 오기 방지 (몽모릴로나이트 -> 몬모릴로나이트 자동 치환)
        body = body.replace("몽모릴로나이트", "몬모릴로나이트")
        title = title.replace("몽모릴로나이트", "몬모릴로나이트")

        # 기본 단락 분리 및 HTML 빌드
        raw_paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
        html_parts = []

        html_parts.append('<div style="font-family: Pretendard, -apple-system, BlinkMacSystemFont, system-ui, Roboto, sans-serif; line-height: 1.85; color: #1e293b; font-size: 16px;">')

        for p in raw_paragraphs:
            # 1. 메인 타이틀은 별도 에디터 타이틀 영역에 입력되므로 본문에서는 제외
            if p.startswith("# "):
                continue

            # 2. 연관 검색어 행 및 구매 안내 중복 텍스트 제거 (하단 전용 프리미엄 카드 박스로 통합)
            if "연관 검색어" in p or "연관검색어" in p or "골든타임을 지키는 가장 빠른 방법" in p or "쿠팡 로켓배송 즉시 구매" in p:
                continue


            # 3. 소제목 (## ) 처리
            if p.startswith("## "):
                lines = p.split("\n")
                heading_line = lines[0].replace("## ", "").strip()
                
                # 5번 공식 구매 안내는 하단 전용 CTA 박스로 대체하므로 헤더만 출력하거나 CTA로 위임
                if "구매 안내" in heading_line or "구매처" in heading_line:
                    continue

                html_parts.append(f'<h3 style="color: #03C75A; font-size: 20px; font-weight: 700; margin-top: 35px; margin-bottom: 14px; border-left: 4px solid #03C75A; padding-left: 12px; line-height: 1.4;">{heading_line}</h3>')

                # 소제목 뒤에 연달아 붙은 줄들이 있을 경우 본문 문단으로 이어서 처리
                remaining_lines = "\n".join(lines[1:]).strip()
                if remaining_lines:
                    cleaned_p = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', remaining_lines)
                    cleaned_p = cleaned_p.replace('*', '').replace('~', '').replace('\n', '<br>')
                    html_parts.append(f'<p style="margin-bottom: 18px; color: #334155;">{cleaned_p}</p>')
                continue

            # 4. 인용구 (> )
            if p.startswith("> "):
                quote_text = p.replace("> ", "").strip()
                quote_text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', quote_text)
                quote_text = quote_text.replace('*', '').replace('~', '').replace('\n', '<br>')
                html_parts.append(f'<div style="background-color: #f8fafc; border-left: 4px solid #03C75A; padding: 16px 20px; margin: 24px 0; border-radius: 6px; color: #334155; font-size: 15.5px; line-height: 1.8;">{quote_text}</div>')
                continue

            # 5. 고품질 스튜디오 정품 사진 배치 (테스트용 샘플 사진 제거, 스튜디오 3종 라인업/단품/성분표/정품인증 배치)
            if "[사진/영상 배치 지점 1" in p:
                html_parts.append('<div style="text-align: center; margin: 30px 0;"><img src="https://parvogel.kr/images/bottle_group.png" style="max-width: 100%; border-radius: 12px; box-shadow: 0 4px 16px rgba(0,0,0,0.08);" alt="파보겔 정품 공식 3종 라인업 (100ml / 200ml / 500ml)"><p style="font-size: 13.5px; color: #64748b; margin-top: 10px; font-weight: 600;">▲ [정품 공식 라인업] 반려동물 1초 펌프 장 케어 보조사료 파보겔 (100ml / 200ml / 500ml)</p></div>')
                continue
            elif "[사진/영상 배치 지점 2" in p:
                html_parts.append('<div style="text-align: center; margin: 30px 0;"><img src="https://parvogel.kr/images/bottle_front.png" style="max-width: 320px; border-radius: 12px; box-shadow: 0 4px 16px rgba(0,0,0,0.08);" alt="1초 원터치 펌프형 동물용 보조사료 파보겔 200ml 정품"><p style="font-size: 13.5px; color: #64748b; margin-top: 10px; font-weight: 600;">▲ 바늘·주사기 스트레스 ZERO! 1초 원터치 펌프형 동물용 보조사료 파보겔 200ml</p></div>')
                continue
            elif "[사진/영상 배치 지점 3" in p:
                html_parts.append('<div style="text-align: center; margin: 30px 0;"><img src="https://parvogel.kr/images/bottle_back.png" style="max-width: 340px; border-radius: 12px; box-shadow: 0 4px 16px rgba(0,0,0,0.08);" alt="파보겔 5가지 복합제 성분등록 및 특허균주 상세 라벨"><p style="font-size: 13.5px; color: #64748b; margin-top: 10px; font-weight: 600;">▲ 5가지 복합 작용 기전 및 특허균주(Patent No. 2011B0042620.8) 정식 라벨</p></div>')
                continue
            elif "[사진/영상 배치 지점" in p:
                continue

            # 6. 구분선
            if p.startswith("---"):
                html_parts.append('<hr style="border: none; border-top: 1px solid #e2e8f0; margin: 35px 0;">')
                continue

            # 7. 불릿 리스트 (- )
            if p.startswith("- "):
                items = p.split("\n- ")
                html_parts.append('<ul style="margin: 16px 0 16px 20px; padding: 0; color: #334155;">')
                for item in items:
                    clean_item = item.replace("- ", "").strip()
                    clean_item = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', clean_item)
                    clean_item = clean_item.replace('*', '').replace('~', '')
                    html_parts.append(f'<li style="margin-bottom: 8px; line-height: 1.7;">{clean_item}</li>')
                html_parts.append('</ul>')
                continue

            # 8. 일반 문단 처리 (모든 **는 <strong>으로 변환, 잔여 * 및 ~는 제거하여 가로선/취소선 원천 차단)
            formatted_p = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', p)
            formatted_p = formatted_p.replace('*', '').replace('~', '').replace('\n', '<br>')
            html_parts.append(f'<p style="margin-bottom: 18px; color: #334155; line-height: 1.85;">{formatted_p}</p>')

        # 하단 공식 구매처 고가독성 프리미엄 카드 박스 (카카오 쇼핑하기 1순위)
        cta_box = f"""
        <div style="background-color: #f8fafc; border: 1.5px solid #e2e8f0; border-radius: 14px; padding: 24px; margin-top: 40px; box-shadow: 0 4px 16px rgba(0,0,0,0.04);">
          <h4 style="color: #0f766e; font-size: 20px; margin-top: 0; margin-bottom: 12px; font-weight: 700;">🐾 우리 집 펫 구급함 1순위 응급 상비겔 파보겔 공식 안내 ((주)한국아그로)</h4>
          <p style="color: #475569; font-size: 14.5px; margin-bottom: 20px; line-height: 1.6;">100ml 주력 표준 용량 · 실온 18개월 보관. 원하시는 공식 온라인몰에서 바로 확인해 보세요.</p>

          <div style="background-color: #fefce8; border: 1.5px solid #eab308; border-radius: 10px; padding: 16px 20px; margin-bottom: 14px;">
            <a href="{kakao_url}" target="_blank" style="text-decoration: none; color: inherit; display: block;">
              <div style="font-size: 17px; font-weight: 700; color: #854d0e; margin-bottom: 4px;">💬 카카오 쇼핑하기 (톡딜 1순위) 바로가기 &gt;</div>
              <div style="font-size: 13.5px; color: #475569;">카카오페이 간편결제 · 공식 정품 출고</div>
            </a>
          </div>
{smartstore_card}
          <div style="background-color: #ffffff; border: 1.5px solid #ef4444; border-radius: 10px; padding: 16px 20px; margin-bottom: 14px;">
            <a href="{coupang_url}" target="_blank" style="text-decoration: none; color: inherit; display: block;">
              <div style="font-size: 17px; font-weight: 700; color: #dc2626; margin-bottom: 4px;">🚀 쿠팡 공식 판매처 바로가기 &gt;</div>
              <div style="font-size: 13.5px; color: #475569;">골든타임을 지키는 빠른 안심 배송</div>
            </a>
          </div>

          <div style="background-color: #ffffff; border: 1.5px solid #2563eb; border-radius: 10px; padding: 16px 20px;">
            <a href="{landing_url}" target="_blank" style="text-decoration: none; color: inherit; display: block;">
              <div style="font-size: 17px; font-weight: 700; color: #1d4ed8; margin-bottom: 4px;">🌐 파보겔 공식 홈페이지 바로가기 ((주)한국아그로) &gt;</div>
              <div style="font-size: 13.5px; color: #475569;">55일령 아기 푸들 실제 진료실 회복 영상 확인 · 문의 02-6949-5708</div>
            </a>
          </div>
        </div>


        <div style="margin-top: 30px; padding: 16px 20px; background-color: #f8fafc; border-radius: 10px; border: 1px solid #e2e8f0; font-size: 13.5px; color: #64748b; line-height: 1.8;">
          <strong style="color: #03C75A;">🔍 주요 검색 키워드</strong><br>
          강아지 설사 응급처치 · 파보 장염 초기증상 · 새끼 강아지 피똥 · 강아지 혈변 탈진 · 강아지 발작 경련 원인 · 파보겔 · 강아지 파보장염
        </div>
        """
        html_parts.append(cta_box)
        html_parts.append('</div>')

        return "".join(html_parts)


    def _dismiss_popups(self, frame, page):
        """작성 중인 글 팝업 및 도움말 패널 완전 닫기 (취소선 툴바 버튼 오클릭 원천 방지)"""
        for _ in range(2):
            try:
                # 1. 팝업 레이어 내부의 '취소' 버튼만 엄격하게 타겟팅 (툴바의 '취소선' 버튼 절대 클릭 금지)
                popup_cancel = frame.locator(".se-popup-container button.se-popup-button-cancel, .se-popup-alert-confirm button, .se-popup button:has-text('취소')").first
                if popup_cancel.is_visible(timeout=1000):
                    popup_cancel.click(force=True)
                    print("[NAVER_BLOG] Dismissed draft alert with modal cancel button.")
                    page.wait_for_timeout(500)
            except Exception:
                pass

            try:
                # 2. JS 레벨에서 팝업 컨테이너 내부의 취소/닫기 버튼만 탐색하여 클릭
                frame.evaluate("""() => {
                    const popups = document.querySelectorAll('.se-popup-container, .se-popup, [class*="popup"]');
                    popups.forEach(popup => {
                        const btns = Array.from(popup.querySelectorAll('button'));
                        const cancel = btns.find(b => {
                            const t = (b.textContent || '').trim();
                            return t === '취소' || t === '닫기';
                        });
                        if (cancel) cancel.click();
                    });
                    const helpClose = document.querySelector('.se-help-panel-close-button');
                    if (helpClose) helpClose.click();
                }""")
            except Exception:
                pass

            page.keyboard.press("Escape")
            page.wait_for_timeout(300)

        # 혹시 취소선(strikethrough) 툴바 버튼이 켜져 있다면 강제로 해제
        try:
            frame.evaluate("""() => {
                const strikeBtn = document.querySelector('.se-strikethrough-toolbar-button');
                if (strikeBtn) {
                    const isSelected = strikeBtn.classList.contains('is-selected') || 
                                       strikeBtn.classList.contains('active') || 
                                       strikeBtn.getAttribute('aria-pressed') === 'true';
                    if (isSelected) {
                        strikeBtn.click();
                        console.log('Strikethrough toolbar button was active; turned off.');
                    }
                }
                document.querySelectorAll('.se-popup-dim').forEach(el => el.remove());
            }""")
        except Exception:
            pass


    @staticmethod
    def _is_editor_write_url(url: str) -> bool:
        """아직 스마트에디터 글쓰기 URL에 머물러 있는지 여부"""
        return any(marker in url for marker in WRITE_URL_MARKERS)

    @staticmethod
    def _is_published_post_url(url: str) -> bool:
        """실제 게시물(포스트) 화면으로 이동했는지 여부"""
        import re

        if "blog.naver.com" not in url:
            return False
        if "PostView.naver" in url:
            return True
        # blog.naver.com/<blogId>/<logNo> 형태의 게시물 주소
        return re.search(
            r"blog\.naver\.com/(?!GoBlogWrite|PostWriteForm|PostList|BlogHome|MyBlog)[A-Za-z0-9_\-]+/\d{6,}",
            url,
        ) is not None

    def _save_debug_screenshot(self, page, stage: str, note: str = "") -> str:
        """실패 원인 파악용 스크린샷 저장 후 현재 URL/디버그 로그 출력"""
        path = ""
        try:
            os.makedirs(OUTPUT_DIR, exist_ok=True)
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            path = os.path.join(OUTPUT_DIR, f"naver_debug_fail_{timestamp}.png")
            if page is not None:
                page.screenshot(path=path, full_page=True)
            else:
                path = ""
        except Exception as se:
            print(f"[NAVER_BLOG] [DEBUG] Could not save failure screenshot: {se}")
            path = ""

        current_url = ""
        try:
            if page is not None:
                current_url = page.url
        except Exception:
            pass

        print("[NAVER_BLOG] [FAIL] " + "-" * 46)
        print(f"[NAVER_BLOG] [FAIL] stage      : {stage}")
        print(f"[NAVER_BLOG] [FAIL] page.url   : {current_url}")
        print(f"[NAVER_BLOG] [FAIL] screenshot : {path or '(not saved)'}")
        if note:
            print(f"[NAVER_BLOG] [FAIL] detail     : {note}")
        print("[NAVER_BLOG] [FAIL] " + "-" * 46)
        self.last_error = (note or stage)[:1000]
        if not self.last_error_kind:
            self.last_error_kind = "publish_failed"
        return path

    def publish(self, content_data: Dict[str, Any]) -> bool:
        """네이버 블로그 스마트에디터 ONE 자동 포스팅"""
        self.last_post_url = None
        self.last_error = None
        self.last_error_kind = None
        if not self.validate_config():
            print("[NAVER_BLOG] ⚠️ Session not found. Please run 'python setup_naver_session.py' first.")
            self.last_error_kind = "session_missing"
            self.last_error = "naver_user_profile / naver_session_ready.json not found"
            return False

        from playwright.sync_api import sync_playwright

        title = content_data.get("title", "파보겔 55일령 아기 강아지 급성 장염 회복 실화")
        body = content_data.get("body", "")
        links = content_data.get("links", {})

        print(f"[NAVER_BLOG] Starting automated post for: '{title[:30]}...'")

        rich_html = self._convert_markdown_to_smart_html(title, body, links)

        page = None
        context = None
        try:
            with sync_playwright() as p:
                context = p.chromium.launch_persistent_context(
                    user_data_dir=USER_PROFILE_DIR,
                    headless=False,
                    permissions=["clipboard-read", "clipboard-write"],
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--start-maximized"
                    ],
                    viewport=None,
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                )

                # 프로필에 이미 활성 네이버 인증 쿠키(NID_AUT)가 없을 때만 naver_cookies.json 보조 주입 (구형 쿠키 덮어쓰기 방지!)
                existing_names = {c.get("name") for c in context.cookies("https://blog.naver.com")}
                if "NID_AUT" not in existing_names and os.path.exists(COOKIES_FILE):
                    try:
                        with open(COOKIES_FILE, "r", encoding="utf-8") as cf:
                            cookies_data = json.load(cf)
                            context.add_cookies(cookies_data)
                            print(f"[NAVER_BLOG] Loaded {len(cookies_data)} fallback session cookies.")
                    except Exception as ce:
                        print(f"[NAVER_BLOG] Notice loading cookies: {ce}")
                elif "NID_AUT" in existing_names:
                    print("[NAVER_BLOG] Using active persistent profile session (NID_AUT present).")

                page = context.pages[0] if context.pages else context.new_page()

                # 복사장 방식 Stealth 브라우저 지문 위장 (navigator.webdriver 완벽 은닉)
                page.add_init_script("""() => {
                    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                    window.chrome = {
                        runtime: {},
                        loadTimes: function() {},
                        csi: function() {},
                        app: {}
                    };
                    Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                    Object.defineProperty(navigator, 'languages', { get: () => ['ko-KR', 'ko', 'en-US', 'en'] });
                }""")

                # 글쓰기 페이지 진입
                print("[NAVER_BLOG] Navigating to blog write page with stealth fingerprint...")
                page.goto("https://blog.naver.com/GoBlogWrite.naver", wait_until="networkidle", timeout=60000)
                page.wait_for_timeout(3000)

                # 로그인 풀림 체크
                if "nidlogin.login" in page.url or "nid.naver.com" in page.url:
                    print("[NAVER_BLOG] [AUTH] Session expired. Re-authentication required.")
                    self.last_error_kind = "session_expired"
                    self.last_error = f"Naver login session expired (redirected to {page.url})"
                    return False

                # 로그인 유효 확인 시 최신 쿠키 백업 자동 갱신
                try:
                    fresh_cookies = context.cookies()
                    with open(COOKIES_FILE, "w", encoding="utf-8") as cf:
                        json.dump(fresh_cookies, cf, indent=2, ensure_ascii=False)
                except Exception:
                    pass

                # 스마트에디터 비동기 로딩 대기
                page.wait_for_timeout(5000)
                frame = page.frame('mainFrame') or page

                # 초기 팝업 닫기
                self._dismiss_popups(frame, page)

                # 1. 제목 입력
                print("[NAVER_BLOG] Typing post title...")
                title_locator = frame.locator(".se-documentTitle, .se-section-documentTitle, span:has-text('제목을 입력하세요')").first
                if not title_locator.is_visible(timeout=5000):
                    self._save_debug_screenshot(page, "title_input", "제목 입력 영역(.se-documentTitle)을 찾지 못했습니다.")
                    return False
                title_locator.click(force=True)
                page.wait_for_timeout(500)
                page.keyboard.type(title, delay=30)
                page.wait_for_timeout(1000)

                # 제목 입력 후 비동기로 뜰 수 있는 팝업 재확인
                self._dismiss_popups(frame, page)

                # 제목이 실제로 들어갔는지 확인 (비어 있으면 발행 결과를 신뢰할 수 없음)
                try:
                    typed_title = (title_locator.inner_text(timeout=2000) or "").strip()
                except Exception:
                    typed_title = ""
                if not typed_title:
                    self._save_debug_screenshot(page, "title_input", "제목을 타이핑했지만 제목 영역이 비어 있습니다.")
                    return False
                print(f"[NAVER_BLOG] Title confirmed: '{typed_title[:40]}'")

                # 2. 본문으로 이동
                print("[NAVER_BLOG] Moving to body editor...")
                body_locator = frame.locator(".se-main-container, .se-component-content").last
                if not body_locator.is_visible(timeout=5000):
                    self._save_debug_screenshot(page, "body_focus", "본문 에디터(.se-main-container)가 화면에 없습니다.")
                    return False
                body_locator.click(force=True)
                page.wait_for_timeout(500)

                # 3. 클립보드를 통한 리치 HTML 서식 주입
                print("[NAVER_BLOG] Injecting rich HTML formatted content...")
                page.evaluate("""html => {
                    const blob = new Blob([html], { type: 'text/html' });
                    const textBlob = new Blob([html], { type: 'text/plain' });
                    const item = new ClipboardItem({
                        'text/html': blob,
                        'text/plain': textBlob
                    });
                    return navigator.clipboard.write([item]);
                }""", rich_html)
                page.wait_for_timeout(500)
                page.keyboard.press("Control+V")
                page.wait_for_timeout(3000)

                # 본문이 실제로 주입되었는지 확인
                try:
                    body_text = (frame.locator(".se-main-container").first.inner_text(timeout=3000) or "").strip()
                except Exception:
                    body_text = ""
                if len(body_text) < 50:
                    self._save_debug_screenshot(page, "body_paste", f"본문 붙여넣기 실패 (확인된 본문 {len(body_text)}자).")
                    return False
                print(f"[NAVER_BLOG] Body content confirmed ({len(body_text)} chars).")

                # 4. 발행 전 팝업 재확인 및 정리
                self._dismiss_popups(frame, page)

                # 상단 초록색 발행 버튼 클릭 (발행 레이어 열기)
                print("[NAVER_BLOG] Clicking header publish button...")
                header_publish_btn = frame.locator('button[data-click-area="tpb.publish"], button[class*="publish_btn__"]').first
                if not header_publish_btn.is_visible(timeout=5000):
                    self._save_debug_screenshot(page, "header_publish_btn", "상단 발행 버튼(tpb.publish)이 보이지 않거나 비활성 상태입니다.")
                    return False
                try:
                    header_publish_btn.click(force=True)
                except Exception as he:
                    self._save_debug_screenshot(page, "header_publish_btn", f"상단 발행 버튼 클릭 실패: {he}")
                    return False
                page.wait_for_timeout(2500)

                # 5. 태그 입력 (가능한 경우)
                try:
                    tag_input = frame.locator("input[placeholder*='태그'], [class*='tag_input__'] input, .tag_input__").first
                    if tag_input.is_visible(timeout=2000):
                        tag_input.click()
                        tags = content_data.get("tags") or ["파보겔", "강아지파보겔", "고양이설사", "파보장염", "강아지설사", "강아지혈변", "강아지장영양제", "펫츄리"]
                        for tag in tags:
                            tag_input.fill(tag)
                            page.keyboard.press("Enter")
                            page.wait_for_timeout(200)
                        print("[NAVER_BLOG] Tags entered successfully.")
                except Exception as te:
                    print(f"[NAVER_BLOG] Tag entry optional notice: {te}")

                # 6. 레이어 하단 최종 발행 확인 버튼 클릭
                print("[NAVER_BLOG] Confirming final publication in publish modal...")
                confirm_btn = frame.locator('button[data-click-area="tpb*i.publish"], button[class*="confirm_btn__"]').first
                clicked_confirm = False
                if confirm_btn.is_visible(timeout=3000):
                    try:
                        confirm_btn.click(force=True)
                        clicked_confirm = True
                        print("[NAVER_BLOG] Clicked confirm publish button!")
                    except Exception as ce:
                        print(f"[NAVER_BLOG] Confirm button click failed: {ce}")

                if not clicked_confirm:
                    print("[NAVER_BLOG] Confirm button fallback...")
                    fallback_btn = frame.locator('button:has-text("발행")').last
                    if fallback_btn.is_visible(timeout=2000):
                        try:
                            fallback_btn.click(force=True)
                            clicked_confirm = True
                            print("[NAVER_BLOG] Clicked fallback publish button.")
                        except Exception as fe:
                            print(f"[NAVER_BLOG] Fallback publish button click failed: {fe}")

                if not clicked_confirm:
                    self._save_debug_screenshot(page, "confirm_btn", "발행 레이어의 최종 확인 버튼(tpb*i.publish)을 찾지 못했습니다.")
                    return False

                # 7. 실제 발행 완료 검증: 글쓰기 URL을 벗어나 게시물 URL로 이동했을 때만 성공 (최대 15초)
                print("[NAVER_BLOG] Waiting for post publishing redirect...")
                redirected = False
                final_post_url = ""
                for _ in range(15):
                    page.wait_for_timeout(1000)
                    current_url = page.url
                    if not self._is_editor_write_url(current_url):
                        if self._is_published_post_url(current_url):
                            redirected = True
                            final_post_url = current_url
                            print(f"[NAVER_BLOG] Successfully redirected to published post: {final_post_url}")
                            break
                        print(f"[NAVER_BLOG] [DEBUG] Left the write page but not a post URL yet: {current_url}")
                    else:
                        print(f"[NAVER_BLOG] [DEBUG] Still on write page ({_ + 1}s): {current_url}")

                if not redirected:
                    self._save_debug_screenshot(
                        page,
                        "post_redirect",
                        "최종 발행 확인 후 15초 안에 글쓰기 URL"
                        "(GoBlogWrite/PostWriteForm/Redirect=Write)을 벗어나 게시물 URL로 이동하지 않았습니다. "
                        f"현재 URL: {page.url}",
                    )
                    return False

                print(f"[NAVER_BLOG] [SUCCESS] Naver Blog post published! URL: {final_post_url}")
                self.last_post_url = final_post_url
                self.last_error = None
                self.last_error_kind = None
                return True

        except Exception as e:
            print(f"[NAVER_BLOG] [ERROR] Error during automated posting: {e}")
            self.last_error = f"exception: {e}"[:1000]
            self.last_error_kind = self.last_error_kind or "publish_failed"
            self._save_debug_screenshot(page, "exception", f"자동 발행 중 예외 발생: {e}")
            return False

        finally:
            try:
                if context is not None:
                    context.close()
            except Exception:
                pass

if __name__ == "__main__":
    adapter = NaverBlogBrowserAdapter()
    test_data = {
        "title": "[임상실화] 55일령 아기 강아지 급성 장염 파보겔 회복기",
        "body": "안녕하세요 파보겔 공식 블로그입니다.\n\n## 1. 급성 장염과 골든타임\n신속한 대처가 중요합니다.\n\n> 김동준 원장 단독 처방 48시간 파보겔 급여\n\n- 정식등록 보조사료\n- 1-deoxinojirimycin 특허 성분",
        "links": {
            "coupang": "https://www.coupang.com/vp/products/9690739565",
            "smartstore": "https://smartstore.naver.com/petschury/products/13718496355",
            "landing": "https://parvogel.kr/"
        }
    }
    adapter.publish(test_data)
