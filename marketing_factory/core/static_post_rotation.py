#!/usr/bin/env python3
"""
StaticPostRotation — 파보겔 정적 포스트(카드뉴스·사진·텍스트) 요일 로테이션 & 중복 방지 가드

왜 필요한가
- 기존 데일리 파이프라인은 하루 1개 내러티브를 9:16 영상 하나로만 만들어 인스타·페이스북에
  매일 같은 클립을 올렸다(인스타 게시물 24개 전부 릴스).
- 이 모듈은 (요일 → 포맷) 로테이션과 (테마 × 포맷 × 크리에이티브) 21일 재사용 금지,
  캡션 유사도 0.8 초과 금지, 카드 이미지 해시 중복 금지를 담당한다.

설계 원칙
- 결정론적: 같은 날짜·같은 이력이면 항상 같은 후보 순서를 낸다(테스트·재현 가능).
- 실패에 관대: 이력 파일이 없거나 깨져도 로테이션은 계속 돈다(가드만 약해진다).
- 네트워크·파일 생성 없음: 순수 계산 + 이력 JSON 읽기/쓰기만 한다.
"""

import datetime
import json
import os
import sys
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Sequence, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

KST = datetime.timezone(datetime.timedelta(hours=9))

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
PROJECT_DIR = os.path.dirname(FACTORY_DIR)
CONFIG_PATH = os.path.join(FACTORY_DIR, "config", "static_post_rotation.json")
HISTORY_PATH = os.path.join(FACTORY_DIR, "data", "static_post_history.json")

FORMAT_CAROUSEL = "carousel"
FORMAT_PHOTO = "photo"
FORMAT_TEXT = "text"
FORMAT_REEL = "reel"
FORMAT_REST = "rest"

STATIC_FORMATS: Tuple[str, ...] = (FORMAT_CAROUSEL, FORMAT_PHOTO, FORMAT_TEXT)
VALID_FORMATS: Tuple[str, ...] = STATIC_FORMATS + (FORMAT_REEL, FORMAT_REST)

# 포스트 타입 오버라이드(--post-type) 허용값
POST_TYPE_AUTO = "auto"
POST_TYPE_REEL = "reel"
POST_TYPE_STATIC = "static"

DAY_NAMES: Tuple[str, ...] = (
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
)


def now_kst() -> datetime.datetime:
    return datetime.datetime.now(KST)


def _as_datetime(value: Any) -> Optional[datetime.datetime]:
    if isinstance(value, datetime.datetime):
        return value if value.tzinfo else value.replace(tzinfo=KST)
    if isinstance(value, str) and value:
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.datetime.fromisoformat(text)
        except ValueError:
            try:
                parsed = datetime.datetime.strptime(text[:10], "%Y-%m-%d")
            except ValueError:
                return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=KST)
    return None


def load_rotation_config(path: Optional[str] = None) -> Dict[str, Any]:
    """로테이션 설정 로드. 파일이 없거나 깨지면 내장 기본값으로 동작한다."""
    config_path = path or CONFIG_PATH
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {
        "version": "builtin-fallback",
        "repeat_guard_days": 21,
        "caption_similarity_threshold": 0.8,
        "fallback_format": FORMAT_CAROUSEL,
        "schedule": {
            "Monday": {"format": FORMAT_CAROUSEL, "label": "카드뉴스 5장"},
            "Tuesday": {"format": FORMAT_REEL, "label": "릴스"},
            "Wednesday": {"format": FORMAT_PHOTO, "label": "사진+짧은 글"},
            "Thursday": {"format": FORMAT_CAROUSEL, "label": "카드뉴스 5장(오해 편)"},
            "Friday": {"format": FORMAT_REEL, "label": "릴스"},
            "Saturday": {"format": FORMAT_PHOTO, "label": "사진+짧은 글(주말 선택 운영)", "optional": True},
            "Sunday": {"format": FORMAT_REST, "label": "휴식", "optional": True},
        },
        "creatives": {
            FORMAT_CAROUSEL: [
                {"id": "misconception", "accent": "#10B981", "hook_style": "question"},
                {"id": "checklist", "accent": "#F59E0B", "hook_style": "checklist"},
                {"id": "principle", "accent": "#3B82F6", "hook_style": "principle"},
                {"id": "vet_note", "accent": "#8B5CF6", "hook_style": "vet_note"},
            ],
            FORMAT_PHOTO: [
                {"id": "real_home", "accent": "#10B981", "hook_style": "empathy"},
                {"id": "clinical_cut", "accent": "#F59E0B", "hook_style": "story"},
                {"id": "product_cut", "accent": "#3B82F6", "hook_style": "how_to"},
                {"id": "weekend_kit", "accent": "#8B5CF6", "hook_style": "weekend"},
            ],
            FORMAT_TEXT: [
                {"id": "empathy_story", "accent": "#10B981", "hook_style": "empathy"},
                {"id": "fact_check", "accent": "#F59E0B", "hook_style": "principle"},
                {"id": "vet_note", "accent": "#3B82F6", "hook_style": "vet_note"},
            ],
        },
        "hero_pools": {},
        "default_hero_pool": ["public/images/bottle_front.png"],
    }


def _schedule_entry(day_name: str, config: Dict[str, Any]) -> Dict[str, Any]:
    schedule = config.get("schedule") or {}
    entry = schedule.get(day_name) or {}
    if not isinstance(entry, dict):
        entry = {}
    fmt = str(entry.get("format") or config.get("fallback_format") or FORMAT_CAROUSEL).strip().lower()
    if fmt not in VALID_FORMATS:
        fmt = FORMAT_CAROUSEL
    return {
        "format": fmt,
        "label": str(entry.get("label") or fmt),
        "optional": bool(entry.get("optional", False)),
    }


def format_for_day(
    day_name: str,
    config: Optional[Dict[str, Any]] = None,
    post_type: str = POST_TYPE_AUTO,
) -> Dict[str, Any]:
    """요일 → 오늘의 포맷. `post_type`(auto|reel|static)이 오면 그 값을 우선한다.

    - auto: 설정 표를 그대로 따른다.
    - reel: 영상만 발행(기존 동작).
    - static: 정적 포스트 강제. 그 요일 설정이 정적 포맷이면 그대로, 아니면 fallback_format.
    """
    cfg = config or load_rotation_config()
    entry = _schedule_entry(day_name, cfg)
    requested = (post_type or POST_TYPE_AUTO).strip().lower()
    if requested not in (POST_TYPE_AUTO, POST_TYPE_REEL, POST_TYPE_STATIC):
        requested = POST_TYPE_AUTO

    if requested == POST_TYPE_REEL:
        return {"format": FORMAT_REEL, "label": "릴스(강제)", "optional": False, "source": "override"}
    if requested == POST_TYPE_STATIC:
        if entry["format"] in STATIC_FORMATS:
            return {**entry, "source": "override"}
        fallback = str(cfg.get("fallback_format") or FORMAT_CAROUSEL).lower()
        if fallback not in STATIC_FORMATS:
            fallback = FORMAT_CAROUSEL
        return {"format": fallback, "label": f"{fallback}(강제)", "optional": False, "source": "override"}

    return {**entry, "source": "config"}


def load_history(path: Optional[str] = None) -> Dict[str, Any]:
    history_path = path or HISTORY_PATH
    try:
        with open(history_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            data["entries"] = [e for e in data["entries"] if isinstance(e, dict)]
            return data
    except (OSError, ValueError):
        pass
    return {"version": 1, "entries": []}


def save_history(history: Dict[str, Any], path: Optional[str] = None) -> None:
    history_path = path or HISTORY_PATH
    os.makedirs(os.path.dirname(history_path), exist_ok=True)
    payload = dict(history or {})
    payload.setdefault("version", 1)
    payload["entries"] = list(payload.get("entries") or [])
    payload["updated_at"] = now_kst().isoformat()
    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def entry_key(theme_id: str, format_id: str, creative_id: str) -> str:
    return f"{theme_id}|{format_id}|{creative_id}"


def recent_entries(history: Dict[str, Any], now: Optional[Any] = None, days: int = 21) -> List[Dict[str, Any]]:
    reference = _as_datetime(now) or now_kst()
    cutoff = reference - datetime.timedelta(days=max(int(days), 1))
    kept: List[Dict[str, Any]] = []
    for entry in (history or {}).get("entries", []) or []:
        stamp = _as_datetime(entry.get("date") or entry.get("published_at"))
        if stamp is None:
            continue
        if cutoff <= stamp <= reference + datetime.timedelta(days=1):
            kept.append(entry)
    return kept


def is_rest_entry(entry: Dict[str, Any]) -> bool:
    """휴식/릴스 요일이면 정적 포스트를 만들지 않는다."""
    return str(entry.get("format") or "").lower() not in STATIC_FORMATS


def hero_pool(theme_id: str, config: Dict[str, Any]) -> List[str]:
    pools = config.get("hero_pools") or {}
    pool = pools.get(theme_id) or config.get("default_hero_pool") or []
    return [str(p) for p in pool if str(p).strip()]


def creatives_for_format(format_id: str, config: Dict[str, Any]) -> List[Dict[str, Any]]:
    creatives = (config.get("creatives") or {}).get(format_id) or []
    cleaned: List[Dict[str, Any]] = []
    for item in creatives:
        if isinstance(item, dict) and str(item.get("id") or "").strip():
            cleaned.append(
                {
                    "id": str(item["id"]).strip(),
                    "label": str(item.get("label") or item["id"]),
                    "accent": str(item.get("accent") or "#10B981"),
                    "hook_style": str(item.get("hook_style") or "empathy"),
                }
            )
    if cleaned:
        return cleaned
    return [{"id": "default", "label": format_id, "accent": "#10B981", "hook_style": "empathy"}]


def caption_similarity(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left.strip(), right.strip()).ratio()


class StaticPostRotation:
    """요일 로테이션 + 21일 중복 방지 가드."""

    def __init__(
        self,
        config_path: Optional[str] = None,
        history_path: Optional[str] = None,
        now: Optional[Any] = None,
    ):
        self.config_path = config_path
        self.history_path = history_path
        self.config = load_rotation_config(config_path)
        self.history = load_history(history_path)
        self.now = _as_datetime(now) or now_kst()
        self.guard_days = int(self.config.get("repeat_guard_days") or 21)
        self.similarity_threshold = float(self.config.get("caption_similarity_threshold") or 0.8)

    # ── 로테이션 ────────────────────────────────────────────────────────
    def format_for_day(self, day_name: str, post_type: str = POST_TYPE_AUTO) -> Dict[str, Any]:
        return format_for_day(day_name, self.config, post_type)

    def ordered_candidates(
        self,
        day_name: str,
        date: Optional[Any] = None,
        post_type: str = POST_TYPE_AUTO,
        theme_id: str = "",
    ) -> List[Dict[str, Any]]:
        """오늘 쓸 수 있는 (크리에이티브 × 히어로 이미지) 후보를 결정론적 순서로 돌려준다.

        최근 `repeat_guard_days`일에 이미 쓴 (테마×포맷×크리에이티브) 조합은 뒤로 밀린다.
        전부 소진되면 오래된 것부터 다시 쓰도록 정렬해 파이프라인을 멈추지 않는다.
        """
        entry = self.format_for_day(day_name, post_type)
        if is_rest_entry(entry):
            return []

        stamp = _as_datetime(date) or self.now
        theme = theme_id or ""
        recent = recent_entries(self.history, stamp, self.guard_days)
        used_at: Dict[str, datetime.datetime] = {}
        for item in recent:
            key = entry_key(
                str(item.get("theme_id") or ""),
                str(item.get("format") or ""),
                str(item.get("creative_id") or ""),
            )
            when = _as_datetime(item.get("date") or item.get("published_at"))
            if when and (key not in used_at or when > used_at[key]):
                used_at[key] = when

        pool = hero_pool(theme, self.config)
        if not pool:
            pool = [""]
        creatives = creatives_for_format(entry["format"], self.config)

        # 날짜별로 시작 크리에이티브를 밀어 같은 요일이 매주 같은 것으로 고정되지 않게 한다.
        day_offset = (stamp.date().toordinal() + DAY_NAMES.index(day_name) * 3) % len(creatives)
        rotated = creatives[day_offset:] + creatives[:day_offset]

        fresh: List[Dict[str, Any]] = []
        recycled: List[Tuple[datetime.datetime, Dict[str, Any]]] = []
        for position, creative in enumerate(rotated):
            key = entry_key(theme, entry["format"], creative["id"])
            hero = pool[position % len(pool)]
            plan = {
                "date": stamp.strftime("%Y-%m-%d"),
                "day": day_name,
                "format": entry["format"],
                "format_label": entry["label"],
                "optional": entry["optional"],
                "theme_id": theme,
                "creative_id": creative["id"],
                "creative_label": creative["label"],
                "accent": creative["accent"],
                "hook_style": creative["hook_style"],
                "hero_image": hero,
                "rotation_key": key,
            }
            if key in used_at:
                recycled.append((used_at[key], plan))
            else:
                fresh.append(plan)

        recycled.sort(key=lambda pair: pair[0])
        return fresh + [plan for _when, plan in recycled]

    # ── 가드 ────────────────────────────────────────────────────────────
    def is_repeat(self, plan: Dict[str, Any]) -> bool:
        recent = recent_entries(self.history, _as_datetime(plan.get("date")) or self.now, self.guard_days)
        key = plan.get("rotation_key") or entry_key(
            str(plan.get("theme_id") or ""), str(plan.get("format") or ""), str(plan.get("creative_id") or "")
        )
        for item in recent:
            if entry_key(
                str(item.get("theme_id") or ""),
                str(item.get("format") or ""),
                str(item.get("creative_id") or ""),
            ) == key:
                return True
        return False

    def caption_conflict(self, caption: str, plan: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """최근 21일 캡션과 유사도가 임계값을 넘으면 사유 문자열을 돌려준다."""
        reference = _as_datetime((plan or {}).get("date")) or self.now
        for item in recent_entries(self.history, reference, self.guard_days):
            previous = str(item.get("caption") or "")
            if not previous:
                continue
            score = caption_similarity(caption, previous)
            if score > self.similarity_threshold:
                return f"caption_similarity {score:.2f} > {self.similarity_threshold} ({item.get('date')})"
        return None

    def image_conflict(self, image_hashes: Sequence[str], plan: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """최근 21일 카드 이미지 해시와 겹치면 사유 문자열을 돌려준다."""
        reference = _as_datetime((plan or {}).get("date")) or self.now
        recent_hashes: Dict[str, str] = {}
        for item in recent_entries(self.history, reference, self.guard_days):
            for digest in item.get("image_hashes") or []:
                recent_hashes[str(digest)] = str(item.get("date") or "")
        for digest in image_hashes or []:
            if str(digest) in recent_hashes:
                return f"image_hash duplicate ({recent_hashes[str(digest)]})"
        return None

    # ── 이력 기록 ────────────────────────────────────────────────────────
    def record(
        self,
        plan: Dict[str, Any],
        caption: str = "",
        image_hashes: Optional[Sequence[str]] = None,
        channels: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        entry = {
            "date": str(plan.get("date") or self.now.strftime("%Y-%m-%d")),
            "published_at": now_kst().isoformat(),
            "day": plan.get("day"),
            "theme_id": plan.get("theme_id"),
            "format": plan.get("format"),
            "creative_id": plan.get("creative_id"),
            "rotation_key": plan.get("rotation_key")
            or entry_key(str(plan.get("theme_id") or ""), str(plan.get("format") or ""), str(plan.get("creative_id") or "")),
            "hero_image": plan.get("hero_image"),
            "caption": caption,
            "image_hashes": [str(h) for h in (image_hashes or [])],
            "channels": dict(channels or {}),
        }
        self.history.setdefault("entries", []).append(entry)
        # 90일이 지난 기록은 잘라낸다(가드는 21일만 본다).
        cutoff = self.now - datetime.timedelta(days=90)
        self.history["entries"] = [
            item
            for item in self.history["entries"]
            if (_as_datetime(item.get("date") or item.get("published_at")) or self.now) >= cutoff
        ]
        save_history(self.history, self.history_path)
        return entry


if __name__ == "__main__":
    rotation = StaticPostRotation()
    day = now_kst().strftime("%A")
    print(f"[rotation] {day} → {rotation.format_for_day(day)}")
    for candidate in rotation.ordered_candidates(day, theme_id="dog_emergency_2040"):
        print("  •", candidate["rotation_key"], "|", candidate["hero_image"])
