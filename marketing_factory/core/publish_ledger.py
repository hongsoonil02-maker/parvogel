#!/usr/bin/env python3
"""
Publish Ledger — 날짜+채널 발행 결과의 영속 저장소 (Firestore).

GitHub Actions cache는 만료·유실될 수 있어 중복 발행 방지의 단일 근거로
쓰기에는 부족하다. 이 모듈은 발행 장부를 Firestore
`marketing_publish_ledger/{YYYY-MM-DD}` 문서에 병합 저장한다.

- 성공(SUCCESS) 상태는 이후 실패/스킵 기록으로 덮어쓰지 않는다.
- Firebase 자격 증명이 없으면 조용히 False/None을 반환하고
  호출자는 로컬 장부(cache)로 폴백한다.
"""

import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
if FACTORY_DIR not in sys.path:
    sys.path.insert(0, FACTORY_DIR)

COLLECTION = "marketing_publish_ledger"


def _db():
    try:
        from core import firestore_client
        return firestore_client.get_firestore_client()
    except Exception:
        return None


def merge_publish_results(
    existing: Dict[str, Any], incoming: Dict[str, Any]
) -> Dict[str, Any]:
    """채널별 결과를 병합한다. 기존 SUCCESS는 절대 강등하지 않는다."""
    merged = dict(existing or {})
    for channel, status in (incoming or {}).items():
        current = str(merged.get(channel, ""))
        if current.startswith("SUCCESS") and not str(status).startswith("SUCCESS"):
            continue
        merged[channel] = status
    return merged


def load_remote_entry(date_str: str) -> Optional[Dict[str, Any]]:
    db = _db()
    if db is None or not date_str:
        return None
    try:
        snapshot = db.collection(COLLECTION).document(date_str).get()
        if not snapshot.exists:
            return None
        data = snapshot.to_dict() or {}
        data.setdefault("date", date_str)
        return data
    except Exception as exc:
        print(f"[publish_ledger] Load failed for {date_str}: {exc}")
        return None


def save_remote_entry(entry: Dict[str, Any]) -> bool:
    db = _db()
    date_str = str((entry or {}).get("date") or "").strip()
    if db is None or not date_str:
        return False
    try:
        ref = db.collection(COLLECTION).document(date_str)
        snapshot = ref.get()
        existing = snapshot.to_dict() if snapshot.exists else {}
        payload = dict(entry)
        payload["publish_results"] = merge_publish_results(
            (existing or {}).get("publish_results", {}),
            entry.get("publish_results", {}),
        )
        live_urls = dict((existing or {}).get("live_urls", {}) or {})
        live_urls.update(entry.get("live_urls", {}) or {})
        payload["live_urls"] = live_urls
        payload["updatedAt"] = datetime.now(timezone.utc)
        ref.set(payload, merge=True)
        print(f"[publish_ledger] Saved {date_str} -> Firestore")
        return True
    except Exception as exc:
        print(f"[publish_ledger] Save failed for {date_str}: {exc}")
        return False
