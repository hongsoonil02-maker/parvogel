#!/usr/bin/env python3
"""
Bluesky Marketing Adapter — AT Protocol 공식 포스팅
- 트위터(X) API 크레딧 제한 대안으로 글로벌 탈중앙 소셜 피드 즉시 자동 발행
- 브랜드 교차오염 차단 (2026-12-14): 퀀트랩(100-Bagger Quant Lab)의 개인 블루스카이
  계정 `hongsoonil02.bsky.social` 으로는 파보겔(한국아그로) 콘텐츠를 절대 발행하지 않는다.
  핸들이 금지 목록에 걸리면 AT Protocol 네트워크 호출 전에 차단하고 False를 돌려준다.
"""

import datetime
import json
import os
from typing import Any, Dict, Optional, Tuple

import requests

from .base_adapter import BaseMarketingAdapter

# ── 브랜드 격리: 파보겔 트랙에서 절대 쓰면 안 되는 블루스카이 핸들 ──────────────
# 홍순일님 개인 퀀트 계정(표시명 "Quant Lab"). 여기로 파보겔 광고가 나가면 교차오염.
FORBIDDEN_HANDLES: Tuple[str, ...] = (
    "hongsoonil02.bsky.social",
)
# 핸들에 아래 문자열이 들어가면 퀀트랩/100Bagger 계정으로 간주한다(구분자 무시).
FORBIDDEN_HANDLE_TOKENS: Tuple[str, ...] = (
    "100bagger",
    "quantlab",
)

REGISTRY_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "config",
    "brand_isolation_registry.json",
)


class BlueskyBrandIsolationError(RuntimeError):
    """파보겔 트랙이 아닌(퀀트랩 개인) 블루스카이 핸들로 발행을 시도했을 때 발생."""


def normalize_handle(handle: Optional[str]) -> str:
    """'@HongSoonIl02.BSky.Social' → 'hongsoonil02.bsky.social'."""
    normalized = (handle or "").strip().lower()
    return normalized[1:] if normalized.startswith("@") else normalized


def _compact(text: str) -> str:
    """구분자('.', '-', '_', 공백)를 지운 비교용 문자열."""
    return "".join(ch for ch in text if ch.isalnum())


def _load_registry_policy() -> Dict[str, Any]:
    """brand_isolation_registry.json 의 policy.bluesky_handle_denylist (없으면 빈 dict)."""
    try:
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            registry = json.load(f)
    except (OSError, ValueError):
        return {}
    policy = registry.get("policy", {}) or {}
    denylist = policy.get("bluesky_handle_denylist", {}) or {}
    return denylist if isinstance(denylist, dict) else {}


def forbidden_handles() -> Tuple[str, ...]:
    """코드 상수 + 레지스트리 금지 핸들 (레지스트리는 추가만 가능, 코드 상수는 불변)."""
    handles = {normalize_handle(h) for h in FORBIDDEN_HANDLES}
    for handle in _load_registry_policy().get("exact_handles", []) or []:
        handles.add(normalize_handle(handle))
    return tuple(sorted(h for h in handles if h))


def forbidden_tokens() -> Tuple[str, ...]:
    tokens = {t.lower() for t in FORBIDDEN_HANDLE_TOKENS}
    for token in _load_registry_policy().get("substrings", []) or []:
        tokens.add(str(token).lower())
    return tuple(sorted(t for t in tokens if t))


def target_parvogel_handle() -> Optional[str]:
    """레지스트리가 선언한 파보겔 전용 블루스카이 핸들(참고용, 차단 기준은 아님)."""
    try:
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            registry = json.load(f)
    except (OSError, ValueError):
        return None
    track = (registry.get("two_track_channels", {}) or {}).get("TRACK_2_PARVOGEL_AGRO", {}) or {}
    handle = ((track.get("channels", {}) or {}).get("bluesky", {}) or {}).get("handle")
    return handle if isinstance(handle, str) and handle.strip() else None


def bluesky_handle_violation(handle: Optional[str]) -> Optional[str]:
    """금지 핸들이면 사유 문자열, 정상(또는 미설정)이면 None."""
    normalized = normalize_handle(handle)
    if not normalized:
        return None
    for forbidden in forbidden_handles():
        if normalized == forbidden:
            return (
                f"'{normalized}' is the Quant Lab / 100-Bagger personal Bluesky account. "
                "Parvogel (Korea Agro) content must never be published there."
            )
    compact = _compact(normalized)
    for token in forbidden_tokens():
        if _compact(token) and _compact(token) in compact:
            return (
                f"'{normalized}' carries the reserved Quant Lab token '{token}'. "
                "Use the Parvogel-dedicated Bluesky account instead."
            )
    return None


def assert_parvogel_handle(handle: Optional[str]) -> str:
    """금지 핸들이면 예외, 아니면 정규화된 핸들을 돌려준다."""
    reason = bluesky_handle_violation(handle)
    if reason:
        raise BlueskyBrandIsolationError(reason)
    return normalize_handle(handle)


class BlueskyAdapter(BaseMarketingAdapter):
    name = "Bluesky"

    def __init__(self):
        self.last_result: Dict[str, Any] = {}
        self.blocked_reason: Optional[str] = None

    def _guard(self) -> bool:
        """True = 발행 진행 가능, False = 브랜드 교차오염으로 차단(네트워크 호출 없음)."""
        handle = os.getenv("BLUESKY_HANDLE")
        reason = bluesky_handle_violation(handle)
        if reason:
            self.blocked_reason = reason
            self.last_result = {
                "blocked": True,
                "reason": reason,
                "handle": normalize_handle(handle),
            }
            print(f"[BLOCKED] Bluesky brand-isolation guard: {reason}")
            print(
                "[BLOCKED] 파보겔(한국아그로) 트랙은 퀀트랩 개인 블루스카이 계정에 발행할 수 없습니다. "
                "BLUESKY_HANDLE 시크릿을 파보겔 전용 계정으로 교체하세요."
            )
            return False

        target = target_parvogel_handle()
        if target and normalize_handle(handle) and normalize_handle(target) != normalize_handle(handle):
            print(
                f"[WARN] Bluesky handle '{normalize_handle(handle)}' differs from the registry "
                f"target '{target}'. 파보겔 전용 계정인지 확인하세요."
            )
        self.blocked_reason = None
        return True

    def validate_config(self) -> bool:
        if not self._guard():
            return False
        return bool(
            os.getenv("BLUESKY_HANDLE")
            and os.getenv("BLUESKY_PASSWORD")
        )

    def publish(self, content_data: Dict[str, Any]) -> bool:
        # 0. 브랜드 격리 가드 — 퀀트랩 계정이면 여기서 끝난다(로그인 시도조차 하지 않음).
        if not self._guard():
            return False

        handle = os.getenv("BLUESKY_HANDLE")
        password = os.getenv("BLUESKY_PASSWORD")
        if not handle or not password:
            print("[SKIP] Bluesky credentials not configured (BLUESKY_HANDLE / BLUESKY_PASSWORD).")
            return False

        # 1. 세션 생성
        sess_url = "https://bsky.social/xrpc/com.atproto.server.createSession"
        try:
            sess_resp = requests.post(sess_url, json={"identifier": handle, "password": password}, timeout=10)
            if sess_resp.status_code != 200:
                print(f"[FAIL] Bluesky login failed: {sess_resp.status_code}")
                return False
            sess_data = sess_resp.json()
            access_jwt = sess_data.get("accessJwt")
            did = sess_data.get("did")
        except Exception as e:
            print(f"[EXCEPTION] Bluesky login: {e}")
            return False

        # 2. 포스트 본문 생성
        links = content_data.get("links", {})
        smartstore = links.get("smartstore", "https://smartstore.naver.com/petschury/products/13718496355")
        if content_data.get("bluesky_text"):
            post_text = content_data["bluesky_text"][:300]
        else:
            post_text = f"""🐾 [파보겔 임상 실화] 55일령 아기 강아지 급성 장염 7일 완치

- 주사기 없이 1초 펌프로 스트레스 제로 급여
- 1-deoxinojirimycin 특허 성분 & 장 점막 코팅
- 3일 만에 그릇까지 싹싹 핥아먹는 기적의 식욕 회복!

🛒 스마트스토어/쿠팡 정식 입점:
{smartstore}"""[:300]

        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        post_record = {
            "$type": "app.bsky.feed.post",
            "text": post_text,
            "createdAt": now_iso
        }

        # 3. 레코드 생성 (포스팅)
        create_url = "https://bsky.social/xrpc/com.atproto.repo.createRecord"
        headers = {"Authorization": f"Bearer {access_jwt}"}
        payload = {
            "repo": did,
            "collection": "app.bsky.feed.post",
            "record": post_record
        }

        try:
            resp = requests.post(create_url, json=payload, headers=headers, timeout=10)
            if resp.status_code in [200, 201]:
                uri = resp.json().get("uri", "")
                self.last_result = {"uri": uri}
                print(f"[SUCCESS] Bluesky Post published (URI: {uri})")
                return True
            else:
                print(f"[FAIL] Bluesky post error: {resp.status_code} - {resp.text[:200]}")
        except Exception as e:
            print(f"[EXCEPTION] Bluesky publish: {e}")
        return False
