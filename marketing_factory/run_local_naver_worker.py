#!/usr/bin/env python3
"""
Local Naver Blog Hybrid Worker — 클라우드(GitHub Actions)에서 생성된 대기열을
로컬 Windows PC의 로그인된 네이버 세션(naver_user_profile)으로 안전하게 발행하는 하이브리드 워커

- 실행 방법: python marketing_factory/run_local_naver_worker.py
- 대기열 소스: Firestore `naver_queue`(자격 증명이 있을 때) + 로컬 data/marketing_queue.json (폴백)
- 1회 실행당 최대 MAX_PER_RUN(기본 2)건을 발행하고 건 사이에 간격을 둔다(네이버 어뷰징 방지)
- 성공: PUBLISHED + postUrl / 발행 실패: FAILED + 오류 사유 / 세션 만료: PENDING 유지 + 경고
- 실패·세션 만료 시 DISCORD_WEBHOOK_URL이 설정돼 있으면 디스코드로 알린다
- 종료 코드: 0 정상(발행 완료·대기 없음), 1 발행 실패, 2 네이버 세션 문제, 3 예기치 못한 오류
"""

import argparse
import os
import sys
import time
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

FACTORY_DIR = os.path.dirname(os.path.abspath(__file__))
if FACTORY_DIR not in sys.path:
    sys.path.insert(0, FACTORY_DIR)

from core.queue_server import load_queue, save_queue
from core import naver_queue_sync
from core.store_links import strip_paused_store_references
from adapters.naver_blog_adapter import NaverBlogBrowserAdapter

PRODUCT_ID = "PARVOGEL_D2C"

DEFAULT_MAX_PER_RUN = 2
DEFAULT_SPACING_SECONDS = 45
DEFAULT_MAX_ATTEMPTS = 3

EXIT_OK = 0
EXIT_PUBLISH_FAILED = 1
EXIT_SESSION_PROBLEM = 2
EXIT_ERROR = 3


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        print(f"[LOCAL_NAVER_WORKER] ⚠️ {name}='{raw}' is not a number — using {default}")
        return default


def _log(message: str) -> None:
    print(f"[LOCAL_NAVER_WORKER] {message}")


def notify_discord(content: str) -> bool:
    """DISCORD_WEBHOOK_URL이 설정돼 있을 때만 알림을 보낸다(실패해도 워커는 계속)."""
    webhook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook:
        return False
    try:
        import requests

        requests.post(webhook, json={"content": str(content)[:1900]}, timeout=8)
        return True
    except Exception as exc:
        _log(f"⚠️ Discord 알림 실패: {exc}")
        return False


def _is_naver_blog_item(item: dict) -> bool:
    """네이버 블로그 원고만 발행한다(Threads 등 다른 채널 본문이 블로그로 나가지 않도록)."""
    return str(item.get("channel") or "Naver_Blog") == "Naver_Blog"


def _is_retryable(item: dict, max_attempts: int) -> bool:
    status = str(item.get("status") or "").upper()
    if status == naver_queue_sync.STATUS_PENDING:
        return True
    if status == naver_queue_sync.STATUS_FAILED:
        return int(item.get("attempts") or 0) < max_attempts
    return False


def collect_targets(use_firestore: bool, max_attempts: int, per_run: int) -> list:
    """Firestore 기준으로 대기 원고를 모으고, 로컬 큐에만 있는 원고도 합친다."""
    targets = {}  # doc_id -> {"item": ..., "doc_id": ..., "remote": bool, "local_id": str|None}

    if use_firestore:
        remote_items = naver_queue_sync.fetch_pending(limit=max(per_run * 5, 20))
        # 발행 실패로 FAILED 처리된 원고도 재시도 횟수가 남아 있으면 함께 가져온다.
        remote_items += [
            item for item in naver_queue_sync.fetch_failed(limit=max(per_run * 5, 20))
            if _is_retryable(item, max_attempts)
        ]
        for item in remote_items:
            if str(item.get("product_id") or PRODUCT_ID) != PRODUCT_ID:
                continue
            if not _is_naver_blog_item(item):
                continue
            if not _is_retryable(item, max_attempts):
                continue
            doc_id = item.get("docId") or naver_queue_sync.build_doc_id(item)
            targets[doc_id] = {"item": item, "doc_id": doc_id, "remote": True, "local_id": None}
        _log(f"Firestore naver_queue 대기·재시도 대상 {len(targets)}건 확인")

    local_queue = load_queue()
    for item in local_queue.get("pending", []):
        if str(item.get("product_id") or PRODUCT_ID) != PRODUCT_ID:
            continue
        if not _is_naver_blog_item(item):
            continue
        if not _is_retryable(item, max_attempts):
            continue
        doc_id = naver_queue_sync.build_doc_id(item)
        if doc_id in targets:
            targets[doc_id]["local_id"] = item.get("id")
            continue
        targets[doc_id] = {"item": item, "doc_id": doc_id, "remote": False, "local_id": item.get("id")}

    ordered = sorted(targets.values(), key=lambda t: (str(t["item"].get("createdAt") or ""), str(t["doc_id"])))
    return ordered


def _update_local_queue(fn) -> None:
    """로컬 marketing_queue.json을 다시 읽어 변형한 뒤 저장한다(다른 프로세스의 동시 쓰기 보호)."""
    queue = load_queue()
    fn(queue)
    save_queue(queue)


def mark_local_published(local_id: str, post_url: str) -> None:
    if not local_id:
        return

    def _apply(queue):
        pending = queue.get("pending", [])
        target = next((p for p in pending if p.get("id") == local_id), None)
        if not target:
            return
        pending.remove(target)
        target["status"] = naver_queue_sync.STATUS_PUBLISHED
        target["postUrl"] = post_url or ""
        target["publishedAt"] = datetime.now(timezone.utc).isoformat()
        target.pop("lastError", None)
        target.pop("errorKind", None)
        queue.setdefault("published", []).append(target)

    _update_local_queue(_apply)


def mark_local_failed(local_id: str, error: str, error_kind: str, keep_pending: bool = False) -> int:
    """로컬 큐 상태를 기록하고 갱신된 attempts를 돌려준다."""
    if not local_id:
        return 0
    attempts_holder = {"attempts": 0}

    def _apply(queue):
        target = next((p for p in queue.get("pending", []) if p.get("id") == local_id), None)
        if not target:
            return
        if not keep_pending:
            target["attempts"] = int(target.get("attempts") or 0) + 1
        else:
            target["attempts"] = int(target.get("attempts") or 0)
        target["status"] = naver_queue_sync.STATUS_PENDING if keep_pending else naver_queue_sync.STATUS_FAILED
        target["lastError"] = str(error)[:1000]
        target["errorKind"] = error_kind
        attempts_holder["attempts"] = int(target.get("attempts") or 0)

    _update_local_queue(_apply)
    return attempts_holder["attempts"]


def publish_one(adapter: NaverBlogBrowserAdapter, target: dict) -> dict:
    """원고 1건을 발행하고 결과를 돌려준다: {ok, error, error_kind, post_url}."""
    item = dict(target["item"])
    links, body = strip_paused_store_references(item.get("links") or {}, item.get("body") or "")
    ok = adapter.publish(
        {
            "title": item.get("title"),
            "body": body,
            "links": links,
            "tags": item.get("tags"),
        }
    )
    error_kind = getattr(adapter, "last_error_kind", None)
    if not ok and error_kind == "session_missing":
        error_kind = "session_expired"
    return {
        "ok": bool(ok),
        "post_url": getattr(adapter, "last_post_url", None),
        "error": getattr(adapter, "last_error", None) or ("publish failed" if not ok else None),
        "error_kind": error_kind,
    }


def run_worker(argv=None) -> int:
    parser = argparse.ArgumentParser(description="ParvoGel Naver Blog local hybrid queue worker")
    parser.add_argument("--max-per-run", type=int, default=_env_int("NAVER_WORKER_MAX_PER_RUN", DEFAULT_MAX_PER_RUN),
                        help="1회 실행당 최대 발행 건수 (기본 2)")
    parser.add_argument("--spacing", type=int, default=_env_int("NAVER_WORKER_SPACING_SECONDS", DEFAULT_SPACING_SECONDS),
                        help="건 사이 대기 초 (기본 45)")
    parser.add_argument("--max-attempts", type=int, default=_env_int("NAVER_WORKER_MAX_ATTEMPTS", DEFAULT_MAX_ATTEMPTS),
                        help="FAILED 원고 최대 재시도 횟수 (기본 3)")
    parser.add_argument("--local-only", action="store_true", help="Firestore를 읽지 않고 로컬 큐만 사용")
    parser.add_argument("--dry-run", action="store_true", help="발행하지 않고 대상만 출력")
    args = parser.parse_args(argv)

    if args.max_per_run <= 0:
        _log("발행 건수가 0으로 설정돼 있어 아무 것도 하지 않습니다.")
        return EXIT_OK

    adapter = NaverBlogBrowserAdapter()
    if not adapter.validate_config() and not args.dry_run:
        message = (
            "⚠️ 로컬 네이버 세션(naver_user_profile)이 준비되지 않았습니다.\n"
            "`python marketing_factory/setup_naver_session.py`로 로그인 세션을 생성해 주세요."
        )
        _log(message)
        notify_discord(f"🔴 파보겔 네이버 워커: 네이버 로그인 세션이 없어 발행을 건너뜁니다.\n"
                       f"setup_naver_session.py 재실행이 필요합니다. ({datetime.now(timezone.utc).isoformat()})")
        return EXIT_SESSION_PROBLEM

    use_firestore = not args.local_only and naver_queue_sync.is_available()
    _log(f"대기열 소스: Firestore naver_queue={use_firestore}, 로컬 marketing_queue.json=항상")

    if use_firestore:
        # 로컬에만 남아 있는 원고를 Firestore로 백필(이미 있으면 문서 ID 기준 중복 없음)
        try:
            stats = naver_queue_sync.push_queue_to_firestore(load_queue())
            if stats.get("pushed"):
                _log(f"로컬 대기 원고 {stats['pushed']}건을 Firestore naver_queue로 백필했습니다.")
        except Exception as exc:
            _log(f"⚠️ Firestore 백필 실패(로컬 큐로 계속 진행): {exc}")

    targets = collect_targets(use_firestore, args.max_attempts, args.max_per_run)
    if not targets:
        _log("✅ 현재 발행 대기 중인 파보겔 네이버 블로그 원고가 없습니다.")
        return EXIT_OK

    _log(f"대기 원고 {len(targets)}건 중 최대 {args.max_per_run}건을 이번 실행에서 처리합니다.")

    if args.dry_run:
        for target in targets[: args.max_per_run]:
            item = target["item"]
            _log(f"[DRY-RUN] {target['doc_id']} | {item.get('id')} | {str(item.get('title'))[:60]}")
        return EXIT_OK

    published, failed, session_problem = [], [], []
    session_expired = False

    selected = targets[: args.max_per_run]
    for index, target in enumerate(selected):
        item = target["item"]
        _log(f"🚀 발행 시작 ({index + 1}/{len(selected)}) ID={item.get('id')} doc={target['doc_id']} — {str(item.get('title'))[:60]}")

        if session_expired:
            _log("네이버 세션이 만료되어 남은 원고는 다음 실행으로 넘깁니다.")
            break

        try:
            result = publish_one(adapter, target)
        except Exception as exc:  # 어댑터 자체 예외도 원고 실패로 기록하고 계속
            result = {"ok": False, "post_url": None, "error": f"exception: {exc}", "error_kind": "publish_failed"}

        if result["ok"]:
            post_url = result.get("post_url") or ""
            mark_local_published(target.get("local_id"), post_url)
            if target.get("remote"):
                naver_queue_sync.mark_published(target["doc_id"], post_url)
            published.append((target, post_url))
            _log(f"🎉 발행 성공: {post_url or '(postUrl 미확인)'}")
            if index < len(selected) - 1 and args.spacing > 0:
                _log(f"다음 발행까지 {args.spacing}초 대기합니다.")
                time.sleep(args.spacing)
            continue

        error_kind = result.get("error_kind") or "publish_failed"
        error = result.get("error") or "publish failed"

        if error_kind == "session_expired":
            attempts = mark_local_failed(
                target.get("local_id"), error, naver_queue_sync.ERROR_SESSION_EXPIRED, keep_pending=True
            )
            if target.get("remote"):
                naver_queue_sync.mark_retryable(
                    target["doc_id"], error, naver_queue_sync.ERROR_SESSION_EXPIRED, attempts or None
                )
            session_expired = True
            session_problem.append((target, error))
            _log(f"🔴 네이버 세션 만료: {error} — 재로그인 후 다시 실행해 주세요.")
            continue

        attempts = mark_local_failed(target.get("local_id"), error, naver_queue_sync.ERROR_PUBLISH_FAILED)
        if target.get("remote"):
            # Firestore에만 있는 원고도 attempts가 증가해야 재시도 상한이 동작한다.
            remote_attempts = int(item.get("attempts") or 0) + 1
            naver_queue_sync.mark_failed(
                target["doc_id"], error, naver_queue_sync.ERROR_PUBLISH_FAILED,
                attempts or remote_attempts,
            )
            attempts = attempts or remote_attempts
        failed.append((target, error, attempts))
        _log(f"❌ 발행 실패 (attempt {attempts}/{args.max_attempts}): {error}")

    # 결과 알림
    if published:
        lines = "\n".join(f"• {str(t['item'].get('title'))[:40]} → {u or '(URL 미확인)'}" for t, u in published)
        notify_discord(f"✅ 파보겔 네이버 블로그 발행 완료 {len(published)}건\n{lines}")
    if failed:
        lines = "\n".join(f"• {str(t['item'].get('title'))[:40]} — {e[:160]}" for t, e, _a in failed)
        notify_discord(f"⚠️ 파보겔 네이버 블로그 발행 실패 {len(failed)}건\n{lines}")
    if session_problem:
        lines = "\n".join(f"• {str(t['item'].get('title'))[:40]} — {e[:160]}" for t, e in session_problem)
        notify_discord(
            "🔴 파보겔 네이버 워커: 네이버 로그인 세션이 만료되었습니다.\n"
            "`python marketing_factory/setup_naver_session.py`로 재로그인해 주세요.\n"
            f"{lines}"
        )

    _log(f"요약: 성공 {len(published)}건 / 실패 {len(failed)}건 / 세션 문제 {len(session_problem)}건")

    if session_problem:
        return EXIT_SESSION_PROBLEM
    if failed:
        return EXIT_PUBLISH_FAILED
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(run_worker())
