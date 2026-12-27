"""2026-12-27 마케팅 팩토리 실패 재발 방지 및 네이버 블로그 draft_only 전환 테스트.

- #128 (2026-12-27, 일요일): IG/FB 휴식일(SKIPPED_REST_DAY) + TikTok INBOX_DRAFT + YouTube SUCCESS
  상황에서 STRICT FAIL이 오탐 실패하지 않아야 한다.
- 실제 실행 대상이 모두 실패/누락된 경우에는 여전히 STRICT FAIL로 비정상 종료해야 한다.
- 네이버 블로그는 버드(Bird) 이관에 따라 publish_mode=draft_only 여야 한다.
"""
import json
import os
import sys

FACTORY = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.abspath(FACTORY))


def _evaluate_core_video_gate(results: dict) -> tuple[bool, int, int, int]:
    """marketing_master.py의 핵심 영상 채널 STRICT FAIL 판정 로직과 동일한 기준 검증."""
    core_video = ("YouTube_Shorts", "Instagram_Reels", "TikTok", "Facebook_Page")
    skip_prefixes = ("SKIPPED_REST_DAY", "SKIPPED_SCHEDULE", "DISABLED", "SKIPPED_DRAFT_ONLY")
    eligible_core = [k for k in core_video if not str(results.get(k, "")).startswith(skip_prefixes)]
    ok_prefixes = ("SUCCESS", "INBOX_DRAFT")
    core_ok = sum(1 for k in eligible_core if str(results.get(k, "")).startswith(ok_prefixes))
    required_ok = min(2, len(eligible_core))
    should_fail = required_ok > 0 and core_ok < required_ok
    return should_fail, core_ok, len(eligible_core), required_ok


def test_naver_blog_is_draft_only():
    cfg_path = os.path.join(FACTORY, "config", "channels_config.json")
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    naver = cfg["channels"]["Naver_Blog"]
    assert naver["enabled"] is True
    assert naver["publish_mode"] == "draft_only"


def test_sunday_rest_day_and_tiktok_inbox_draft_passes_gate():
    # run #128 실제 결과 재현
    results = {
        "YouTube_Shorts": "SUCCESS (https://youtube.com/shorts/F5kqP9ilYVg)",
        "Instagram_Reels": "SKIPPED_REST_DAY (요일 로테이션: 휴식)",
        "TikTok": "INBOX_DRAFT (v_inbox_file~v2.7723783738869729288)",
        "Facebook_Page": "SKIPPED_REST_DAY (요일 로테이션: 휴식)",
    }
    should_fail, core_ok, eligible, required = _evaluate_core_video_gate(results)
    assert not should_fail
    assert (core_ok, eligible, required) == (2, 2, 2)


def test_core_video_gate_still_fails_when_eligible_channels_fail():
    results = {
        "YouTube_Shorts": "SUCCESS (https://youtube.com/shorts/abc)",
        "Instagram_Reels": "FAILED",
        "TikTok": "FAILED",
        "Facebook_Page": "SKIPPED_REST_DAY (요일 로테이션: 휴식)",
    }
    should_fail, core_ok, eligible, required = _evaluate_core_video_gate(results)
    assert should_fail
    assert (core_ok, eligible, required) == (1, 3, 2)


def test_marketing_master_contains_rest_day_and_inbox_draft_gate():
    src_path = os.path.join(FACTORY, "core", "marketing_master.py")
    with open(src_path, encoding="utf-8") as f:
        src = f.read()
    assert 'skip_prefixes = ("SKIPPED_REST_DAY"' in src
    assert 'ok_prefixes = ("SUCCESS", "INBOX_DRAFT")' in src
    assert "naver_draft_file" in src
    assert "[NAVER DRAFT READY]" in src
