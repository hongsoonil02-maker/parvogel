#!/usr/bin/env python3
"""
Test Suite — P0-1 네이버 블로그 Firestore 대기열(`naver_queue`) + 로컬 하이브리드 워커 검증

- 문서 ID 결정성(날짜+슬러그)과 중복 제거
- Firestore 자격 증명이 없을 때 조용히 로컬 폴백으로 동작
- 스마트스토어 일시중지(2026-12-14 00:00 KST) 이후 링크/본문 정화
- 워커가 Firestore + 로컬 큐를 합쳐 MAX_PER_RUN만큼만 처리하는지
- 세션 만료/발행 실패를 구분해 상태를 되돌려 쓰는지
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
if FACTORY_DIR not in sys.path:
    sys.path.insert(0, FACTORY_DIR)

from core import naver_queue_sync as nqs  # noqa: E402
from core import queue_server  # noqa: E402
from core import store_links  # noqa: E402
from core.content_formatter import ParvogelContentFormatter  # noqa: E402
import run_local_naver_worker as worker  # noqa: E402

KST = timezone(timedelta(hours=9))
BEFORE_PAUSE = datetime(2026, 12, 13, 12, 0, tzinfo=KST)
AFTER_PAUSE = datetime(2026, 12, 14, 9, 0, tzinfo=KST)

SAMPLE_LINKS = {
    "landing": "https://parvogel.kr/?utm_source=naver_blog&utm_content=cat_stress_free_2040",
    "kakao_store": "https://store.kakao.com/agrowellness/products/800840808",
    "smartstore": "https://smartstore.naver.com/petschury/products/13718496355",
    "coupang": "https://www.coupang.com/vp/products/9690739565",
    "gmarket": "https://item.gmarket.co.kr/Item?goodscode=4876751217",
}

SAMPLE_BODY = (
    "# 테스트 원고\n\n본문 내용입니다.\n\n"
    "- 💬 **카카오 쇼핑하기 (톡딜 1순위)**: https://store.kakao.com/agrowellness/products/800840808\n"
    "- 🟢 **네이버 스마트스토어 공식몰**: https://smartstore.naver.com/petschury/products/13718496355\n"
    "- 🚀 **쿠팡 로켓배송 즉시 구매**: https://www.coupang.com/vp/products/9690739565\n"
)


def make_item(**overrides):
    item = {
        "id": "91bc711b",
        "target_brand": "KOREA_AGRO",
        "product_id": "PARVOGEL_D2C",
        "title": "[🐱 예민한 고양이] 고양이 무른변 대처법",
        "body": SAMPLE_BODY,
        "links": dict(SAMPLE_LINKS),
        "tags": ["파보겔"],
        "status": "PENDING",
        "day": "Tuesday",
        "createdAt": "2026-11-23T09:21:31.884069+09:00",
    }
    item.update(overrides)
    return item


class TestNaverQueueSync(unittest.TestCase):

    def test_doc_id_is_deterministic_date_plus_slug(self):
        item = make_item()
        self.assertEqual(nqs.build_doc_id(item), nqs.build_doc_id(make_item()))
        self.assertEqual(nqs.build_doc_id(item), "2026-11-23_cat-stress-free-2040")

        other = make_item(links={"landing": "https://parvogel.kr/?utm_content=pump_zero_stress_2040"})
        self.assertNotEqual(nqs.build_doc_id(item), nqs.build_doc_id(other))

        no_utm = make_item(links={})
        self.assertEqual(nqs.build_doc_id(no_utm), nqs.build_doc_id(make_item(links={})))
        self.assertTrue(nqs.build_doc_id(no_utm).startswith("2026-11-23_post-"))

    def test_build_document_strips_paused_store_only_after_2026_12_14(self):
        with patch("core.store_links.is_naver_store_paused", return_value=False):
            doc = nqs.build_document(make_item())
        self.assertIn("smartstore", doc["links"])
        self.assertIn("smartstore.naver.com", doc["body"])

        with patch("core.store_links.is_naver_store_paused", return_value=True):
            doc = nqs.build_document(make_item())
        self.assertNotIn("smartstore", doc["links"])
        self.assertNotIn("smartstore.naver.com", doc["body"])
        self.assertNotIn("스마트스토어", doc["body"])
        # 살아 있는 판매처는 그대로 유지된다
        self.assertIn("kakao_store", doc["links"])
        self.assertIn("coupang", doc["links"])

    def test_strip_paused_store_references_window(self):
        links, body = store_links.strip_paused_store_references(
            dict(SAMPLE_LINKS), SAMPLE_BODY, now=BEFORE_PAUSE
        )
        self.assertIn("smartstore", links)
        self.assertIn("smartstore.naver.com", body)

        links, body = store_links.strip_paused_store_references(
            dict(SAMPLE_LINKS), SAMPLE_BODY, now=AFTER_PAUSE
        )
        self.assertNotIn("smartstore", links)
        self.assertNotIn("스마트스토어", body)

    def test_push_returns_false_without_credentials(self):
        with patch.dict(os.environ, {"PARVOGEL_FIRESTORE_DISABLED": "1"}, clear=False):
            self.assertFalse(nqs.is_available())
            self.assertFalse(nqs.push_post_to_firestore(make_item()))
            self.assertEqual(nqs.fetch_pending(), [])
            self.assertFalse(nqs.mark_published("2026-11-23_cat-stress-free-2040", "https://blog.naver.com/x/1"))

    def test_push_uses_deterministic_doc_id_and_keeps_published_state(self):
        fake_doc = MagicMock()
        fake_doc.exists = False
        fake_ref = MagicMock()
        fake_ref.get.return_value = fake_doc
        fake_db = MagicMock()
        fake_db.collection.return_value.document.return_value = fake_ref

        with patch.object(nqs.firestore_client, "get_firestore_client", return_value=fake_db), \
                patch("core.store_links.is_naver_store_paused", return_value=True):
            self.assertTrue(nqs.push_post_to_firestore(make_item()))

        fake_db.collection.assert_called_with("naver_queue")
        fake_db.collection.return_value.document.assert_called_with("2026-11-23_cat-stress-free-2040")
        payload = fake_ref.set.call_args[0][0]
        self.assertEqual(payload["status"], "PENDING")
        self.assertNotIn("smartstore", payload["links"])
        self.assertEqual(payload["title"], make_item()["title"])

        # 이미 PUBLISHED 된 문서는 덮어쓰지 않는다
        fake_doc.exists = True
        fake_doc.to_dict.return_value = {"status": "PUBLISHED", "postUrl": "https://blog.naver.com/a/1"}
        with patch.object(nqs.firestore_client, "get_firestore_client", return_value=fake_db):
            self.assertFalse(nqs.push_post_to_firestore(make_item()))

    def test_mark_helpers_write_expected_status(self):
        fake_ref = MagicMock()
        fake_db = MagicMock()
        fake_db.collection.return_value.document.return_value = fake_ref

        with patch.object(nqs.firestore_client, "get_firestore_client", return_value=fake_db):
            nqs.mark_published("doc1", "https://blog.naver.com/a/1")
            published_fields = fake_ref.set.call_args[0][0]
            self.assertEqual(published_fields["status"], "PUBLISHED")
            self.assertEqual(published_fields["postUrl"], "https://blog.naver.com/a/1")

            nqs.mark_failed("doc1", "boom", nqs.ERROR_PUBLISH_FAILED, attempts=2)
            failed_fields = fake_ref.set.call_args[0][0]
            self.assertEqual(failed_fields["status"], "FAILED")
            self.assertEqual(failed_fields["errorKind"], "PUBLISH_FAILED")
            self.assertEqual(failed_fields["attempts"], 2)

            nqs.mark_retryable("doc1", "expired", nqs.ERROR_SESSION_EXPIRED)
            retry_fields = fake_ref.set.call_args[0][0]
            self.assertEqual(retry_fields["status"], "PENDING")
            self.assertEqual(retry_fields["errorKind"], "SESSION_EXPIRED")


class TestQueueServerPush(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.queue_file = os.path.join(self.tmpdir, "marketing_queue.json")
        self.patcher = patch.object(queue_server, "QUEUE_FILE", self.queue_file)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()

    def test_push_keeps_local_queue_and_syncs_naver_blog_to_firestore(self):
        with patch.object(nqs, "push_post_to_firestore", return_value=True) as push_mock, \
                patch("core.store_links.is_naver_store_paused", return_value=False):
            item = queue_server.push_post_to_queue("제목", "몽모릴로나이트 본문", links=dict(SAMPLE_LINKS))

        push_mock.assert_called_once()
        saved = json.load(open(self.queue_file, encoding="utf-8"))
        self.assertEqual(len(saved["pending"]), 1)
        self.assertIn("몬모릴로나이트", saved["pending"][0]["body"])
        self.assertEqual(item["channel"], "Naver_Blog")

    def test_push_strips_paused_store_and_skips_non_naver_channels(self):
        with patch.object(nqs, "push_post_to_firestore", return_value=True) as push_mock, \
                patch("core.store_links.is_naver_store_paused", return_value=True):
            item = queue_server.push_post_to_queue("제목", SAMPLE_BODY, links=dict(SAMPLE_LINKS), channel="Threads")

        push_mock.assert_not_called()
        self.assertNotIn("smartstore", item["links"])
        self.assertNotIn("스마트스토어", item["body"])

    def test_firestore_failure_does_not_break_local_queue(self):
        with patch.object(nqs, "push_post_to_firestore", side_effect=RuntimeError("firebase down")):
            item = queue_server.push_post_to_queue("제목", "본문", links={})
        self.assertTrue(item["id"])
        self.assertTrue(os.path.exists(self.queue_file))


class TestFormatterPauseWindow(unittest.TestCase):

    def setUp(self):
        from core.content_enricher import ParvogelContentEnricher
        self.narrative = ParvogelContentEnricher().generate_narrative("Monday")

    def test_smartstore_retired_even_before_pause(self):
        channels = ParvogelContentFormatter(now=BEFORE_PAUSE).format_all_channels(self.narrative)
        self.assertNotIn("smartstore", channels["Naver_Blog"]["links"])
        self.assertNotIn("smartstore.naver.com", channels["Naver_Blog"]["body"])
        self.assertIn("kakao_store", channels["Naver_Blog"]["links"])
        self.assertIn("gmarket", channels["Naver_Blog"]["links"])

    def test_smartstore_absent_after_pause_in_every_channel(self):
        channels = ParvogelContentFormatter(now=AFTER_PAUSE).format_all_channels(self.narrative)
        for name, data in channels.items():
            blob = json.dumps(data, ensure_ascii=False)
            self.assertNotIn("smartstore.naver.com", blob, f"{name} still exposes the paused store URL")
            self.assertNotIn("스마트스토어", blob, f"{name} still mentions 스마트스토어")
            self.assertNotIn("smartstore", data.get("links", {}), f"{name} links still contain smartstore")
            self.assertIn("kakao_store", data.get("links", {}), f"{name} lost the kakao store link")


class TestLocalWorker(unittest.TestCase):

    def test_collect_targets_merges_firestore_and_local_without_duplicates(self):
        remote_item = make_item(docId="2026-11-23_cat-stress-free-2040")
        remote_dup = make_item(id="49beba3e", links={"landing": "https://parvogel.kr/?utm_content=bird_parrot_special"})
        remote_dup["docId"] = nqs.build_doc_id(remote_dup)
        local_dup = make_item()  # Firestore와 같은 문서 ID
        local_only = make_item(
            id="3b69b8cc",
            createdAt="2026-11-24T09:21:31.884069+09:00",
            links={"landing": "https://parvogel.kr/?utm_content=home_first_aid_kit"},
        )

        with patch.object(worker.naver_queue_sync, "fetch_pending", return_value=[remote_item, remote_dup]), \
                patch.object(worker, "load_queue", return_value={"pending": [local_dup, local_only], "published": []}):
            targets = worker.collect_targets(use_firestore=True, max_attempts=3, per_run=5)

        doc_ids = [t["doc_id"] for t in targets]
        self.assertEqual(len(doc_ids), len(set(doc_ids)), "duplicate targets collected")
        self.assertEqual(len(targets), 3)  # remote + remote_dup(로컬 아님) ... 로컬 중복은 병합
        merged = next(t for t in targets if t["doc_id"] == "2026-11-23_cat-stress-free-2040")
        self.assertTrue(merged["remote"])
        self.assertEqual(merged["local_id"], "91bc711b")

    def test_worker_only_processes_max_per_run(self):
        items = [
            make_item(id=f"item{i}", createdAt=f"2026-11-2{i}T09:00:00+09:00",
                      links={"landing": f"https://parvogel.kr/?utm_content=theme_{i}"})
            for i in range(1, 5)
        ]

        class FakeAdapter:
            last_post_url = "https://blog.naver.com/hong/1"
            last_error = None
            last_error_kind = None

            def __init__(self):
                self.calls = 0

            def validate_config(self):
                return True

            def publish(self, data):
                self.calls += 1
                return True

        adapter = FakeAdapter()
        queue = {"pending": items, "published": []}

        with patch.object(worker, "NaverBlogBrowserAdapter", return_value=adapter), \
                patch.object(worker, "load_queue", return_value=queue), \
                patch.object(worker, "save_queue") as save_mock, \
                patch.object(worker, "notify_discord", return_value=True):
            code = worker.run_worker(["--local-only", "--max-per-run", "2", "--spacing", "0"])

        self.assertEqual(code, worker.EXIT_OK)
        self.assertEqual(adapter.calls, 2)
        self.assertEqual(len(queue["pending"]), 2)
        self.assertEqual(len(queue["published"]), 2)
        self.assertEqual(queue["published"][0]["status"], "PUBLISHED")
        self.assertEqual(queue["published"][0]["postUrl"], "https://blog.naver.com/hong/1")
        save_mock.assert_called()

    def test_worker_marks_publish_failure_and_returns_non_zero(self):
        item = make_item()

        class FailingAdapter:
            last_post_url = None
            last_error = "발행 레이어 최종 확인 버튼을 찾지 못했습니다."
            last_error_kind = "publish_failed"

            def validate_config(self):
                return True

            def publish(self, data):
                return False

        queue = {"pending": [item], "published": []}

        with patch.object(worker, "NaverBlogBrowserAdapter", return_value=FailingAdapter()), \
                patch.object(worker, "load_queue", return_value=queue), \
                patch.object(worker, "save_queue"), \
                patch.object(worker, "notify_discord", return_value=True) as notify_mock:
            code = worker.run_worker(["--local-only", "--spacing", "0"])

        self.assertEqual(code, worker.EXIT_PUBLISH_FAILED)
        self.assertEqual(queue["pending"][0]["status"], "FAILED")
        self.assertEqual(queue["pending"][0]["attempts"], 1)
        self.assertIn("최종 확인", queue["pending"][0]["lastError"])
        notify_mock.assert_called()

    def test_worker_skips_non_naver_blog_channels(self):
        threads_item = make_item(id="th1", title="[Threads] 본문", channel="Threads",
                                links={"landing": "https://parvogel.kr/?utm_content=threads_1"})
        blog_item = make_item(id="bl1", channel="Naver_Blog",
                              links={"landing": "https://parvogel.kr/?utm_content=blog_1"})

        class FakeAdapter:
            last_post_url = "https://blog.naver.com/hong/1"
            last_error = None
            last_error_kind = None

            def validate_config(self):
                return True

            def publish(self, data):
                self.titles = getattr(self, "titles", []) + [data.get("title")]
                return True

        adapter = FakeAdapter()
        queue = {"pending": [threads_item, blog_item], "published": []}

        with patch.object(worker, "NaverBlogBrowserAdapter", return_value=adapter), \
                patch.object(worker, "load_queue", return_value=queue), \
                patch.object(worker, "save_queue"):
            code = worker.run_worker(["--local-only", "--spacing", "0"])

        self.assertEqual(code, worker.EXIT_OK)
        self.assertEqual(adapter.titles, [blog_item["title"]])
        self.assertEqual([p["id"] for p in queue["pending"]], ["th1"])

    def test_worker_increments_attempts_for_firestore_only_item(self):
        remote = make_item()
        remote["docId"] = "2026-11-23_cat-stress-free-2040"
        remote["attempts"] = 1

        class FailingAdapter:
            last_post_url = None
            last_error = "confirm button not found"
            last_error_kind = "publish_failed"

            def validate_config(self):
                return True

            def publish(self, data):
                return False

        with patch.object(worker, "NaverBlogBrowserAdapter", return_value=FailingAdapter()), \
                patch.object(worker.naver_queue_sync, "is_available", return_value=True), \
                patch.object(worker.naver_queue_sync, "fetch_pending", return_value=[remote]), \
                patch.object(worker.naver_queue_sync, "fetch_failed", return_value=[]), \
                patch.object(worker.naver_queue_sync, "push_queue_to_firestore", return_value={"pushed": 0}), \
                patch.object(worker.naver_queue_sync, "mark_failed") as mark_failed, \
                patch.object(worker, "load_queue", return_value={"pending": [], "published": []}), \
                patch.object(worker, "notify_discord", return_value=True):
            code = worker.run_worker(["--spacing", "0"])

        self.assertEqual(code, worker.EXIT_PUBLISH_FAILED)
        args, _kwargs = mark_failed.call_args
        self.assertEqual(args[0], "2026-11-23_cat-stress-free-2040")
        self.assertEqual(args[3], 2)  # 기존 attempts 1 + 이번 시도 1

    def test_worker_session_expiry_keeps_pending_and_returns_session_code(self):
        item = make_item()

        class ExpiredAdapter:
            last_post_url = None
            last_error = "Naver login session expired"
            last_error_kind = "session_expired"

            def validate_config(self):
                return True

            def publish(self, data):
                return False

        queue = {"pending": [item, make_item(id="other", links={"landing": "https://parvogel.kr/?utm_content=x_2"})],
                 "published": []}

        with patch.object(worker, "NaverBlogBrowserAdapter", return_value=ExpiredAdapter()), \
                patch.object(worker, "load_queue", return_value=queue), \
                patch.object(worker, "save_queue"), \
                patch.object(worker, "notify_discord", return_value=True):
            code = worker.run_worker(["--local-only", "--max-per-run", "2", "--spacing", "0"])

        self.assertEqual(code, worker.EXIT_SESSION_PROBLEM)
        self.assertEqual(queue["pending"][0]["status"], "PENDING")
        self.assertEqual(queue["pending"][0]["errorKind"], "SESSION_EXPIRED")
        self.assertEqual(queue["pending"][0]["attempts"], 0)

    def test_worker_missing_session_returns_non_zero(self):
        class NoSession:
            last_post_url = None
            last_error = None
            last_error_kind = None

            def validate_config(self):
                return False

        with patch.object(worker, "NaverBlogBrowserAdapter", return_value=NoSession()), \
                patch.object(worker, "notify_discord", return_value=True) as notify_mock:
            code = worker.run_worker([])

        self.assertEqual(code, worker.EXIT_SESSION_PROBLEM)
        notify_mock.assert_called()

    def test_bat_propagates_non_zero_exit(self):
        bat_path = os.path.join(FACTORY_DIR, "scheduler", "run_marketing_factory.bat")
        raw = open(bat_path, "rb").read()
        self.assertIn(b"exit /b %EXIT_CODE%", raw)
        self.assertNotIn(b"exit /b 0\r\n", raw)
        self.assertIn(b"NAVER_EXIT=%ERRORLEVEL%", raw)
        self.assertEqual(raw.count(b"\n") - raw.count(b"\r\n"), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
