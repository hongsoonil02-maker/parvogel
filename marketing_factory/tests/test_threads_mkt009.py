#!/usr/bin/env python3
"""MKT-009: 파보겔 스레드 본문 링크 제거 · 답글 parvogel.kr UTM · 스마트스토어 제외 · 3줄 질문형 회귀 테스트."""

import ast
import datetime
import json
import os
import re
import sys
import tempfile
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

FACTORY_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if FACTORY_DIR not in sys.path:
    sys.path.insert(0, FACTORY_DIR)

from adapters import threads_adapter  # noqa: E402
from core import store_links  # noqa: E402
from core.content_compliance import SOCIAL_DISCLAIMER, find_rule_violations, load_compliance_rules  # noqa: E402
from core.content_formatter import ParvogelContentFormatter  # noqa: E402
from core.threads_generator import (  # noqa: E402
    EXPERT_TEMPLATES,
    ThreadsContentGenerator,
    resolve_store_url,
    strip_urls_from_main_post,
)

KST = store_links.KST
URL_RE = re.compile(r"https?://\S+")
ENGAGEMENT_BAIT = ("스하리", "댓글로 알려", "첫 댓글", "팔로우", "좋아요")
SOFTENED_BANNED = ("체내 흡수 0%", "체내 흡수율 0%", "1순위 응급 상비겔", "특허성분", "상비약", "상비제")


def _assert_valid_parvogel_reply_url(url: str) -> None:
    parsed = urlparse(url)
    assert parsed.scheme == "https"
    assert parsed.netloc in ("parvogel.kr", "www.parvogel.kr")
    qs = parse_qs(parsed.query)
    assert qs.get("utm_source") == ["threads"]
    assert qs.get("utm_medium") == ["social"]
    assert qs.get("utm_campaign")


def _assert_no_smartstore_or_mall_links(text: str) -> None:
    lowered = text.lower()
    for token in (
        "smartstore.naver.com",
        "스마트스토어",
        "coupang.com",
        "gmarket.co.kr",
        "store.kakao.com",
        "toss.shopping",
        "11st.co.kr",
        "auction.co.kr",
    ):
        assert token not in lowered, f"Forbidden mall/store token in Threads text: {token}"


def test_all_expert_templates_follow_3_line_question_and_compliance():
    rules = load_compliance_rules()
    assert set(EXPERT_TEMPLATES.keys()) == {"Type A", "Type B", "Type C", "Type D"}

    for c_type, templates in EXPERT_TEMPLATES.items():
        assert templates, f"{c_type} templates empty"
        for idx, tpl in enumerate(templates):
            main = tpl["main_post"].strip()
            reply = tpl["first_comment"].strip()

            assert not URL_RE.search(main), f"{c_type}[{idx}] main_post has URL: {main}"
            assert "parvogel.kr" not in main.lower()
            paragraphs = [p.strip() for p in main.split("\n\n") if p.strip()]
            assert len(paragraphs) == 3, f"{c_type}[{idx}] expected 3 paragraphs, got {len(paragraphs)}"
            assert paragraphs[-1].endswith("?"), f"{c_type}[{idx}] last line must end with '?': {paragraphs[-1]}"

            for bait in ENGAGEMENT_BAIT:
                assert bait not in main, f"{c_type}[{idx}] engagement bait '{bait}' in main_post"

            blob = json.dumps(tpl, ensure_ascii=False)
            for phrase in SOFTENED_BANNED:
                assert phrase not in blob, f"{c_type}[{idx}] banned phrase '{phrase}'"
            assert not find_rule_violations(blob, rules), f"{c_type}[{idx}] compliance violation"

            assert "[공식링크]" in reply
            assert "[스토어링크]" not in reply
            _assert_no_smartstore_or_mall_links(reply)


def test_generate_single_thread_links_only_in_reply_and_utm():
    now = datetime.datetime(2026, 12, 30, 10, 0, tzinfo=KST)
    gen = ThreadsContentGenerator(now=now)

    for c_type in ("Type A", "Type B", "Type C", "Type D"):
        item = gen.generate_single_thread(content_type=c_type, theme_id=f"test_{c_type.lower().replace(' ', '_')}")
        assert not URL_RE.search(item["main_post"]), f"{c_type} main_post must have no URL"
        assert "parvogel.kr" not in item["main_post"].lower()
        assert item["category_ratio_bucket"] == ("info" if c_type in ("Type A", "Type D") else "product")

        urls = URL_RE.findall(item["first_comment"])
        assert len(urls) == 1, f"{c_type} reply must have exactly 1 URL, got {urls}"
        _assert_valid_parvogel_reply_url(urls[0])
        _assert_no_smartstore_or_mall_links(item["first_comment"])


def test_threads_70_30_ratio_weights():
    choices = dict(zip(ThreadsContentGenerator.CONTENT_TYPE_CHOICES, ThreadsContentGenerator.CONTENT_TYPE_WEIGHTS))
    info_weight = choices["Type A"] + choices["Type D"]
    product_weight = choices["Type B"] + choices["Type C"]
    assert info_weight == 70
    assert product_weight == 30


def test_smartstore_excluded_before_reopen_date(monkeypatch):
    before = datetime.datetime(2027, 1, 14, 23, 59, 59, tzinfo=KST)
    after = datetime.datetime(2027, 1, 15, 0, 0, 0, tzinfo=KST)

    assert store_links.is_before_smartstore_reopen(before) is True
    assert store_links.is_before_smartstore_reopen(after) is False
    assert store_links.is_naver_store_paused(before) is True

    monkeypatch.setenv("PARVOGEL_STORE_URL", "https://smartstore.naver.com/newstore/products/1")
    url = resolve_store_url(now=before, theme_id="winter_check")
    _assert_valid_parvogel_reply_url(url)
    _assert_no_smartstore_or_mall_links(url)


def test_content_formatter_threads_normal_and_fallback():
    now = datetime.datetime(2026, 12, 30, 10, 0, tzinfo=KST)
    formatter = ParvogelContentFormatter(now=now)
    narrative = {
        "theme_id": "dog_diarrhea_care",
        "headline": "새벽 강아지 물설사, 먼저 기록할 3가지가 있습니다.",
    }

    normal = formatter._format_threads(narrative)
    assert not URL_RE.search(normal["main_post"])
    assert SOCIAL_DISCLAIMER in normal["main_post"]
    normal_body = normal["main_post"].replace(SOCIAL_DISCLAIMER, "").strip()
    normal_paras = [p.strip() for p in normal_body.split("\n\n") if p.strip()]
    assert len(normal_paras) == 3 and normal_paras[-1].endswith("?")
    normal_urls = URL_RE.findall(normal["first_comment"])
    assert len(normal_urls) == 1
    _assert_valid_parvogel_reply_url(normal_urls[0])
    _assert_no_smartstore_or_mall_links(normal["first_comment"])

    with patch("core.content_formatter.ThreadsContentGenerator", side_effect=RuntimeError("boom")):
        fallback = formatter._format_threads(narrative)
    assert not URL_RE.search(fallback["main_post"])
    assert SOCIAL_DISCLAIMER in fallback["main_post"]
    fb_body = fallback["main_post"].replace(SOCIAL_DISCLAIMER, "").strip()
    fb_paras = [p.strip() for p in fb_body.split("\n\n") if p.strip()]
    assert len(fb_paras) == 3 and fb_paras[-1].endswith("?")
    fb_urls = URL_RE.findall(fallback["first_comment"])
    assert len(fb_urls) == 1
    _assert_valid_parvogel_reply_url(fb_urls[0])
    _assert_no_smartstore_or_mall_links(fallback["first_comment"])


def test_custom_video_dispatcher_threads_step_has_no_main_url_and_single_reply_utm():
    path = os.path.join(FACTORY_DIR, "core", "custom_video_dispatcher.py")
    with open(path, encoding="utf-8") as f:
        src = f.read()

    tree = ast.parse(src, filename=path)
    assigns = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in ("th_main", "th_reply"):
                    assigns[target.id] = ast.get_source_segment(src, node.value) or ""

    assert "th_main" in assigns and "th_reply" in assigns
    th_main_src = assigns["th_main"]
    th_reply_src = assigns["th_reply"]

    assert "yt_url" not in th_main_src
    assert "http" not in th_main_src.lower()
    assert "?" in th_main_src
    assert "SOCIAL_DISCLAIMER" in th_main_src
    for phrase in SOFTENED_BANNED:
        assert phrase not in th_main_src

    assert "build_parvogel_threads_url" in src
    assert "th_reply_url" in th_reply_src
    for forbidden in ("coupang", "gmarket", "auction", "elevenst", "kakao_store", "toss", "smartstore"):
        assert forbidden not in th_reply_src.lower()


def test_threads_adapter_strips_main_urls_and_smartstore_reply(monkeypatch):
    monkeypatch.setenv("THREADS_ACCESS_TOKEN", "tok")
    monkeypatch.setenv("THREADS_USER_ID", "uid123")
    monkeypatch.setenv("THREADS_FAST_TEST", "1")

    captured = []

    def fake_post(url, data=None, timeout=15):
        captured.append((url, dict(data or {})))
        resp = MagicMock(status_code=200, text="{}")
        if url.endswith("/threads"):
            cid = "reply_c" if "reply_to_id" in (data or {}) else "main_c"
            resp.json.return_value = {"id": cid}
        else:
            pid = "reply_p" if (data or {}).get("creation_id") == "reply_c" else "main_p"
            resp.json.return_value = {"id": pid}
        return resp

    with tempfile.TemporaryDirectory() as tmp_drafts, \
         patch.object(threads_adapter, "DRAFTS_DIR", tmp_drafts), \
         patch.object(threads_adapter.requests, "post", side_effect=fake_post), \
         patch.object(threads_adapter.time, "sleep"):
        adapter = threads_adapter.ThreadsAdapter()
        ok = adapter.publish({
            "content_id": "mkt009_test",
            "main_post": "첫 줄 질문입니다?\n\n두 번째 설명입니다.\n👉 https://example.com/bad\n\n어떻게 생각하시나요?",
            "first_comment": "🟢 네이버 스마트스토어: https://smartstore.naver.com/old/1",
            "delay_seconds": 90,
        })

    assert ok is True
    assert len(captured) == 4
    main_payload = captured[0][1]
    reply_payload = captured[2][1]

    assert not URL_RE.search(main_payload["text"])
    assert reply_payload["reply_to_id"] == "main_p"
    _assert_no_smartstore_or_mall_links(reply_payload["text"])
    reply_urls = URL_RE.findall(reply_payload["text"])
    assert len(reply_urls) == 1
    _assert_valid_parvogel_reply_url(reply_urls[0])
    assert adapter.last_result == {"id": "main_p", "reply_id": "reply_p"}


def test_strip_urls_from_main_post_removes_url_only_lines():
    raw = "첫 줄\n\n🎬 바로보기: https://youtu.be/abc\n\n두 번째 줄 https://parvogel.kr/app/\n\n질문인가요?"
    cleaned = strip_urls_from_main_post(raw)
    assert "http" not in cleaned
    assert "youtu.be" not in cleaned
    assert "parvogel.kr" not in cleaned
    assert cleaned.endswith("질문인가요?")
