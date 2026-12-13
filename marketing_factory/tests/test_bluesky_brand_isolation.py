#!/usr/bin/env python3
"""
Test Suite — 블루스카이 브랜드 교차오염 차단 가드 검증 (2026-12-14)

- 퀀트랩(100-Bagger Quant Lab) 개인 계정 `hongsoonil02.bsky.social` 으로는
  파보겔 콘텐츠가 절대 발행되지 않아야 한다(네트워크 호출 0회).
- `100bagger` / `quantlab` 토큰이 들어간 핸들도 대소문자·구분자와 무관하게 차단.
- 파보겔 전용 핸들은 정상 발행되고, 레지스트리·검사 스크립트가 같은 기준을 쓴다.
"""

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
REPO_ROOT = os.path.dirname(FACTORY_DIR)
if FACTORY_DIR not in sys.path:
    sys.path.insert(0, FACTORY_DIR)

from adapters.bluesky_adapter import (  # noqa: E402
    BlueskyAdapter,
    BlueskyBrandIsolationError,
    assert_parvogel_handle,
    bluesky_handle_violation,
    forbidden_handles,
    forbidden_tokens,
    normalize_handle,
)

QUANT_HANDLE = "hongsoonil02.bsky.social"
PARVOGEL_HANDLE = "parvogel.official"

REGISTRY_PATH = os.path.join(FACTORY_DIR, "config", "brand_isolation_registry.json")
CHECK_SCRIPT_PATH = os.path.join(REPO_ROOT, "scripts", "check_brand_isolation.py")

SAMPLE_CONTENT = {
    "bluesky_text": "🐾 파보겔 1초 펌프 급여법 — 강아지 설사 응급케어\n▶ https://parvogel.kr/",
    "links": {"smartstore": "https://smartstore.naver.com/petschury/products/13718496355"},
}


def load_check_script():
    """scripts/check_brand_isolation.py 를 모듈로 로드한다."""
    spec = importlib.util.spec_from_file_location("parvogel_check_brand_isolation", CHECK_SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ok_response(payload):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = payload
    return resp


class TestBlueskyHandleGuard(unittest.TestCase):
    """어댑터 레벨 하드 가드."""

    def test_personal_quant_handle_blocked_before_network(self):
        adapter = BlueskyAdapter()
        with patch.dict(os.environ, {"BLUESKY_HANDLE": QUANT_HANDLE, "BLUESKY_PASSWORD": "pw"}, clear=False):
            with patch("adapters.bluesky_adapter.requests.post") as post:
                published = adapter.publish(dict(SAMPLE_CONTENT))
        self.assertFalse(published)
        post.assert_not_called()
        self.assertTrue(adapter.last_result.get("blocked"))
        self.assertIn("Quant Lab", adapter.last_result.get("reason", ""))

    def test_validate_config_false_for_blocked_handle(self):
        adapter = BlueskyAdapter()
        with patch.dict(os.environ, {"BLUESKY_HANDLE": QUANT_HANDLE, "BLUESKY_PASSWORD": "pw"}, clear=False):
            with patch("adapters.bluesky_adapter.requests.post") as post:
                self.assertFalse(adapter.validate_config())
        post.assert_not_called()

    def test_quantlab_tokens_blocked(self):
        blocked_handles = [
            "100bagger.bsky.social",
            "100-bagger-lab.bsky.social",
            "quantlab.bsky.social",
            "quant-lab.bsky.social",
            "Quant_Lab_Official.bsky.social",
            "@HongSoonIl02.BSky.Social",
        ]
        for handle in blocked_handles:
            with self.subTest(handle=handle):
                adapter = BlueskyAdapter()
                with patch.dict(os.environ, {"BLUESKY_HANDLE": handle, "BLUESKY_PASSWORD": "pw"}, clear=False):
                    with patch("adapters.bluesky_adapter.requests.post") as post:
                        self.assertFalse(adapter.publish(dict(SAMPLE_CONTENT)))
                post.assert_not_called()
                self.assertTrue(bluesky_handle_violation(handle))

    def test_valid_parvogel_handle_is_allowed_and_published(self):
        adapter = BlueskyAdapter()
        post = MagicMock(side_effect=[
            ok_response({"accessJwt": "jwt-token", "did": "did:plc:parvogeltest"}),
            ok_response({"uri": "at://did:plc:parvogeltest/app.bsky.feed.post/3ktest"}),
        ])
        with patch.dict(os.environ, {"BLUESKY_HANDLE": "@parvogel.official", "BLUESKY_PASSWORD": "pw"}, clear=False):
            with patch("adapters.bluesky_adapter.requests.post", post):
                published = adapter.publish(dict(SAMPLE_CONTENT))

        self.assertTrue(published)
        self.assertEqual(adapter.last_result.get("uri"), "at://did:plc:parvogeltest/app.bsky.feed.post/3ktest")
        self.assertEqual(post.call_count, 2)
        session_call, record_call = post.call_args_list
        self.assertEqual(session_call.kwargs["json"]["identifier"], "@parvogel.official")
        self.assertEqual(record_call.kwargs["json"]["repo"], "did:plc:parvogeltest")
        self.assertIn("파보겔", record_call.kwargs["json"]["record"]["text"])

    def test_validate_config_true_for_valid_handle(self):
        adapter = BlueskyAdapter()
        with patch.dict(os.environ, {"BLUESKY_HANDLE": PARVOGEL_HANDLE, "BLUESKY_PASSWORD": "pw"}, clear=False):
            self.assertTrue(adapter.validate_config())

    def test_missing_credentials_skipped_not_brand_violation(self):
        adapter = BlueskyAdapter()
        env = {k: v for k, v in os.environ.items() if k not in ("BLUESKY_HANDLE", "BLUESKY_PASSWORD")}
        with patch.dict(os.environ, env, clear=True):
            with patch("adapters.bluesky_adapter.requests.post") as post:
                self.assertFalse(adapter.publish(dict(SAMPLE_CONTENT)))
        post.assert_not_called()
        self.assertIsNone(bluesky_handle_violation(""))
        self.assertIsNone(bluesky_handle_violation(None))

    def test_assert_parvogel_handle_raises_and_normalizes(self):
        with self.assertRaises(BlueskyBrandIsolationError):
            assert_parvogel_handle(QUANT_HANDLE)
        self.assertEqual(assert_parvogel_handle("@Parvogel.Official"), "parvogel.official")
        self.assertEqual(normalize_handle("  @PARVOGEL.OFFICIAL "), "parvogel.official")

    def test_no_warning_noise_when_handle_missing(self):
        adapter = BlueskyAdapter()
        env = {k: v for k, v in os.environ.items() if k not in ("BLUESKY_HANDLE", "BLUESKY_PASSWORD")}
        with patch.dict(os.environ, env, clear=True):
            with patch("builtins.print") as printed:
                self.assertFalse(adapter.validate_config())
        self.assertIsNone(adapter.blocked_reason)
        self.assertFalse(any("[WARN] Bluesky handle" in str(c) for c in printed.call_args_list))


class TestRegistryIsolation(unittest.TestCase):
    """레지스트리가 퀀트랩 계정을 파보겔 트랙에서 명시적으로 배제하는지."""

    def setUp(self):
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            self.registry = json.load(f)

    def test_policy_denylist_lists_quant_account(self):
        denylist = self.registry["policy"]["bluesky_handle_denylist"]
        self.assertIn(QUANT_HANDLE, denylist["exact_handles"])
        self.assertIn("100bagger", denylist["substrings"])
        self.assertIn("quantlab", denylist["substrings"])

    def test_adapter_reads_registry_denylist(self):
        self.assertIn(QUANT_HANDLE, forbidden_handles())
        self.assertIn("100bagger", forbidden_tokens())
        self.assertIn("quantlab", forbidden_tokens())

    def test_two_track_channels_keep_bluesky_separate(self):
        tracks = self.registry["two_track_channels"]
        quant_handle = tracks["TRACK_1_QUANT_LAB"]["channels"]["bluesky"]["handle"]
        parvogel = tracks["TRACK_2_PARVOGEL_AGRO"]["channels"]["bluesky"]
        self.assertEqual(quant_handle, QUANT_HANDLE)
        self.assertNotEqual(normalize_handle(parvogel["handle"]), QUANT_HANDLE)
        self.assertIn(QUANT_HANDLE, parvogel["forbidden_handles"])
        self.assertIn("100bagger", parvogel["forbidden_substrings"])

    def test_live_registry_passes_brand_isolation_check(self):
        script = load_check_script()
        self.assertEqual(script.check_bluesky_channels(REPO_ROOT), [])


class TestBrandIsolationScript(unittest.TestCase):
    """scripts/check_brand_isolation.py 가 레지스트리·.env 오염을 실제로 잡는지."""

    def _write_registry(self, root, parvogel_handle, extra_forbidden=None):
        registry = {
            "version": "test",
            "policy": {"bluesky_handle_denylist": {"exact_handles": [], "substrings": []}},
            "two_track_channels": {
                "TRACK_1_QUANT_LAB": {"channels": {"bluesky": {"handle": QUANT_HANDLE}}},
                "TRACK_2_PARVOGEL_AGRO": {
                    "channels": {
                        "bluesky": {
                            "handle": parvogel_handle,
                            "forbidden_handles": extra_forbidden or [],
                        }
                    }
                },
            },
        }
        config_dir = os.path.join(root, "marketing_factory", "config")
        os.makedirs(config_dir, exist_ok=True)
        with open(os.path.join(config_dir, "brand_isolation_registry.json"), "w", encoding="utf-8") as f:
            json.dump(registry, f, ensure_ascii=False)

    def test_registry_with_quant_handle_in_parvogel_track_fails(self):
        script = load_check_script()
        with tempfile.TemporaryDirectory() as tmp:
            self._write_registry(tmp, QUANT_HANDLE)
            violations = script.check_bluesky_channels(tmp)
        self.assertTrue(any("TRACK_2_PARVOGEL_AGRO" in v for v in violations))

    def test_registry_with_clean_parvogel_handle_passes(self):
        script = load_check_script()
        with tempfile.TemporaryDirectory() as tmp:
            self._write_registry(tmp, "@parvogel.official")
            self.assertEqual(script.check_bluesky_channels(tmp), [])

    def test_env_preflight_blocks_quant_handle(self):
        script = load_check_script()
        with tempfile.TemporaryDirectory() as tmp:
            self._write_registry(tmp, "@parvogel.official")
            with open(os.path.join(tmp, ".env"), "w", encoding="utf-8") as f:
                f.write("BLUESKY_HANDLE=hongsoonil02.bsky.social\nBLUESKY_PASSWORD=x\n")
            violations = script.check_bluesky_channels(tmp)
        self.assertTrue(any(".env: BLUESKY_HANDLE" in v for v in violations))

    def test_env_preflight_allows_parvogel_handle(self):
        script = load_check_script()
        with tempfile.TemporaryDirectory() as tmp:
            self._write_registry(tmp, "@parvogel.official")
            with open(os.path.join(tmp, ".env"), "w", encoding="utf-8") as f:
                f.write("BLUESKY_HANDLE=parvogel.official\nBLUESKY_PASSWORD=x\n")
            self.assertEqual(script.check_bluesky_channels(tmp), [])


if __name__ == "__main__":
    unittest.main()
