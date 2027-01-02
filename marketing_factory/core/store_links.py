#!/usr/bin/env python3
"""
StoreLinks — 파보겔 공식 판매처 단일 소스(Single Source of Truth) 로더

`marketing_factory/config/channels_config.json`만 읽어 스토어 링크를 제공한다.
생성기·가드·오케스트레이터가 각자 URL 사본을 들고 있다가 한 곳만 갱신되어
죽은 링크가 발행되는 사고(P0-2)를 막기 위한 모듈.

- 네이버 스마트스토어는 2026-12-14 00:00 KST에 폐쇄됐고 2027-01-15 새 이름으로 재오픈 예정이므로,
  기본 구매 동선은 카카오톡 쇼핑하기·쿠팡·G마켓 + 공식 홈페이지로 구성한다.
  재오픈 전까지 smartstore_url은 비워 두며, 새 스토어 주소가 확정되면 채운다.
- 죽은 상품 ID(koreaagro/11119190020, coupang/8454837497)와 폐쇄된 petschury 스토어는
  LEGACY_DEAD_URL_TOKENS로 선언해 발행 전 가드에서 차단한다.
"""

import datetime
import json
import os
from typing import Any, Dict, List, Optional, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
PROJECT_DIR = os.path.dirname(FACTORY_DIR)
CONFIG_PATH = os.path.join(FACTORY_DIR, "config", "channels_config.json")

KST = datetime.timezone(datetime.timedelta(hours=9))
NAVER_PAUSE_START_KST = datetime.datetime(2026, 12, 14, 0, 0, 0, tzinfo=KST)
NAVER_REOPEN_DATE_KST = datetime.datetime(2027, 1, 15, 0, 0, 0, tzinfo=KST)

# (key, 표시 이름, channels_config 키) — 노출 순서
STORE_CHANNELS: Tuple[Tuple[str, str, str], ...] = (
    ("kakao", "카카오톡 쇼핑하기", "kakao_store_url"),
    ("coupang", "쿠팡", "coupang_url"),
    ("gmarket", "G마켓", "gmarket_url"),
    ("auction", "옥션", "auction_url"),
    ("elevenst", "11번가", "elevenst_url"),
    ("toss", "토스쇼핑", "toss_url"),
    ("smartstore", "네이버 스마트스토어", "smartstore_url"),
)

# 일시중지 기간에도 항상 살아 있는 기본 구매 동선 (카카오 1순위)
DEFAULT_STORE_KEYS: Tuple[str, ...] = ("kakao", "coupang", "gmarket")

# 삭제·교체된 과거 상품 URL 조각 — 어떤 발행물에도 남으면 안 된다.
LEGACY_DEAD_URL_TOKENS: Tuple[str, ...] = (
    "koreaagro/products/11119190020",
    "vp/products/8454837497",
    "smartstore.naver.com/petschury",
)

# 일시중지 기간에 발행물에서 지워야 하는 스마트스토어 흔적(링크 키·문구·도메인)
PAUSED_STORE_LINK_KEYS: Tuple[str, ...] = ("smartstore", "smartstore_url")
PAUSED_STORE_TEXT_MARKERS: Tuple[str, ...] = (
    "smartstore.naver.com",
    "스마트스토어",
)


def load_channels_config(path: Optional[str] = None) -> Dict[str, Any]:
    """channels_config.json을 읽는다. 파일이 없으면 명시적으로 실패한다."""
    config_path = path or CONFIG_PATH
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"[STORE LINKS] channels_config.json not found: {config_path}")
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def is_before_smartstore_reopen(now: Optional[datetime.datetime] = None) -> bool:
    """스마트스토어 재오픈 예정일(2027-01-15 00:00 KST) 이전인지 판정한다."""
    current = now or datetime.datetime.now(KST)
    if current.tzinfo is None:
        current = current.replace(tzinfo=KST)
    return current < NAVER_REOPEN_DATE_KST


def is_smartstore_url(text: str) -> bool:
    """문자열에 스마트스토어 URL 또는 표기가 포함되어 있는지 판정한다."""
    lowered = (text or "").lower()
    return any(marker.lower() in lowered for marker in PAUSED_STORE_TEXT_MARKERS)


def is_naver_store_paused(
    now: Optional[datetime.datetime] = None,
    path: Optional[str] = None,
) -> bool:
    """src/config/storeLinks.js의 isNaverStorePaused와 동일한 판정 + 2027-01-15 재오픈 가드."""
    current = now or datetime.datetime.now(KST)
    if current.tzinfo is None:
        current = current.replace(tzinfo=KST)
    if current < NAVER_PAUSE_START_KST:
        return False
    if current < NAVER_REOPEN_DATE_KST:
        return True
    try:
        return not bool(get_store_links(path).get("smartstore"))
    except Exception:
        return True


def get_store_links(path: Optional[str] = None) -> Dict[str, str]:
    """{'site': ..., 'kakao': ..., 'coupang': ...} 형태의 정규화된 링크 맵."""
    cfg = load_channels_config(path)
    links: Dict[str, str] = {"site": str(cfg.get("site_landing_url") or "").strip()}
    for key, _label, config_key in STORE_CHANNELS:
        links[key] = str(cfg.get(config_key) or "").strip()
    return links


def active_store_channels(
    now: Optional[datetime.datetime] = None,
    path: Optional[str] = None,
) -> List[Tuple[str, str, str]]:
    """지금 살아 있는 판매 채널만 (key, 표시 이름, URL)로 반환한다."""
    links = get_store_links(path)
    paused = is_naver_store_paused(now, path)
    channels: List[Tuple[str, str, str]] = []
    for key, label, _config_key in STORE_CHANNELS:
        url = links.get(key, "")
        if not url:
            continue
        if key == "smartstore" and paused:
            continue
        channels.append((key, label, url))
    return channels


def default_purchase_channels(
    now: Optional[datetime.datetime] = None,
    path: Optional[str] = None,
) -> List[Tuple[str, str, str]]:
    """발행물 기본 노출 순서(카카오 → 쿠팡 → G마켓). 설정에 없으면 살아 있는 채널로 대체."""
    available = {key: (key, label, url) for key, label, url in active_store_channels(now, path)}
    selected = [available[k] for k in DEFAULT_STORE_KEYS if k in available]
    if not selected:
        selected = list(available.values())
    return selected


def format_store_lines(
    now: Optional[datetime.datetime] = None,
    path: Optional[str] = None,
    include_site: bool = True,
) -> List[str]:
    """고정댓글·인플루언서 메일용 '▶ 라벨: URL' 라인 목록."""
    lines: List[str] = []
    links = get_store_links(path)
    if include_site and links.get("site"):
        lines.append(f"▶ 공식 홈페이지: {links['site']}")
    for _key, label, url in default_purchase_channels(now, path):
        lines.append(f"▶ {label}: {url}")
    return lines


def strip_paused_store_references(
    links: Optional[Dict[str, str]],
    body: str = "",
    now: Optional[datetime.datetime] = None,
) -> Tuple[Dict[str, str], str]:
    """네이버 스마트스토어 일시중지 기간에는 링크 맵과 본문에서 스마트스토어 노출을 제거한다.

    이미 생성돼 큐에 쌓인 원고를 12/14 이후에 발행해도 일시중지된 스토어 링크가
    나가지 않도록 하기 위한 발행 직전 정화(sanitize) 헬퍼.
    """
    clean_links = dict(links or {})
    clean_body = body or ""
    if not is_naver_store_paused(now):
        return clean_links, clean_body

    for key in PAUSED_STORE_LINK_KEYS:
        clean_links.pop(key, None)

    kept_lines = [
        line
        for line in clean_body.split("\n")
        if not any(marker in line for marker in PAUSED_STORE_TEXT_MARKERS)
    ]
    return clean_links, "\n".join(kept_lines)


def assert_store_links_sane(path: Optional[str] = None) -> None:
    """설정 자체가 죽은 URL을 가리키지 않는지 확인한다(발행 전 가드용)."""
    cfg = load_channels_config(path)
    blob = json.dumps(cfg, ensure_ascii=False)
    for token in LEGACY_DEAD_URL_TOKENS:
        if token in blob:
            raise ValueError(f"[STORE LINKS] Dead product URL configured in channels_config.json: {token}")


if __name__ == "__main__":
    print(json.dumps({
        "site": get_store_links()["site"],
        "active_channels": active_store_channels(),
        "naver_paused": is_naver_store_paused(),
    }, ensure_ascii=False, indent=2))
