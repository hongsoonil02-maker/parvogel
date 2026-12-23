#!/usr/bin/env python3
"""P0 회귀 테스트 — 중복 발행/중복 이미지/샘플 리뷰/주장 가드."""

import os
import sys
import tempfile
import unittest

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
REPO_DIR = os.path.dirname(FACTORY_DIR)
sys.path.insert(0, FACTORY_DIR)

from adapters.facebook_adapter import FacebookAdapter
from core.content_compliance import find_rule_violations, load_compliance_rules
from core.marketing_master import is_sample_reviews_path
from core.publish_ledger import merge_publish_results


class TestP0Guards(unittest.TestCase):
    def test_facebook_photo_sources_never_combine_urls_and_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name in ("card1.png", "card2.png"):
                path = os.path.join(tmp, name)
                with open(path, "wb") as f:
                    f.write(b"png")
                paths.append(path)
            sources = FacebookAdapter._photo_sources(
                ["https://example.com/card1.png", "https://example.com/card2.png"],
                paths,
            )
            self.assertEqual(len(sources), 2)
            self.assertTrue(all("path" in s for s in sources))

    def test_facebook_photo_sources_dedupe_urls(self):
        sources = FacebookAdapter._photo_sources(
            ["https://example.com/a.png", "https://example.com/a.png"], []
        )
        self.assertEqual(sources, [{"url": "https://example.com/a.png"}])

    def test_sample_reviews_detection(self):
        self.assertTrue(is_sample_reviews_path("data/sample_reviews_parvogel.json"))
        self.assertTrue(is_sample_reviews_path("demo_reviews.json"))
        self.assertFalse(is_sample_reviews_path("data/parvogel_reviews.json"))

    def test_ledger_merge_never_demotes_success(self):
        merged = merge_publish_results(
            {"YouTube_Shorts": "SUCCESS (id)", "TikTok": "FAILED"},
            {"YouTube_Shorts": "FAILED", "TikTok": "SUCCESS (id2)"},
        )
        self.assertTrue(merged["YouTube_Shorts"].startswith("SUCCESS"))
        self.assertTrue(merged["TikTok"].startswith("SUCCESS"))

    def test_dangerous_claim_patterns_blocked(self):
        rules = load_compliance_rules()
        for phrase in ("수액 배제", "단독 집중 케어", "완전 회복", "100% 천연"):
            self.assertTrue(find_rule_violations(phrase, rules), phrase)

    def test_workflow_has_concurrency_guard(self):
        path = os.path.join(REPO_DIR, ".github", "workflows", "marketing-factory.yml")
        with open(path, encoding="utf-8") as f:
            workflow = f.read()
        self.assertIn("concurrency:", workflow)
        self.assertIn("group: parvogel-marketing-factory", workflow)
        self.assertIn("THREADS_ACCESS_TOKEN", workflow)


if __name__ == "__main__":
    unittest.main()


class TestP1Guards(unittest.TestCase):
    def test_bluesky_explicitly_off_until_account_created(self):
        import json
        path = os.path.join(FACTORY_DIR, "config", "channels_config.json")
        cfg = json.load(open(path, encoding="utf-8"))
        self.assertIn("Bluesky", cfg["channels"])
        self.assertFalse(cfg["channels"]["Bluesky"]["enabled"])

    def test_every_channel_has_publish_days(self):
        import json
        path = os.path.join(FACTORY_DIR, "config", "channels_config.json")
        cfg = json.load(open(path, encoding="utf-8"))
        for name, ch in cfg["channels"].items():
            self.assertTrue(ch.get("publish_days"), name)
