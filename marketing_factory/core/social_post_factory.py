#!/usr/bin/env python3
"""
SocialPostFactory — 파보겔 정적 포스트(카드뉴스 캐러셀 · 사진+짧은 글 · 고민형 텍스트) 생성기

기존 파이프라인은 하루 1개 내러티브를 9:16 영상으로만 만들어 인스타·페이스북에 매일 같은
클립을 올렸다. 이 모듈은 같은 내러티브에서 **정적 포스트 패키지**를 파생시킨다.

  · carousel : 1080×1350 카드 5장 — 후킹 → 오해 → 원리 → 체중별 급여표 → CTA+보조사료 고지
  · photo    : 1080×1350 사진 1장 + 짧은 글
  · text     : 링크 없는 고민형 텍스트 글(페이스북 피드용)

가드
  · 본문 캡션에는 구매 링크를 넣지 않는다(유입 피로도 완화). 링크는 첫 댓글로만 나간다.
  · 사료관리법상 보조사료 고지·수의사 상담 문구를 카드와 캡션·첫 댓글에 강제 삽입한다.
  · compliance_rules.json 금지어/패턴과 브랜드 격리 토큰을 최종 문자열에서 다시 검사한다.
  · 판매처 링크는 core.store_links 단일 소스(카카오·쿠팡·G마켓 + 공식 홈페이지)만 사용하며
    스마트스토어는 일시중지 윈도우에서 자동 제외된다.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Pillow는 정적 포스트 렌더에만 필요하다. 미설치 환경(예: 워크플로에 Pillow 추가 전)에서도
# 기존 영상 파이프라인이 죽지 않도록 임포트를 지연·보호한다.
try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    PIL_AVAILABLE = True
except Exception:  # pragma: no cover - Pillow 미설치 환경
    Image = ImageDraw = ImageFont = ImageOps = None  # type: ignore[assignment]
    PIL_AVAILABLE = False

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
PROJECT_DIR = os.path.dirname(FACTORY_DIR)
DATA_DIR = os.path.join(FACTORY_DIR, "data")
CONFIG_DIR = os.path.join(FACTORY_DIR, "config")

if FACTORY_DIR not in sys.path:
    sys.path.insert(0, FACTORY_DIR)

try:
    from .content_compliance import (
        SOCIAL_DISCLAIMER,
        find_rule_violations,
        load_compliance_rules,
        required_disclaimer,
        sanitize_with_rules,
    )
    from . import store_links as store_links_module
except (ImportError, ValueError):  # `core.*` 경로로 임포트되는 경우
    from content_compliance import (
        SOCIAL_DISCLAIMER,
        find_rule_violations,
        load_compliance_rules,
        required_disclaimer,
        sanitize_with_rules,
    )
    from core import store_links as store_links_module

KST = datetime.timezone(datetime.timedelta(hours=9))

CARD_SIZE: Tuple[int, int] = (1080, 1350)
MARGIN = 78

NAVY = "#0E2A4A"
NAVY_SOFT = "#16385C"
CREAM = "#F6F1E7"
INK = "#12202F"
WHITE = "#FFFFFF"
MUTED = "#9FB3C8"

# 카드에 쓰는 고정 문구(준법 검사를 통과하는 표현만 둔다)
BRAND_LINE = "파보겔 ParvoGel · (주)한국아그로"
STORE_NAMES_LINE = "카카오 쇼핑하기 · 쿠팡 · G마켓에서 '파보겔'"
SITE_LINE = "parvogel.kr"
PRODUCT_FACTS = (
    "1-deoxinojirimycin(DNJ) + 특허균주 조합",
    "초미세 나노 몬모릴로나이트 장 점막 물리 코팅",
    "체내 흡수 0% — 변으로 배출",
    "실온 18개월 보관 · 100ml · 1초 에어리스 펌프",
)

CARD2_BY_ANGLE: Dict[str, Dict[str, Any]] = {
    "question": {
        "title": "설사할 때 흔한 오해 3가지",
        "items": [
            ("설사하면 무조건 굶긴다", "2~3개월 새끼·소형견은 12시간 금식만으로도 저혈당 위험이 커집니다."),
            ("사람 지사제를 조금 먹인다", "장 운동을 멈추면 독소가 장에 머무를 수 있어 권하지 않습니다."),
            ("쓴 가루약은 억지로라도 넣는다", "구토 반사와 흡인 위험이 있어 아이도 보호자도 지칩니다."),
        ],
    },
    "checklist": {
        "title": "병원 가기 전 1분 체크",
        "items": [
            ("잇몸·발바닥 색", "창백하면 순환 저하 신호입니다. 바로 진료를 받으세요."),
            ("등덜미 피부 탄력", "피부가 천천히 돌아오면 탈수를 의심합니다."),
            ("귀·발끝 온도", "차갑다면 보온을 먼저 챙기고 체온을 확인합니다."),
        ],
    },
    "principle": {
        "title": "화학 지사제와 무엇이 다른가",
        "items": [
            ("장 운동을 멈추지 않는다", "운동을 강제로 멈추는 대신 점막을 덮어 보호합니다."),
            ("체내 흡수 0%", "혈액·간·신장 대사 없이 장관을 지나 변으로 배출됩니다."),
            ("독소만 물리적으로 흡착", "나노 몬모릴로나이트가 독소를 붙잡아 배출을 돕습니다."),
        ],
    },
    "vet_note": {
        "title": "진료실 단골 질문 3가지",
        "items": [
            ("주사기 없이 먹일 수 있나요?", "입가에 1초 펌프로 짜주면 스스로 핥아먹습니다."),
            ("고양이도 되나요?", "잇몸·앞발에 살짝 묻혀 주면 자가 완식합니다."),
            ("상비로 둘 수 있나요?", "실온에서 18개월 보관 가능한 겔 제형입니다."),
        ],
    },
}

ANGLE_LINE: Dict[str, str] = {
    "question": "새벽 물설사로 당황했던 밤, 갈리는 건 '무엇을 먼저 하느냐'였습니다.",
    "checklist": "병원에 가기 전 1분, 이 세 가지만 먼저 확인해 두세요.",
    "principle": "사람 지사제와 파보겔은 작동 방식이 다릅니다. 그 차이를 카드에 정리했습니다.",
    "vet_note": "진료실에서 가장 많이 받는 질문 세 가지를 그대로 옮겼습니다.",
    "empathy": "밥을 안 먹는 날, 제일 먼저 꺼내는 것.",
    "story": "55일령 0.6kg 아기 푸들이 다시 밥그릇 앞에 앉기까지의 기록.",
    "how_to": "한 손 1초 펌프로 끝나는 급여, 사진으로 정리했습니다.",
    "weekend": "병원 문 닫은 주말 밤, 서랍에서 꺼내는 순서.",
}

CTA_LINE = "우리 집 펫 구급함 1순위로 챙겨두세요. 100ml · 실온 18개월 보관."

FONT_CANDIDATES: Dict[str, Sequence[str]] = {
    "regular": (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Regular.otf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
        "C:/Windows/Fonts/malgun.ttf",
    ),
    "bold": (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Bold.otf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "/System/Library/Fonts/AppleSDGothicNeoB.ttc",
        "C:/Windows/Fonts/malgunbd.ttf",
    ),
}

_EMOJI_PATTERN = re.compile(
    "[" "\U0001F000-\U0001FAFF" "\U00002600-\U000027BF" "\U0001F1E6-\U0001F1FF" "\u2b00-\u2bff" "\ufe0f\u200d" "]"
)


def now_kst() -> datetime.datetime:
    return datetime.datetime.now(KST)


def strip_emoji(text: str) -> str:
    return _EMOJI_PATTERN.sub("", str(text or "")).strip()


def _clean(text: str) -> str:
    """카드에 바로 그릴 수 있게 정리한다(이모지·마크다운·중복 공백 제거)."""
    cleaned = strip_emoji(text).replace("**", "").replace("__", "")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    return cleaned.strip()


def hex_to_rgb(value: str) -> Tuple[int, int, int]:
    text = str(value or "").lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        return (16, 42, 74)
    try:
        return tuple(int(text[i: i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        return (16, 42, 74)


def _font_renders_hangul(path: str, index: int) -> bool:
    try:
        font = ImageFont.truetype(path, 32, index=index)
    except Exception:
        return False
    try:
        left, top, right, bottom = font.getbbox("한")
    except Exception:
        return False
    return (right - left) > 4 and (bottom - top) > 4


def resolve_font_path(weight: str = "regular") -> Optional[str]:
    """한글을 그릴 수 있는 폰트 파일을 찾는다(GitHub Actions·로컬·macOS·Windows 대응)."""
    env_font = os.getenv("PARVOGEL_CARD_FONT", "").strip()
    candidates: List[str] = []
    if env_font:
        candidates.append(env_font)
    candidates.extend(FONT_CANDIDATES.get(weight, ()))
    candidates.extend(FONT_CANDIDATES["regular"])
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


_FONT_CACHE: Dict[Tuple[str, int], Any] = {}


def load_font(size: int, weight: str = "regular") -> ImageFont.FreeTypeFont:
    key = (weight, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    path = resolve_font_path(weight)
    font: Optional[ImageFont.FreeTypeFont] = None
    if path:
        # .ttc 묶음은 면(index)마다 언어가 다르다 — 한글이 실제로 그려지는 면을 고른다.
        for index in (0, 1, 2, 3, 4) if path.lower().endswith(".ttc") else (0,):
            if _font_renders_hangul(path, index):
                font = ImageFont.truetype(path, size, index=index)
                break
        if font is None:
            try:
                font = ImageFont.truetype(path, size)
            except Exception:
                font = None
    if font is None:
        font = ImageFont.load_default(size=size)
    _FONT_CACHE[key] = font
    return font


def text_width(text: str, font: ImageFont.FreeTypeFont) -> float:
    try:
        return float(font.getlength(text))
    except Exception:
        left, _top, right, _bottom = font.getbbox(text)
        return float(right - left)


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> List[str]:
    """공백 기준 줄바꿈 + 한 단어가 넘치면 글자 단위로 쪼갠다(한글 대응)."""
    lines: List[str] = []
    for paragraph in str(text or "").split("\n"):
        words = paragraph.split(" ")
        current = ""
        for word in words:
            trial = f"{current} {word}".strip()
            if text_width(trial, font) <= max_width:
                current = trial
                continue
            if current:
                lines.append(current)
            if text_width(word, font) <= max_width:
                current = word
                continue
            chunk = ""
            for ch in word:
                if text_width(chunk + ch, font) <= max_width:
                    chunk += ch
                else:
                    lines.append(chunk)
                    chunk = ch
            current = chunk
        lines.append(current)
    return [line for line in lines if line != ""] or [""]


def draw_paragraph(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    xy: Tuple[int, int],
    max_width: int,
    fill: str,
    line_spacing: float = 1.28,
    max_lines: Optional[int] = None,
) -> int:
    """문단을 그리고 다음 y 좌표를 돌려준다."""
    lines = wrap_text(_clean(text), font, max_width)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip() + "…"
    x, y = xy
    step = int(font.size * line_spacing)
    for index, line in enumerate(lines):
        draw.text((x, y + index * step), line, font=font, fill=fill)
    return y + len(lines) * step


def _vertical_gradient(size: Tuple[int, int], top: str, bottom: str) -> Image.Image:
    width, height = size
    top_rgb = hex_to_rgb(top)
    bottom_rgb = hex_to_rgb(bottom)
    base = Image.new("RGB", (1, height))
    pixels = base.load()
    for y in range(height):
        ratio = y / max(height - 1, 1)
        pixels[0, y] = tuple(
            int(top_rgb[i] + (bottom_rgb[i] - top_rgb[i]) * ratio) for i in range(3)
        )
    return base.resize((width, height), Image.BILINEAR)


def _rounded_paste(canvas: Image.Image, image: Image.Image, box: Tuple[int, int, int, int], radius: int = 36) -> None:
    """이미지를 라운드 모서리로 붙인다. box는 위치만 쓰고 크기는 이미지 크기를 따른다."""
    size = image.size
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    canvas.paste(image, (box[0], box[1]), mask)


def _load_cover(path: str, size: Tuple[int, int]) -> Optional[Image.Image]:
    try:
        if not path or not os.path.exists(path):
            return None
        with Image.open(path) as src:
            rgb = src.convert("RGBA")
        fitted = ImageOps.fit(rgb, size, method=Image.LANCZOS, centering=(0.5, 0.45))
        return fitted
    except Exception:
        return None


def _has_alpha(path: str) -> bool:
    try:
        with Image.open(path) as src:
            return src.mode in ("RGBA", "LA", "P") and "transparency" in src.info or src.mode in ("RGBA", "LA")
    except Exception:
        return False


def _load_contain(path: str, box: Tuple[int, int]) -> Optional[Image.Image]:
    try:
        if not path or not os.path.exists(path):
            return None
        with Image.open(path) as src:
            rgba = src.convert("RGBA")
        return ImageOps.contain(rgba, box, method=Image.LANCZOS)
    except Exception:
        return None


def image_digest(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class ParvogelStaticPostFactory:
    """내러티브 → 정적 포스트 패키지(카드 이미지·캡션·첫 댓글·본문)."""

    def __init__(self, project_dir: Optional[str] = None, now: Optional[Any] = None, config_path: Optional[str] = None):
        self.project_dir = project_dir or PROJECT_DIR
        self._now = now
        self.config_path = config_path
        self.compliance_rules = load_compliance_rules()
        self.feeding = self._load_feeding_table()

    # ── 경로 ────────────────────────────────────────────────────────────
    def asset_path(self, relative: str) -> str:
        """저장소 루트 기준 상대경로를 절대경로로 바꾼다(작업 디렉터리와 무관하게 동작)."""
        text = str(relative or "").strip()
        if not text:
            return ""
        if os.path.isabs(text):
            return text
        return os.path.join(self.project_dir, text)

    def _paste_image(self, canvas: Image.Image, image: Image.Image, box: Tuple[int, int, int, int], radius: int = 32) -> None:
        """투명 PNG는 알파 그대로, 불투명 사진은 라운드 마스크로 붙인다."""
        if image.mode == "RGBA" and image.getextrema()[3][0] < 250:
            canvas.alpha_composite(image, (box[0], box[1]))
            return
        _rounded_paste(canvas, image, box, radius=radius)

    # ── 입력 로딩 ───────────────────────────────────────────────────────
    def _load_feeding_table(self) -> Dict[str, Any]:
        try:
            with open(os.path.join(DATA_DIR, "feeding_table.json"), "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("rows"):
                return data
        except (OSError, ValueError):
            pass
        return {
            "columns": ["반려동물 / 체중", "1일 권장량", "급여 방식"],
            "rows": [
                ["초소형견 (1kg 미만 ~ 3kg)", "1 ~ 2 ml", "1회 (0.5 ~ 1펌프)"],
                ["소형견 (3kg ~ 5kg)", "2 ~ 4 ml", "1 ~ 2회 펌핑"],
                ["중·대형견 (5kg ~ 15kg 이상)", "4 ~ 8 ml", "2 ~ 4회 펌핑"],
                ["고양이 (전 연령)", "1 ~ 2 ml", "1회 펌핑"],
                ["앵무새 · 반려조 (소형~중대형)", "0.1 ~ 0.3 ml", "부리 끝 1~2방울"],
            ],
            "footnote": "1펌핑 ≈ 2ml · 개체 상태에 따라 수의사와 상의하세요.",
        }

    def disclaimer(self) -> str:
        text = required_disclaimer("b2c_dog")
        if text:
            return text
        return "* 본 제품은 동물용 정식등록 보조사료이며 질병의 예방 및 치료를 위한 의약품이 아닙니다. 응급 시 수의사 진료를 권장합니다."

    # ── 텍스트 패키지 ───────────────────────────────────────────────────
    def build_caption(self, plan: Dict[str, Any], narrative: Dict[str, Any]) -> str:
        """본문 캡션 — 구매 링크를 넣지 않는다(첫 댓글로 유도)."""
        headline = _clean(narrative.get("headline") or "우리 집 펫 구급함 1순위 응급 상비겔")
        sub = _clean(narrative.get("subheadline") or "주사기 없이 1초 펌프, 체내 흡수 0% 장 점막 케어")
        pain = _clean(narrative.get("pain_point") or "")
        angle = ANGLE_LINE.get(str(plan.get("hook_style") or "empathy"), ANGLE_LINE["empathy"])
        if len(pain) > 190:
            pain = pain[:187].rstrip() + "…"
        guide = (
            "카드 5장에 오해 → 원리 → 체중별 급여표 → 준비 순서로 담았습니다."
            if plan.get("format") == "carousel"
            else "사진 한 장에 핵심만 담았습니다."
        )
        tags = " ".join(self.pick_hashtags(plan))
        blocks = [
            f"🐾 {headline}",
            sub,
            pain,
            angle,
            guide,
            CTA_LINE,
            "체중별 1초 급여량 AI 가이드와 10칸 VIP 스탬프는 프로필의 '파보겔 VIP 앱'에서 확인하세요.",
            "구매처 링크는 첫 댓글에 정리해 두었습니다.",
            SOCIAL_DISCLAIMER,
            tags,
        ]
        caption = "\n\n".join(block for block in blocks if block.strip())
        return self._ensure_compliant(caption, context="caption")

    def build_first_comment(self, plan: Dict[str, Any], narrative: Dict[str, Any]) -> str:
        """첫 댓글 — 공식 홈페이지 + 카카오·쿠팡·G마켓 링크 + 보조사료 고지."""
        lines = self.store_lines()
        body = "\n".join(
            [
                "구매처와 급여 정보를 정리해 두었습니다.",
                "",
                *lines,
                "📱 파보겔 VIP 앱 (AI 급여 가이드·10칸 스탬프): https://parvogel.kr/app/",
                "💬 카카오 채널 친구 추가 (급여량 가이드·재구매 안내): https://pf.kakao.com/_rqxnJX",
                "",
                self.disclaimer(),
                "(아이 체온이 떨어지거나 기립이 어려우면 지체 없이 동물병원 응급 진료를 받으세요.)",
            ]
        )
        return self._ensure_compliant(body, context="first_comment")

    def build_feed_body(self, plan: Dict[str, Any], narrative: Dict[str, Any]) -> str:
        """페이스북용 고민형 텍스트 글 — 링크 없이 3~4문단, 고지 포함."""
        pain = _clean(narrative.get("pain_point") or ANGLE_LINE.get("empathy", ""))
        angle = ANGLE_LINE.get(str(plan.get("hook_style") or "empathy"), ANGLE_LINE["empathy"])
        solution = _clean(narrative.get("clinical_solution") or "")
        if len(solution) > 260:
            solution = solution[:257].rstrip() + "…"
        blocks = [
            pain,
            angle,
            solution,
            "1초 에어리스 펌프라 주사기 없이 입가에 톡 짜주면 됩니다. 체내 흡수 0%라 장관만 지나갑니다.",
            f"{CTA_LINE} {STORE_NAMES_LINE}.",
            self.disclaimer(),
            "구매처 링크는 첫 댓글에 정리해 두었습니다.",
        ]
        body = "\n\n".join(block for block in blocks if block.strip())
        return self._ensure_compliant(body, context="feed_body")

    def store_lines(self) -> List[str]:
        """공식 홈페이지 + 카카오·쿠팡·G마켓 (스마트스토어는 일시중지 윈도우에서 자동 제외)."""
        lines = store_links_module.format_store_lines(self._now, include_site=True)
        return [line for line in lines if line.strip()]

    def pick_hashtags(self, plan: Dict[str, Any], count: int = 10) -> List[str]:
        """고정 18개 해시태그를 매번 그대로 붙이지 않고 크리에이티브별로 10개씩 돌린다."""
        tags = self._strategy_hashtags()
        if not tags:
            return ["#파보겔", "#강아지설사", "#펫구급함"]
        seed = f"{plan.get('theme_id')}|{plan.get('creative_id')}|{plan.get('date')}"
        offset = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16) % len(tags)
        rotated = tags[offset:] + tags[:offset]
        selected = rotated[:count]
        for must in ("#파보겔", "#펫구급함"):
            if must in tags and must not in selected:
                selected[-1] = must
        return list(dict.fromkeys(selected))

    def _strategy_hashtags(self) -> List[str]:
        try:
            with open(os.path.join(CONFIG_DIR, "channel_strategy.json"), "r", encoding="utf-8") as f:
                data = json.load(f)
            tags = data.get("platformStrategies", {}).get("instagram_reels", {}).get("hashtags") or []
            return [str(t) if str(t).startswith("#") else f"#{t}" for t in tags if str(t).strip()]
        except (OSError, ValueError):
            return []

    # ── 메인 ────────────────────────────────────────────────────────────
    def build_package(
        self,
        plan: Dict[str, Any],
        narrative: Dict[str, Any],
        out_dir: str,
    ) -> Dict[str, Any]:
        if not PIL_AVAILABLE:
            raise RuntimeError(
                "Pillow(PIL) 미설치로 정적 포스트를 렌더할 수 없습니다. "
                "`pip install Pillow` 후 다시 실행하세요(영상 파이프라인은 영향 없음)."
            )
        fmt = str(plan.get("format") or "carousel").lower()
        os.makedirs(out_dir, exist_ok=True)
        cards: List[Dict[str, Any]] = []
        images: List[str] = []

        if fmt == "carousel":
            cards = self.build_cards(plan, narrative)
            images = self.render_carousel(plan, narrative, out_dir, cards=cards)
        elif fmt == "photo":
            card = self.build_photo_card(plan, narrative)
            cards = [card]
            images = [self.render_photo(plan, narrative, out_dir, card=card)]
        else:
            cards = [{"index": 1, "kind": "text", "title": _clean(narrative.get("headline") or "")}]

        package = {
            "format": fmt,
            "media_type": {"carousel": "CAROUSEL", "photo": "IMAGE", "text": "TEXT"}.get(fmt, "TEXT"),
            "theme_id": plan.get("theme_id"),
            "creative_id": plan.get("creative_id"),
            "date": plan.get("date"),
            "rotation_key": plan.get("rotation_key"),
            "images": images,
            "image_hashes": [image_digest(path) for path in images if os.path.exists(path)],
            "cards": cards,
            "caption": self.build_caption(plan, narrative),
            "first_comment": self.build_first_comment(plan, narrative),
            "body": self.build_feed_body(plan, narrative),
            "hashtags": self.pick_hashtags(plan),
            "disclaimer": self.disclaimer(),
        }
        self.assert_package_safe(package)
        return package

    def build_cards(self, plan: Dict[str, Any], narrative: Dict[str, Any]) -> List[Dict[str, Any]]:
        angle = str(plan.get("hook_style") or "question")
        card2 = CARD2_BY_ANGLE.get(angle) or CARD2_BY_ANGLE["question"]
        headline = _clean(narrative.get("headline") or "우리 집 펫 구급함 1순위 응급 상비겔")
        sub = _clean(narrative.get("subheadline") or "주사기 없이 1초 펌프, 체내 흡수 0% 장 점막 케어")
        cards: List[Dict[str, Any]] = [
            {
                "index": 1,
                "kind": "hook",
                "badge": "우리 집 펫 구급함 1순위",
                "title": headline,
                "body": sub,
            },
            {
                "index": 2,
                "kind": "misconception",
                "title": card2["title"],
                "items": [{"head": head, "body": body} for head, body in card2["items"]],
                "hint": "3장 · 왜 '코팅'이 답인가 →",
            },
            {
                "index": 3,
                "kind": "principle",
                "title": "왜 '코팅'이 답인가",
                "items": [{"head": PRODUCT_FACTS[1], "body": PRODUCT_FACTS[2]}, {"head": PRODUCT_FACTS[0], "body": "장내 환경을 돕는 조합입니다."}, {"head": PRODUCT_FACTS[3], "body": "응급 상황에서 바로 꺼내 쓰는 이유입니다."}],
                "hint": "4장 · 체중별 급여표 →",
            },
            {
                "index": 4,
                "kind": "table",
                "title": "체중별 1일 권장 급여량",
                "columns": list(self.feeding.get("columns") or [])[:3],
                "rows": [list(row)[:3] for row in self.feeding.get("rows") or []],
                "footnote": _clean(self.feeding.get("footnote") or ""),
                "hint": "5장 · 오늘 준비 순서 →",
            },
            {
                "index": 5,
                "kind": "cta",
                "title": "오늘 구급함에 넣어두세요",
                "body": STORE_NAMES_LINE,
                "site": SITE_LINE,
                "disclaimer": self.disclaimer(),
            },
        ]
        return cards

    def build_photo_card(self, plan: Dict[str, Any], narrative: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "index": 1,
            "kind": "photo",
            "title": _clean(narrative.get("headline") or "우리 집 펫 구급함 1순위"),
            "body": _clean(narrative.get("subheadline") or "주사기 없이 1초 펌프"),
            "hero": plan.get("hero_image") or "",
        }

    # ── 렌더링 ──────────────────────────────────────────────────────────
    def render_carousel(
        self,
        plan: Dict[str, Any],
        narrative: Dict[str, Any],
        out_dir: str,
        cards: Optional[List[Dict[str, Any]]] = None,
    ) -> List[str]:
        cards = cards or self.build_cards(plan, narrative)
        paths: List[str] = []
        for card in cards:
            path = os.path.join(out_dir, self._file_name(plan, card["index"]))
            renderer = {
                "hook": self._render_card_hook,
                "misconception": self._render_card_list,
                "principle": self._render_card_principle,
                "table": self._render_card_table,
                "cta": self._render_card_cta,
            }.get(card["kind"], self._render_card_hook)
            image = renderer(card, plan)
            image.convert("RGB").save(path, "PNG", optimize=True)
            paths.append(path)
        return paths

    def render_photo(
        self,
        plan: Dict[str, Any],
        narrative: Dict[str, Any],
        out_dir: str,
        card: Optional[Dict[str, Any]] = None,
    ) -> str:
        card = card or self.build_photo_card(plan, narrative)
        path = os.path.join(out_dir, self._file_name(plan, 1))
        image = self._render_photo_card(card, plan)
        image.convert("RGB").save(path, "PNG", optimize=True)
        return path

    def _file_name(self, plan: Dict[str, Any], index: int) -> str:
        date_tag = str(plan.get("date") or now_kst().strftime("%Y-%m-%d")).replace("-", "")
        theme = re.sub(r"[^a-z0-9_]", "", str(plan.get("theme_id") or "parvogel").lower())
        creative = re.sub(r"[^a-z0-9_]", "", str(plan.get("creative_id") or "post").lower())
        return f"parvogel_{theme}_{creative}_{date_tag}_{index}.png"

    def _footer(self, canvas: Image.Image, plan: Dict[str, Any], index: int, total: int, dark: bool = True) -> None:
        """브랜드 라인 + 페이지 표시(1/5)."""
        draw = ImageDraw.Draw(canvas)
        color = MUTED if dark else "#7B8FA1"
        draw.text((MARGIN, CARD_SIZE[1] - 74), BRAND_LINE, font=load_font(26), fill=color)
        label = f"{index}/{total}"
        font = load_font(26, "bold")
        draw.text((CARD_SIZE[0] - MARGIN - int(text_width(label, font)), CARD_SIZE[1] - 74), label, font=font, fill=color)

    def _hint_band(self, canvas: Image.Image, text: str, plan: Dict[str, Any], dark: bool = True) -> None:
        """카드 하단의 '다음 장' 안내 띠 — 캐러셀을 넘겨 볼 이유를 만든다."""
        if not text:
            return
        accent = plan.get("accent") or "#10B981"
        draw = ImageDraw.Draw(canvas)
        font = load_font(30, "bold")
        top = CARD_SIZE[1] - 240
        fill = hex_to_rgb(NAVY_SOFT) + (255,) if not dark else hex_to_rgb(accent) + (46,)
        draw.rounded_rectangle((MARGIN, top, CARD_SIZE[0] - MARGIN, top + 84), radius=42, fill=fill)
        draw.text((MARGIN + 34, top + 22), _clean(text), font=font, fill=WHITE if dark else "#DCE7F0")

    def _render_card_hook(self, card: Dict[str, Any], plan: Dict[str, Any]) -> Image.Image:
        accent = plan.get("accent") or "#10B981"
        canvas = Image.new("RGBA", CARD_SIZE, hex_to_rgb(NAVY) + (255,))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, 0, CARD_SIZE[0], 12), fill=hex_to_rgb(accent))

        badge_text = _clean(card["badge"])
        badge_font = load_font(34, "bold")
        badge_width = int(text_width(badge_text, badge_font)) + 56
        draw.rounded_rectangle((MARGIN, 108, MARGIN + badge_width, 108 + 68), radius=34, fill=hex_to_rgb(accent) + (255,))
        draw.text((MARGIN + 28, 108 + 15), badge_text, font=badge_font, fill=hex_to_rgb(INK) + (255,))

        title_font = load_font(82, "bold")
        y = draw_paragraph(draw, card["title"], title_font, (MARGIN, 232), CARD_SIZE[0] - MARGIN * 2, WHITE, line_spacing=1.22, max_lines=3)
        draw_paragraph(draw, card["body"], load_font(42), (MARGIN, y + 30), CARD_SIZE[0] - MARGIN * 2 - 40, "#CBD9E6", line_spacing=1.4, max_lines=3)

        # 하단 히어로 밴드 (사진은 꽉 채워 크롭, 투명 제품컷은 여백 살려 합성)
        band_top, band_height = 700, CARD_SIZE[1] - 700 - 110
        hero_path = self.asset_path(str(plan.get("hero_image") or ""))
        hero_drawn = False
        if hero_path and os.path.exists(hero_path):
            if _has_alpha(hero_path):
                contained = _load_contain(hero_path, (CARD_SIZE[0] - MARGIN * 2, band_height - 40))
                if contained:
                    canvas.alpha_composite(contained, (CARD_SIZE[0] - MARGIN - contained.width, band_top + 20))
                    hero_drawn = True
            else:
                covered = _load_cover(hero_path, (CARD_SIZE[0], band_height))
                if covered:
                    canvas.alpha_composite(covered, (0, band_top))
                    hero_drawn = True
        if not hero_drawn:
            draw = ImageDraw.Draw(canvas)
            draw.rectangle((MARGIN, band_top + 40, CARD_SIZE[0] - MARGIN, band_top + band_height - 40), fill=hex_to_rgb(NAVY_SOFT))
            draw.text((MARGIN + 40, band_top + 120), "ParvoGel", font=load_font(76, "bold"), fill=hex_to_rgb(accent))

        self._footer(canvas, plan, int(card.get("index") or 1), 5, dark=True)
        return canvas

    def _render_card_list(self, card: Dict[str, Any], plan: Dict[str, Any]) -> Image.Image:
        accent = plan.get("accent") or "#10B981"
        canvas = Image.new("RGBA", CARD_SIZE, hex_to_rgb(CREAM) + (255,))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, 0, CARD_SIZE[0], 12), fill=hex_to_rgb(accent))

        draw_paragraph(draw, card["title"], load_font(62, "bold"), (MARGIN, 132), CARD_SIZE[0] - MARGIN * 2, INK, line_spacing=1.2, max_lines=2)
        draw.line((MARGIN, 262, MARGIN + 96, 262), fill=hex_to_rgb(accent), width=6)

        y = 330
        for item in card.get("items") or []:
            draw.ellipse((MARGIN, y + 8, MARGIN + 48, y + 56), fill=hex_to_rgb(accent))
            draw.text((MARGIN + 16, y + 12), "✓", font=load_font(30, "bold"), fill=WHITE)
            y = draw_paragraph(draw, item["head"], load_font(46, "bold"), (MARGIN + 76, y), CARD_SIZE[0] - MARGIN * 2 - 76, INK, line_spacing=1.2, max_lines=2)
            y = draw_paragraph(draw, item["body"], load_font(36), (MARGIN + 76, y + 12), CARD_SIZE[0] - MARGIN * 2 - 76, "#41566B", line_spacing=1.36, max_lines=3)
            y += 104

        self._hint_band(canvas, card.get("hint") or "", plan, dark=False)
        self._footer(canvas, plan, int(card.get("index") or 2), 5, dark=False)
        return canvas

    def _render_card_principle(self, card: Dict[str, Any], plan: Dict[str, Any]) -> Image.Image:
        accent = plan.get("accent") or "#10B981"
        canvas = Image.new("RGBA", CARD_SIZE, hex_to_rgb(NAVY_SOFT) + (255,))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, 0, CARD_SIZE[0], 12), fill=hex_to_rgb(accent))

        bottle = _load_contain(self.asset_path("public/images/bottle_front.png"), (300, 620))
        if bottle:
            self._paste_image(canvas, bottle, (CARD_SIZE[0] - MARGIN - bottle.width, 620, 0, 0), radius=26)

        draw_paragraph(draw, card["title"], load_font(62, "bold"), (MARGIN, 132), CARD_SIZE[0] - MARGIN * 2 - 320, WHITE, line_spacing=1.2, max_lines=2)
        draw.line((MARGIN, 268, MARGIN + 96, 268), fill=hex_to_rgb(accent), width=6)

        y = 336
        for item in card.get("items") or []:
            draw.rectangle((MARGIN, y + 6, MARGIN + 8, y + 132), fill=hex_to_rgb(accent))
            y = draw_paragraph(draw, item["head"], load_font(40, "bold"), (MARGIN + 36, y), CARD_SIZE[0] - MARGIN * 2 - 400, WHITE, line_spacing=1.2, max_lines=2)
            y = draw_paragraph(draw, item["body"], load_font(32), (MARGIN + 36, y + 10), CARD_SIZE[0] - MARGIN * 2 - 400, "#C9D8E6", line_spacing=1.36, max_lines=2)
            y += 52

        self._hint_band(canvas, card.get("hint") or "", plan, dark=True)
        self._footer(canvas, plan, int(card.get("index") or 3), 5, dark=True)
        return canvas

    def _render_card_table(self, card: Dict[str, Any], plan: Dict[str, Any]) -> Image.Image:
        accent = plan.get("accent") or "#10B981"
        canvas = Image.new("RGBA", CARD_SIZE, hex_to_rgb(WHITE) + (255,))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, 0, CARD_SIZE[0], 12), fill=hex_to_rgb(accent))

        draw_paragraph(draw, card["title"], load_font(58, "bold"), (MARGIN, 120), CARD_SIZE[0] - MARGIN * 2, INK, line_spacing=1.15, max_lines=2)

        columns = card.get("columns") or ["반려동물 / 체중", "1일 권장량", "급여 방식"]
        rows = card.get("rows") or []
        table_left, table_right = MARGIN, CARD_SIZE[0] - MARGIN
        col_widths = [int((table_right - table_left) * ratio) for ratio in (0.46, 0.24)]
        col_widths.append(table_right - table_left - sum(col_widths))
        header_font = load_font(30, "bold")
        cell_font = load_font(30)

        y = 300
        row_height = 104
        draw.rounded_rectangle((table_left, y, table_right, y + 74), radius=16, fill=hex_to_rgb(accent))
        x = table_left + 22
        for index, column in enumerate(columns[:3]):
            draw.text((x, y + 20), column, font=header_font, fill=WHITE)
            x += col_widths[index]
        y += 74

        for row_index, row in enumerate(rows):
            if y + row_height > CARD_SIZE[1] - 240:
                break
            if row_index % 2 == 1:
                draw.rectangle((table_left, y, table_right, y + row_height), fill="#F2F6F9")
            x = table_left + 22
            for col_index, cell in enumerate(list(row)[:3]):
                font = cell_font if col_index == 0 else load_font(30, "bold")
                block = wrap_text(_clean(cell), font, col_widths[col_index] - 30)
                for line_index, line in enumerate(block[:2]):
                    draw.text((x, y + 22 + line_index * 38), line, font=font, fill=INK if col_index == 0 else "#1F6F5C")
                x += col_widths[col_index]
            y += row_height
        draw.line((table_left, y, table_right, y), fill="#DCE5EC", width=3)

        draw_paragraph(draw, card.get("footnote") or "", load_font(28), (MARGIN, y + 30), CARD_SIZE[0] - MARGIN * 2, "#5B7080", line_spacing=1.3, max_lines=2)
        self._hint_band(canvas, card.get("hint") or "", plan, dark=False)
        self._footer(canvas, plan, int(card.get("index") or 4), 5, dark=False)
        return canvas

    def _render_card_cta(self, card: Dict[str, Any], plan: Dict[str, Any]) -> Image.Image:
        accent = plan.get("accent") or "#10B981"
        canvas = Image.new("RGBA", CARD_SIZE, hex_to_rgb(NAVY) + (255,))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, 0, CARD_SIZE[0], CARD_SIZE[1]), fill=None)
        draw.rectangle((0, 0, CARD_SIZE[0], 12), fill=hex_to_rgb(accent))

        bottle = _load_contain(self.asset_path("public/images/bottle_group.png"), (560, 700))
        if bottle:
            x = (CARD_SIZE[0] - bottle.width) // 2
            self._paste_image(canvas, bottle, (x, 150, 0, 0), radius=28)

        draw_paragraph(draw, card["title"], load_font(64, "bold"), (MARGIN, 880), CARD_SIZE[0] - MARGIN * 2, WHITE, line_spacing=1.18, max_lines=2)
        draw_paragraph(draw, card.get("body") or "", load_font(38), (MARGIN, 1020), CARD_SIZE[0] - MARGIN * 2, "#D9E4EF", line_spacing=1.3, max_lines=2)
        draw.text((MARGIN, 1100), str(card.get("site") or SITE_LINE), font=load_font(40, "bold"), fill=hex_to_rgb(accent))
        draw_paragraph(draw, card.get("disclaimer") or "", load_font(24), (MARGIN, 1170), CARD_SIZE[0] - MARGIN * 2, "#93A9BD", line_spacing=1.32, max_lines=3)
        return canvas

    def _render_photo_card(self, card: Dict[str, Any], plan: Dict[str, Any]) -> Image.Image:
        """사진+짧은 글 — 원본을 잘라 늘리지 않고 '프레임'에 담아 보여준다."""
        accent = plan.get("accent") or "#10B981"
        canvas = _vertical_gradient(CARD_SIZE, "#FBFAF6", "#EFE9DC").convert("RGBA")
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, 0, CARD_SIZE[0], 10), fill=hex_to_rgb(accent))

        badge_text = "파보겔 ParvoGel"
        badge_font = load_font(30, "bold")
        badge_width = int(text_width(badge_text, badge_font)) + 48
        draw.rounded_rectangle((MARGIN, 92, MARGIN + badge_width, 92 + 58), radius=29, fill=hex_to_rgb(accent))
        draw.text((MARGIN + 24, 92 + 12), badge_text, font=badge_font, fill=WHITE)

        frame_top = 200
        frame_width = CARD_SIZE[0] - MARGIN * 2
        frame_height = 660
        hero_path = self.asset_path(str(card.get("hero") or ""))
        photo = None
        if hero_path and os.path.exists(hero_path):
            contained = _load_contain(hero_path, (frame_width, frame_height))
            if contained and contained.height <= frame_height and contained.width <= frame_width:
                photo = contained
            else:
                photo = _load_cover(hero_path, (frame_width, frame_height))
        if photo is None:
            photo = Image.new("RGBA", (frame_width, frame_height), hex_to_rgb(NAVY_SOFT) + (255,))
        if photo.mode == "RGBA" and photo.getextrema()[3][0] < 250:
            offset_x = MARGIN + (frame_width - photo.width) // 2
            canvas.alpha_composite(photo, (offset_x, frame_top + (frame_height - photo.height) // 2))
            frame_bottom = frame_top + frame_height
        else:
            frame_bottom = frame_top + photo.height
            offset_x = MARGIN + (frame_width - photo.width) // 2
            _rounded_paste(canvas, photo.convert("RGBA"), (offset_x, frame_top, offset_x + photo.width, frame_bottom), radius=40)

        y = draw_paragraph(draw, card["title"], load_font(60, "bold"), (MARGIN, frame_bottom + 56), CARD_SIZE[0] - MARGIN * 2, INK, line_spacing=1.2, max_lines=2)
        y = draw_paragraph(draw, card["body"], load_font(36), (MARGIN, y + 20), CARD_SIZE[0] - MARGIN * 2, "#41566B", line_spacing=1.34, max_lines=2)
        draw.text((MARGIN, CARD_SIZE[1] - 172), SITE_LINE, font=load_font(34, "bold"), fill=hex_to_rgb(accent))
        draw_paragraph(draw, self.disclaimer(), load_font(22), (MARGIN, CARD_SIZE[1] - 122), CARD_SIZE[0] - MARGIN * 2, "#6B7F92", line_spacing=1.28, max_lines=2)
        draw.text((MARGIN, CARD_SIZE[1] - 56), BRAND_LINE, font=load_font(24), fill="#8A9AAB")
        return canvas

    # ── 가드 ────────────────────────────────────────────────────────────
    def _ensure_compliant(self, text: str, context: str = "post") -> str:
        cleaned, _replaced = sanitize_with_rules(text, self.compliance_rules)
        hits = find_rule_violations(cleaned, self.compliance_rules)
        if hits:
            raise ValueError(f"[COMPLIANCE GUARD] {context} 금지 표현 잔존: {hits}")
        return cleaned

    def assert_package_safe(self, package: Dict[str, Any]) -> None:
        """발행 전 최종 가드 — 준법 규칙 + 브랜드 격리 + 링크 위생."""
        blob_parts: List[str] = [
            str(package.get("caption") or ""),
            str(package.get("first_comment") or ""),
            str(package.get("body") or ""),
        ]
        for card in package.get("cards") or []:
            blob_parts.append(json.dumps(card, ensure_ascii=False))
        blob = "\n".join(blob_parts)

        hits = find_rule_violations(blob, self.compliance_rules)
        if hits:
            raise ValueError(f"[COMPLIANCE GUARD] 정적 포스트 금지 표현: {hits}")

        forbidden = ("몬스멕타", "monsmecta", "에스앤제이", "로타갈", "로타겔", "베타콜", "송아지", "자돈", "무료 샘플", "무료샘플", "상비약")
        lowered = blob.lower()
        for token in forbidden:
            if token.lower() in lowered:
                raise ValueError(f"[BRAND GUARD] 정적 포스트에 타 브랜드/정책 토큰 '{token}' 발견")

        # 본문(캡션·피드 글)에는 구매 링크를 넣지 않는다.
        for field in ("caption", "body"):
            if "http" in str(package.get(field) or "").lower():
                raise ValueError(f"[LINK GUARD] '{field}'에 직접 링크가 포함되었습니다(첫 댓글 전용).")

        comment = str(package.get("first_comment") or "")
        if "parvogel.kr" not in comment:
            raise ValueError("[LINK GUARD] 첫 댓글에 공식 홈페이지(parvogel.kr)가 없습니다.")
        for token in ("9690739565", "4876751217"):
            if token not in comment:
                raise ValueError(f"[LINK GUARD] 첫 댓글에 필수 마켓 링크({token})가 없습니다.")
        if "smartstore" in comment.lower() or "스마트스토어" in comment:
            raise ValueError("[LINK GUARD] 일시중지된 스마트스토어 링크가 첫 댓글에 남아 있습니다.")


def _accent_rgba(accent: str) -> Tuple[int, int, int, int]:
    return hex_to_rgb(accent) + (255,)


if __name__ == "__main__":
    from core.static_post_rotation import StaticPostRotation

    rotation = StaticPostRotation()
    day = now_kst().strftime("%A")
    theme = {"Monday": "dog_emergency_2040", "Thursday": "poodle_7day_miracle"}.get(day, "home_first_aid_kit")
    candidates = rotation.ordered_candidates(day, theme_id=theme, post_type="static")
    factory = ParvogelStaticPostFactory()
    package = factory.build_package(candidates[0], {"headline": "새벽 강아지 물설사, 1초 펌프로 준비", "subheadline": "주사기 없이 입가에 톡 — 체내 흡수 0% 장 점막 코팅"}, os.path.join(FACTORY_DIR, "output", "social_cards", "preview"))
    print(json.dumps({k: (v if k != "cards" else [c["kind"] for c in v]) for k, v in package.items()}, ensure_ascii=False, indent=2))
