#!/usr/bin/env python3
"""
Naver Queue Sync — 네이버 블로그 발행 대기열의 Firestore(`naver_queue`) 동기화 모듈

P0-1: GitHub Actions(클라우드)에서 생성된 네이버 블로그 원고를 로컬 Windows PC 워커가
가져갈 수 있도록, 로컬 파일(`data/marketing_queue.json`)과 Firestore 컬렉션(`naver_queue`)을
함께 유지한다.

- 클라우드: `push_post_to_firestore()`가 새 `PENDING` 원고를 `naver_queue`에 upsert 한다.
  문서 ID는 `{날짜}_{테마슬러그}`로 결정적(deterministic)이라 같은 원고가 여러 번 push 되어도
  중복 문서가 생기지 않는다.
- 로컬 워커: `fetch_by_status("PENDING")`으로 대기 원고를 가져오고 발행 결과를
  `mark_published()` / `mark_failed()` / `mark_retryable()`로 되돌려 쓴다.
- Firebase 자격 증명이 없으면 모든 함수가 조용히 `False`/`[]`를 반환한다(로컬 큐 폴백 유지).

문서 스키마
    id            원고 ID (marketing_queue.json의 8자리 id)
    title, body   발행 본문
    links         채널 링크 맵 (paused 스토어는 push 시 제거됨)
    tags          해시태그 목록
    target_brand, product_id, day
    status        PENDING | PUBLISHED | FAILED
    createdAt / updatedAt (UTC datetime)
    attempts      발행 시도 횟수
    lastError, errorKind  (SESSION_EXPIRED | PUBLISH_FAILED)
    postUrl, publishedAt  (PUBLISHED 시)
    source        "marketing_factory"
"""

import hashlib
import os
import re
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
if FACTORY_DIR not in sys.path:
    sys.path.insert(0, FACTORY_DIR)

from core import firestore_client  # noqa: E402

COLLECTION = "naver_queue"
CHANNEL_COLLECTIONS = {
    "Naver_Blog": "naver_queue",
    "Threads": "threads_queue",
}
STATUS_PENDING = "PENDING"
STATUS_PUBLISHED = "PUBLISHED"
STATUS_FAILED = "FAILED"

ERROR_SESSION_EXPIRED = "SESSION_EXPIRED"
ERROR_PUBLISH_FAILED = "PUBLISH_FAILED"


# --------------------------------------------------------------------------- #
# 문서 ID / payload
# --------------------------------------------------------------------------- #
def _as_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except Exception:
            return None
    return None


def _date_part(item: Dict[str, Any], now: Optional[datetime] = None) -> str:
    created = _as_datetime(item.get("createdAt"))
    if created is None:
        created = now or datetime.now(timezone.utc)
    return created.astimezone(timezone.utc).strftime("%Y-%m-%d")


def _slug_from_item(item: Dict[str, Any]) -> str:
    """테마 ID → UTM content → 제목 해시 순으로 결정적 슬러그를 만든다."""
    theme = str(item.get("theme_id") or item.get("slug") or "").strip()
    if theme:
        slug = re.sub(r"[^a-z0-9]+", "-", theme.lower()).strip("-")
        if slug:
            return slug[:40]

    links = item.get("links") or {}
    for value in links.values():
        if not isinstance(value, str):
            continue
        match = re.search(r"[?&]utm_content=([A-Za-z0-9_\-]+)", value)
        if match:
            slug = re.sub(r"[^a-z0-9]+", "-", match.group(1).lower()).strip("-")
            if slug:
                return slug[:40]

    title = str(item.get("title") or "")
    digest = hashlib.sha1(title.encode("utf-8")).hexdigest()[:10]
    return f"post-{digest}"


def build_doc_id(item: Dict[str, Any], now: Optional[datetime] = None) -> str:
    """`{YYYY-MM-DD}_{슬러그}` — 날짜+슬러그 기준 중복 제거용 결정적 문서 ID."""
    return f"{_date_part(item, now)}_{_slug_from_item(item)}"


def build_document(item: Dict[str, Any], now: Optional[datetime] = None) -> Dict[str, Any]:
    """로컬 큐 아이템을 Firestore 문서 페이로드로 변환한다."""
    from core.store_links import strip_paused_store_references

    links, body = strip_paused_store_references(item.get("links") or {}, item.get("body") or "")
    created = _as_datetime(item.get("createdAt")) or (now or datetime.now(timezone.utc))
    status = str(item.get("status") or STATUS_PENDING).upper()
    doc: Dict[str, Any] = {
        "id": item.get("id"),
        "title": item.get("title") or "",
        "body": body,
        "links": links,
        "tags": item.get("tags") or [],
        "channel": item.get("channel") or "Naver_Blog",
        "target_brand": item.get("target_brand") or "KOREA_AGRO",
        "product_id": item.get("product_id") or "PARVOGEL_D2C",
        "day": item.get("day"),
        "status": status,
        "createdAt": created,
        "updatedAt": datetime.now(timezone.utc),
        "attempts": int(item.get("attempts") or 0),
        "source": "marketing_factory",
    }
    if item.get("lastError"):
        doc["lastError"] = str(item["lastError"])[:1000]
    if item.get("errorKind"):
        doc["errorKind"] = item["errorKind"]
    if item.get("postUrl"):
        doc["postUrl"] = item["postUrl"]
    return doc


# --------------------------------------------------------------------------- #
# 쓰기
# --------------------------------------------------------------------------- #
def push_post_to_firestore(item: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    """대기 원고 1건을 `naver_queue`에 upsert(중복 없이) 한다. 실패해도 로컬 큐는 유지."""
    db = firestore_client.get_firestore_client()
    if db is None:
        return False
    if str(item.get("product_id") or "PARVOGEL_D2C") != "PARVOGEL_D2C":
        # 파보겔 B2C 네이버 블로그 큐만 동기화한다(타 제품/브랜드 격리).
        return False
    channel = str(item.get("channel") or "Naver_Blog")
    collection = CHANNEL_COLLECTIONS.get(channel)
    if not collection:
        # 알 수 없는 채널 본문이 네이버 블로그 대기열로 섞이지 않도록 한다.
        return False

    doc_id = build_doc_id(item, now)
    if channel != "Naver_Blog":
        doc_id = f"{channel.lower()}_{doc_id}"
    payload = build_document(item, now)
    try:
        ref = db.collection(collection).document(doc_id)
        snapshot = ref.get()
        if snapshot.exists:
            current = snapshot.to_dict() or {}
            if current.get("status") == STATUS_PUBLISHED:
                print(f"[naver_queue] {doc_id} already PUBLISHED — skip overwrite.")
                return False
            # 발행 시도 이력(attempts/오류)은 로컬 값이 더 최신이면 유지
            payload["attempts"] = max(int(current.get("attempts") or 0), int(payload.get("attempts") or 0))
            if current.get("postUrl"):
                payload["postUrl"] = current["postUrl"]
        ref.set(payload, merge=True)
        print(f"[naver_queue] Pushed {doc_id} ({payload['status']}) -> Firestore")
        return True
    except Exception as exc:
        print(f"[naver_queue] Push failed for {doc_id}: {exc}")
        return False


def push_queue_to_firestore(queue: Dict[str, Any], include_published: bool = False) -> Dict[str, int]:
    """로컬 마케팅 큐 전체를 백필한다(기존 PENDING 우선)."""
    stats = {"pushed": 0, "skipped": 0, "failed": 0}
    if firestore_client.get_firestore_client() is None:
        print("[naver_queue] Firestore unavailable — local queue only.")
        return stats
    items: List[Dict[str, Any]] = list(queue.get("pending") or [])
    if include_published:
        items += list(queue.get("published") or [])
    for item in items:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "").upper()
        if status not in (STATUS_PENDING, STATUS_FAILED, STATUS_PUBLISHED):
            stats["skipped"] += 1
            continue
        if push_post_to_firestore(item):
            stats["pushed"] += 1
        else:
            stats["failed"] += 1
    return stats


def _update_document(doc_id: str, fields: Dict[str, Any]) -> bool:
    db = firestore_client.get_firestore_client()
    if db is None or not doc_id:
        return False
    fields = dict(fields)
    fields["updatedAt"] = datetime.now(timezone.utc)
    try:
        db.collection(COLLECTION).document(doc_id).set(fields, merge=True)
        return True
    except Exception as exc:
        print(f"[naver_queue] Update failed for {doc_id}: {exc}")
        return False


def mark_published(doc_id: str, post_url: Optional[str] = None, published_at: Optional[datetime] = None) -> bool:
    fields: Dict[str, Any] = {
        "status": STATUS_PUBLISHED,
        "publishedAt": published_at or datetime.now(timezone.utc),
        "lastError": None,
        "errorKind": None,
    }
    if post_url:
        fields["postUrl"] = post_url
    return _update_document(doc_id, fields)


def mark_failed(
    doc_id: str,
    error: str,
    error_kind: str = ERROR_PUBLISH_FAILED,
    attempts: Optional[int] = None,
) -> bool:
    fields: Dict[str, Any] = {
        "status": STATUS_FAILED,
        "lastError": str(error or "publish failed")[:1000],
        "errorKind": error_kind,
    }
    if attempts is not None:
        fields["attempts"] = int(attempts)
    return _update_document(doc_id, fields)


def mark_retryable(
    doc_id: str,
    error: str,
    error_kind: str = ERROR_SESSION_EXPIRED,
    attempts: Optional[int] = None,
) -> bool:
    """원고 자체 문제가 아닌 실패(네이버 세션 만료 등)는 PENDING으로 되돌려 다음 실행에서 재시도."""
    fields: Dict[str, Any] = {
        "status": STATUS_PENDING,
        "lastError": str(error or "retry later")[:1000],
        "errorKind": error_kind,
    }
    if attempts is not None:
        fields["attempts"] = int(attempts)
    return _update_document(doc_id, fields)


# --------------------------------------------------------------------------- #
# 읽기
# --------------------------------------------------------------------------- #
def _doc_to_item(doc_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    item = dict(data or {})
    item["docId"] = doc_id
    item.setdefault("id", doc_id)
    created = item.get("createdAt")
    if isinstance(created, datetime):
        item["createdAt"] = created.isoformat()
    return item


def fetch_by_status(status: str, limit: int = 50) -> List[Dict[str, Any]]:
    """해당 상태의 문서를 오래된 순으로 가져온다(복합 인덱스 불필요하게 클라이언트 정렬)."""
    db = firestore_client.get_firestore_client()
    if db is None:
        return []
    try:
        docs = list(db.collection(COLLECTION).where("status", "==", status).limit(max(1, limit * 3)).stream())
    except Exception as exc:
        print(f"[naver_queue] Fetch failed for {status}: {exc}")
        return []

    items = [_doc_to_item(doc.id, doc.to_dict() or {}) for doc in docs]
    items.sort(key=lambda x: str(x.get("createdAt") or ""))
    return items[:limit]


def fetch_pending(limit: int = 50) -> List[Dict[str, Any]]:
    return fetch_by_status(STATUS_PENDING, limit)


def fetch_failed(limit: int = 50) -> List[Dict[str, Any]]:
    return fetch_by_status(STATUS_FAILED, limit)


def is_available() -> bool:
    return firestore_client.is_firestore_configured()


if __name__ == "__main__":
    from core.queue_server import load_queue

    queue = load_queue()
    print(f"[naver_queue] Firestore configured: {is_available()}")
    stats = push_queue_to_firestore(queue)
    print(f"[naver_queue] Backfill stats: {stats}")
