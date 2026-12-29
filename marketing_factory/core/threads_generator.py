#!/usr/bin/env python3
"""
Threads Content Generator Engine for Parvogel (파보겔)
- 페르소나: 한국아그로 수의학 학술팀 & 김동준 원장(파보겔 학술자문위원) 임상 팩트 기반 안심 케어 노트
- MKT-009 스레드 운영 기준 반영:
  1) 3줄 공식: 1줄 훅 / 2줄 핵심 케어 팩트 / 3줄 질문형 마무리(?).
  2) 본문 외부 링크 0개 (알고리즘 페널티 방지 및 스하리/참여 유도 문구 금지).
  3) 이어지는 답글(first_comment)에만 parvogel.kr UTM 링크 1개 배치 (스마트스토어 2027-01-15 재오픈 전 제외).
  4) 콘텐츠 믹스 7:3 — 일상·정보(Type A 35% + Type D 35% = 70%) / 제품 소개(Type B 15% + Type C 15% = 30%).
"""

import os
import re
import sys
import json
import random
import datetime
import requests
from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse
from typing import Dict, Any, List, Optional

# UTF-8 출력 보장
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
PROJECT_DIR = os.path.dirname(FACTORY_DIR)
DATA_DIR = os.path.join(FACTORY_DIR, "data")

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(FACTORY_DIR, ".env"))
    load_dotenv(os.path.join(PROJECT_DIR, ".env"))
except ImportError:
    pass

try:
    from . import store_links as _store_links
except (ImportError, ValueError):
    from core import store_links as _store_links

try:
    from .content_compliance import find_rule_violations, load_compliance_rules
except (ImportError, ValueError):
    from core.content_compliance import find_rule_violations, load_compliance_rules

PARVOGEL_THREADS_BASE_URL = "https://parvogel.kr/"
DEFAULT_STORE_URL = os.environ.get("PARVOGEL_STORE_URL", "").strip()

_URL_RE = re.compile(
    r"(?:https?://\S+|www\.\S+|\b(?:parvogel\.kr|smartstore\.naver\.com|coupang\.com|item\.gmarket\.co\.kr|store\.kakao\.com|toss\.shopping|m\.11st\.co\.kr|itempage3\.auction\.co\.kr)(?:/\S*)?)",
    re.IGNORECASE,
)


def _slugify_utm_content(value: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "_", (value or "").strip().lower()).strip("_")
    return slug or "daily"


def build_parvogel_threads_url(
    content_type: str = "",
    theme_id: str = "daily",
    now=None,
) -> str:
    """스레드 답글 전용 단일 parvogel.kr UTM 링크를 생성한다.

    - PARVOGEL_STORE_URL 환경변수가 있더라도 host가 parvogel.kr / www.parvogel.kr 이고
      스마트스토어/타 몰/폐기 URL이 아닌 경우에만 베이스 URL로 사용한다.
    - 스마트스토어는 2027-01-15 재오픈 전까지 어떤 경우에도 사용하지 않는다.
    """
    env_url = os.environ.get("PARVOGEL_STORE_URL", DEFAULT_STORE_URL).strip()
    base = PARVOGEL_THREADS_BASE_URL
    if env_url:
        try:
            parsed_env = urlparse(env_url)
            host = (parsed_env.netloc or "").lower()
            is_dead = any(tok in env_url for tok in _store_links.LEGACY_DEAD_URL_TOKENS)
            if (
                parsed_env.scheme in ("http", "https")
                and host in ("parvogel.kr", "www.parvogel.kr")
                and not _store_links.is_smartstore_url(env_url)
                and not is_dead
            ):
                base = env_url
        except Exception:
            base = PARVOGEL_THREADS_BASE_URL

    parsed = urlparse(base)
    qs = dict(parse_qsl(parsed.query))
    content_slug = _slugify_utm_content(theme_id or content_type or "daily")
    qs.update({
        "utm_source": "threads",
        "utm_medium": "social",
        "utm_campaign": "mkt009_threads",
        "utm_content": content_slug,
    })
    new_query = urlencode(qs)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path or "/", parsed.params, new_query, parsed.fragment))


def resolve_store_url(now=None, theme_id: str = "daily", content_type: str = "") -> str:
    """스레드 답글에 넣을 parvogel.kr UTM 링크를 반환한다(스마트스토어·외부몰 나열 차단)."""
    return build_parvogel_threads_url(content_type=content_type, theme_id=theme_id, now=now)


def strip_urls_from_main_post(text: str) -> str:
    """스레드 본문에서 URL·도메인 및 링크 전용 화살표 라인을 제거한다."""
    if not text:
        return ""
    cleaned_lines: List[str] = []
    for line in str(text).splitlines():
        if not line.strip():
            cleaned_lines.append("")
            continue
        without_url = _URL_RE.sub("", line).strip()
        # URL을 지웠더니 이모지/구두점/화살표만 남은 줄은 통째로 제거한다.
        stripped_markers = re.sub(r"[👉🎬🔗▶•·:\-\s]+", "", without_url)
        if not stripped_markers:
            continue
        # '자세한 건:' 처럼 콜론만 끝에 남은 경우도 정리한다.
        without_url = re.sub(r"\s{2,}", " ", without_url).rstrip(" :")
        if without_url:
            cleaned_lines.append(without_url)

    # 연속 빈 줄을 최대 1개로 축소
    out: List[str] = []
    prev_blank = True
    for line in cleaned_lines:
        if line == "":
            if not prev_blank:
                out.append("")
            prev_blank = True
        else:
            out.append(line)
            prev_blank = False
    return "\n".join(out).strip()


def sanitize_threads_reply(text: str, fallback_url: str, now=None) -> str:
    """답글에서 재오픈 전 스마트스토어 흔적을 제거하고, 링크가 비면 단일 공식 링크를 보충한다."""
    raw = (text or "").strip()
    if _store_links.is_before_smartstore_reopen(now) or _store_links.is_naver_store_paused(now):
        lines = [
            line
            for line in raw.splitlines()
            if not _store_links.is_smartstore_url(line)
        ]
        raw = "\n".join(lines).strip()

    if fallback_url and not re.search(r"https?://\S+", raw):
        raw = f"{raw}\n\n👉 공식 안내: {fallback_url}".strip()
    return raw


# 큐레이션된 수의학 임상 팩트베이스 (MKT-009: 3줄 공식 + 질문형 마무리, 준법 표현 준수)
# - Type A(35%) / Type D(35%): 일상·정보 70% (제품 직접 홍보 배제)
# - Type B(15%) / Type C(15%): 제품·상비 케어 소개 30%
EXPERT_TEMPLATES = {
    "Type A": [
        {
            "hook_title": "강아지가 묽은 변을 볼 때 사람 먹는 지사제를 먼저 찾으시는 보호자님이 의외로 많습니다.",
            "main_post": """강아지가 묽은 변을 볼 때 사람 먹는 지사제를 먼저 찾으시는 보호자님이 의외로 많습니다.

설사는 장 안의 유해 물질을 비워내는 과정이라, 임의로 장 운동을 멈추면 오히려 회복을 늦출 수 있고 수분·전해질 균형부터 확인하는 게 우선입니다.

혹시 급할 때 집에서 먼저 챙기시는 배변 기록이나 케어 루틴이 있으신가요?""",
            "media_recommendation": "텍스트 온리 (정보성 케어 노트)",
            "first_comment": """상황별 기본 체크리스트와 가정에서 참고할 만한 장 케어 안내는 아래 페이지에 정리해 두었습니다.

👉 공식 안내: [공식링크]
(혈변·반복 구토·무기력이 동반되면 지체 없이 동물병원 진료를 받으세요.)"""
        },
        {
            "hook_title": "어린 강아지가 설사를 시작했다고 무작정 하루 종일 굶기는 건 조심해야 합니다.",
            "main_post": """어린 강아지가 설사를 시작했다고 무작정 하루 종일 굶기는 건 조심해야 합니다.

성견과 달리 2~3개월령 자견이나 소형견은 금식이 길어지면 저혈당 위험이 커지므로, 월령·체중을 먼저 확인하고 수의사 상담을 받는 게 안전합니다.

우리 아이가 속이 불편해 보일 때 가장 먼저 체크하는 변화는 무엇인가요?""",
            "media_recommendation": "텍스트 온리 (정보성 케어 노트)",
            "first_comment": """월령·체중별로 확인해야 할 초기 체크 항목은 공식 페이지에 모아두었습니다.

👉 공식 안내: [공식링크]
(체온 저하나 기립 곤란이 보이면 바로 응급 동물병원으로 이동하세요.)"""
        }
    ],
    "Type B": [
        {
            "hook_title": "새벽에 갑자기 묽은 변과 구토가 시작되면, 병원 문이 열릴 때까지의 시간이 정말 길게 느껴집니다.",
            "main_post": """새벽에 갑자기 묽은 변과 구토가 시작되면, 병원 문이 열릴 때까지의 시간이 정말 길게 느껴집니다.

야간 응급 대비용으로 체온계·병원 연락처와 함께 비흡수성 나노 몬모릴로나이트 원료의 파보겔 같은 보조사료를 구비해 두시는 보호자님들이 많습니다.

반려동물 구급함을 점검하실 때 가장 먼저 챙겨두는 필수 품목은 무엇인가요?""",
            "media_recommendation": "우리 집 펫 구급함 파우치 사진 또는 텍스트 온리",
            "first_comment": """새벽 응급 상황 대비 가이드와 파보겔 기본 정보는 아래 공식 안내에서 보실 수 있습니다.

👉 공식 안내: [공식링크]
(보조사료는 질병의 예방·케어를 돕는 의약품이 아니며, 증상이 심하면 동물병원 진료가 우선입니다.)"""
        },
        {
            "hook_title": "물이든 사료든 거부하는 아이를 볼 때 보호자 마음이 가장 먼저 조급해집니다.",
            "main_post": """물이든 사료든 거부하는 아이를 볼 때 보호자 마음이 가장 먼저 조급해집니다.

억지로 물을 떠먹이면 사레나 구토 반사를 키울 수 있어 안정과 소량 확인이 우선이고, 수의사 진료와 병행해 장 점막 보호를 보조하는 파보겔 같은 겔 제형을 참고하는 경우가 있습니다.

아이가 입맛을 잃었을 때 억지로 먹이지 않고 상태를 살피시는 나만의 요령이 있나요?""",
            "media_recommendation": "텍스트 온리 또는 급여 전후 안내 이미지",
            "first_comment": """부담을 줄여 급여하는 방법과 파보겔 성분·보관 안내는 공식 페이지에서 확인하실 수 있습니다.

👉 공식 안내: [공식링크]
(반복 구토·혈변·축 늘어짐이 있으면 지체 없이 동물병원 진료를 받으세요.)"""
        }
    ],
    "Type C": [
        {
            "hook_title": "가루약을 먹이다가 아이도 보호자도 지쳐버린 경험, 한 번쯤 있으실 겁니다.",
            "main_post": """가루약을 먹이다가 아이도 보호자도 지쳐버린 경험, 한 번쯤 있으실 겁니다.

투약 스트레스를 줄이는 게 컨디션 관리에 중요한 만큼, 파보겔은 원터치 펌프로 입가에 덜어 스스로 핥아먹도록 돕는 보조사료 겔 제형으로 설계했습니다.

우리 아이에게 영양제나 보조제를 먹일 때 가장 힘들었던 순간은 언제였나요?""",
            "media_recommendation": "파보겔 1초 펌프 제형 컷 또는 텍스트 온리",
            "first_comment": """100ml 펌프 급여 방법과 상온 보관 기준은 아래 공식 안내 페이지에 정리되어 있습니다.

👉 공식 안내: [공식링크]
(개체별 기호성과 반응에는 차이가 있을 수 있으며, 증상이 이어지면 수의사 상담을 권장합니다.)"""
        },
        {
            "hook_title": "주사기 급여를 싫어하는 아이는 소리만 들려도 숨어버리기 일쑤입니다.",
            "main_post": """주사기 급여를 싫어하는 아이는 소리만 들려도 숨어버리기 일쑤입니다.

파보겔은 강제로 밀어 넣는 주사기 대신 정량을 펌핑해 입가에 발라주는 방식이라, 예민한 아이와 보호자 모두 부담을 줄일 수 있도록 고안했습니다.

집에서 보조제를 줄 때 아이가 거부감을 덜 느끼게 만드는 팁이 있으신가요?""",
            "media_recommendation": "파보겔 정품 보틀 펌프 사진 또는 텍스트 온리",
            "first_comment": """체중별 권장 급여량 확인과 제품 상세 안내는 아래 공식 링크에서 살펴보실 수 있습니다.

👉 공식 안내: [공식링크]
(본 제품은 동물용 정식등록 보조사료이며, 응급 증상은 동물병원 진료가 우선입니다.)"""
        }
    ],
    "Type D": [
        {
            "hook_title": "새벽 2시에 아이가 토하는 소리로 깨 본 보호자님은 그 긴장감을 바로 아실 겁니다.",
            "main_post": """새벽 2시에 아이가 토하는 소리로 깨 본 보호자님은 그 긴장감을 바로 아실 겁니다.

당황해서 검색부터 하기보다 토한 횟수와 시간, 물 섭취 여부를 짧게 메모해 두면 다음 날 병원 진료 때 훨씬 정확한 도움이 됩니다.

비슷한 밤을 겪어보셨을 때, 가장 먼저 확인하게 되는 신호는 어떤 것인가요?""",
            "media_recommendation": "텍스트 온리 (공감형 질문 포스팅)",
            "first_comment": """증상별 기록 항목과 응급 내원 기준을 한눈에 볼 수 있도록 공식 페이지에 정리해 뒀습니다.

👉 공식 안내: [공식링크]
(혈변·반복 구토·축 늘어짐이 있으면 지체 없이 동물병원 진료를 받으세요.)"""
        },
        {
            "hook_title": "강아지나 고양이의 무른 변이 사료 때문인지 컨디션 때문인지 헷갈릴 때가 있습니다.",
            "main_post": """강아지나 고양이의 무른 변이 사료 때문인지 컨디션 때문인지 헷갈릴 때가 있습니다.

최근 사료·간식을 바꾼 시점과 변의 형태·색을 날짜별로 기록해 두면, 일시적 변화인지 진료가 필요한 신호인지 구분하기 쉬워집니다.

아이 컨디션을 살펴볼 때 평소보다 유독 꼼꼼히 기록하시는 부분이 있으신가요?""",
            "media_recommendation": "텍스트 온리 (질문형 포스팅)",
            "first_comment": """배변 상태 체크 가이드와 월령·체중별 기본 케어 정보는 아래 공식 안내에서 보실 수 있습니다.

👉 공식 안내: [공식링크]
(변화가 2일 이상 이어지거나 식욕 저하가 동반되면 동물병원 진료를 권장합니다.)"""
        }
    ],
}


class ThreadsContentGenerator:
    """스레드 운영 기준(MKT-009) 준수 콘텐츠 생성 엔진"""

    # 일상·정보 70%(Type A 35% + Type D 35%) : 제품 소개 30%(Type B 15% + Type C 15%)
    CONTENT_TYPE_CHOICES = ["Type A", "Type B", "Type C", "Type D"]
    CONTENT_TYPE_WEIGHTS = [35, 15, 15, 35]

    def __init__(self, now=None):
        self.gemini_api_key = os.environ.get("GEMINI_API_KEY", "")
        self._now = now  # 테스트/시뮬레이션용 기준 시각 (None이면 현재 KST)
        self.store_url = resolve_store_url(now=self._now)

    def generate_single_thread(
        self,
        content_type: str = None,
        theme_id: str = None,
    ) -> Dict[str, Any]:
        """지정된 타입(Type A~D) 또는 정보 70 : 제품 30 비율로 단일 스레드 생성"""
        if not content_type:
            content_type = random.choices(
                ["Type A", "Type B", "Type C", "Type D"],
                weights=self.CONTENT_TYPE_WEIGHTS,
                k=1,
            )[0]

        now = self._now or datetime.datetime.now()
        content_id = f"thread_{now.strftime('%Y%m%d_%H%M%S')}"
        utm_content = theme_id or content_type.lower().replace(" ", "_")
        reply_url = resolve_store_url(now=self._now, theme_id=utm_content, content_type=content_type)

        # 1. Gemini API 시도
        generated = self._generate_with_gemini(content_type)
        if not generated:
            # 2. 고품질 큐레이션 전문가 템플릿 풀에서 생성
            generated = self._generate_from_expert_templates(content_type)

        # 본문: 외부 링크 0개 보장
        main_post = strip_urls_from_main_post(generated.get("main_post", ""))

        # 답글: 단일 parvogel.kr UTM 링크 치환 + 재오픈 전 스마트스토어 제거
        raw_reply = (
            generated.get("first_comment", "")
            .replace("[공식링크]", reply_url)
            .replace("[스토어링크]", reply_url)
        )
        first_comment = sanitize_threads_reply(raw_reply, fallback_url=reply_url, now=self._now)

        thread_obj = {
            "content_id": content_id,
            "type": content_type,
            "category_ratio_bucket": "info" if content_type in ("Type A", "Type D") else "product",
            "hook_title": generated.get("hook_title", ""),
            "main_post": main_post,
            "media_recommendation": generated.get("media_recommendation", "텍스트 온리"),
            "first_comment": first_comment,
            "delay_seconds": generated.get("delay_seconds", 90),
            "reply_url": reply_url,
            "created_at": now.strftime("%Y-%m-%d %H:%M:%S"),
            "status": "PENDING_REVIEW",
        }

        return thread_obj

    def _is_valid_gemini_output(self, res_json: Dict[str, Any]) -> bool:
        if not isinstance(res_json, dict):
            return False
        main_post = strip_urls_from_main_post(str(res_json.get("main_post") or ""))
        if not main_post:
            return False
        paragraphs = [p.strip() for p in main_post.split("\n\n") if p.strip()]
        if len(paragraphs) != 3 or not paragraphs[-1].endswith("?"):
            return False
        banned_engagement = ("스하리", "댓글로 알려", "첫 댓글", "팔로우", "좋아요")
        if any(tok in main_post for tok in banned_engagement):
            return False
        try:
            rules = load_compliance_rules()
            if find_rule_violations(json.dumps(res_json, ensure_ascii=False), rules):
                return False
        except Exception:
            return False
        return True

    def _generate_with_gemini(self, content_type: str) -> Optional[Dict[str, Any]]:
        """Gemini REST API를 호출하여 MKT-009 규격 JSON 생성"""
        if not self.gemini_api_key:
            return None

        prompt = f"""너는 30년 차 수의학 임상 자료를 바탕으로 글을 쓰는 (주)한국아그로 파보겔 케어 노트 에디터다.
스레드(Threads) 원고를 작성하라.

[콘텐츠 카테고리]: {content_type}
- Type A (정보 35%): 보호자가 흔히 헷갈리는 장 건강 상식/주의사항 (제품 홍보 제외)
- Type D (일상/공감 35%): 보호자 공감·관찰 체크리스트 질문 (제품 홍보 제외)
- Type B (제품 15%): 새벽 응급 대비 펫 구급함 맥락에서 파보겔을 담백하게 소개
- Type C (제품 15%): 1초 펌프 급여 방식 등 파보겔 실전 활용 팁

[엄격한 MKT-009 작성 규칙]:
1. 3줄 공식 필수 (빈 줄 \\n\\n 로 구분된 정확히 3문단):
   - 1줄: 스크롤을 멈추는 담백한 상황/팩트 훅
   - 2줄: 핵심 케어 팩트 1~2문장
   - 3줄: 자연스러운 오픈 질문형 마무리 (반드시 '?'로 종료)
2. 본문(main_post) 금지 사항:
   - 외부 링크(URL)·도메인·전화번호 절대 0개
   - '첫 댓글', '스하리', '댓글로 알려주세요', '팔로우', '좋아요' 등 참여 유도 문구 금지
3. 법률 준수(사료관리법):
   - '완치', '치료', '처방', '기적', '100% 천연', '체내 흡수 0%', '1순위 응급 상비겔', '상비약', '특허성분' 금지
   - 질병을 고친다는 단정 금지, 보조사료 관점 유지
4. 첫 댓글 타래(first_comment):
   - [공식링크] 자리표시자 1개만 포함 (외부 쇼핑몰/스마트스토어 나열 금지)
   - 증상 심화 시 동물병원 진료 권장 문구 1줄 포함

반드시 오직 아래 JSON 포맷으로만 응답하라 (추가 설명 금지):
{{
  "hook_title": "첫 줄 훅 문장",
  "main_post": "1문단\\n\\n2문단\\n\\n3문단(?)",
  "media_recommendation": "텍스트 온리 또는 권장 이미지",
  "first_comment": "짧은 안내 문구\\n\\n👉 공식 안내: [공식링크]\\n(동물병원 진료 권장 안내)",
  "delay_seconds": 90
}}"""

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={self.gemini_api_key}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.7, "maxOutputTokens": 800}
        }

        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=12)
            if resp.status_code == 200:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                if "```json" in text:
                    text = text.split("```json")[1].split("```")[0].strip()
                elif "```" in text:
                    text = text.split("```")[1].split("```")[0].strip()
                res_json = json.loads(text)
                if self._is_valid_gemini_output(res_json):
                    return res_json
        except Exception:
            pass

        return None

    def _generate_from_expert_templates(self, content_type: str) -> Dict[str, Any]:
        """검증된 수의학 템플릿 풀에서 무작위 선택하여 반환"""
        pool = EXPERT_TEMPLATES.get(content_type, EXPERT_TEMPLATES["Type A"])
        return random.choice(pool).copy()

    def generate_batch(self, count: int = 3) -> List[Dict[str, Any]]:
        """검증용 배치 생성"""
        types = ["Type A", "Type D", "Type B", "Type C"]
        results = []
        for i in range(count):
            c_type = types[i % len(types)]
            thread_data = self.generate_single_thread(c_type)
            results.append(thread_data)
        return results

    def save_to_queue(self, thread_items: List[Dict[str, Any]], queue_path: str = None) -> str:
        """threads_queue.json에 저장 (중복 방지 및 누적)"""
        if not queue_path:
            queue_path = os.path.join(DATA_DIR, "threads_queue.json")

        os.makedirs(os.path.dirname(queue_path), exist_ok=True)

        existing = []
        if os.path.exists(queue_path):
            try:
                with open(queue_path, "r", encoding="utf-8") as f:
                    existing = json.load(f)
            except Exception:
                existing = []

        existing_ids = {x.get("content_id") for x in existing}
        for item in thread_items:
            if item.get("content_id") not in existing_ids:
                existing.insert(0, item)

        with open(queue_path, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)

        return queue_path


if __name__ == "__main__":
    generator = ThreadsContentGenerator()
    print("=" * 65)
    print("🐾 [PARVOGEL] 스레드 MKT-009 콘텐츠 생성 테스트")
    print("=" * 65)
    sample_batch = generator.generate_batch(4)
    for idx, item in enumerate(sample_batch, 1):
        print(f"\n[{idx}/4] 카테고리: {item['type']} ({item['category_ratio_bucket']}) (ID: {item['content_id']})")
        print(f"📌 [첫 줄 훅]: {item['hook_title']}")
        print("-" * 50)
        print(f"📝 [본문 (Main Post - 링크 0개 / 3줄 질문형)]:\n{item['main_post']}")
        print("-" * 50)
        print(f"💬 [첫 댓글 답글 (지연 {item['delay_seconds']}초 뒤 게시)]:\n{item['first_comment']}")
        print("=" * 65)

    saved_path = generator.save_to_queue(sample_batch)
    print(f"\n✓ 검수용 큐 파일 저장 완료: {saved_path}")
