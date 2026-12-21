#!/usr/bin/env python3
"""
회귀 테스트 — 소셜 캡션 준법 고지문 & 주간 리포트 시점 자동 보정
- 인스타 릴스·페이스북 페이지·스레드 초안·유튜브 쇼츠 캡션 하단에 동일한 보조사료 고지문이 들어간다.
- 정적 포스트(인스타 캐러셀/사진) 캡션에도 같은 고지문이 들어간다.
- 주간 리포트는 월요일(KST) 실행이거나 현재 주차 발행 기록이 0건이면 직전 완료 주(월~일)를 집계한다.
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
REPO_ROOT = os.path.dirname(FACTORY_DIR)
if FACTORY_DIR not in sys.path:
    sys.path.insert(0, FACTORY_DIR)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from core.content_compliance import SOCIAL_DISCLAIMER  # noqa: E402
from core.content_formatter import ParvogelContentFormatter  # noqa: E402
from core.social_post_factory import ParvogelStaticPostFactory  # noqa: E402

KST = timezone(timedelta(hours=9))


class TestSocialDisclaimer(unittest.TestCase):
    def setUp(self):
        self.formatter = ParvogelContentFormatter(now=datetime(2026, 12, 21, 9, 0, tzinfo=KST))
        self.narrative = {
            "headline": "새벽 강아지 물설사 골든타임 대처법",
            "subheadline": "주사기 없이 입가에 대고 1초 펌프",
            "pain_point": "갑작스러운 설사로 기력이 빠진 아이",
            "video_highlight": "투약 3일 차에 밥그릇을 비운 기록",
            "clinical_solution": "초미세 나노 몬모릴로나이트가 장 점막을 코팅합니다.",
            "theme_id": "dog_emergency_2040",
        }

    def test_captions_end_with_social_disclaimer(self):
        self.assertIn("질병 치료를 대체하지 않", SOCIAL_DISCLAIMER)
        self.assertIn("혈변·구토·무기력", SOCIAL_DISCLAIMER)
        self.assertIn("동물병원 진료를 권장", SOCIAL_DISCLAIMER)

        channels = self.formatter.format_all_channels(self.narrative)
        self.assertIn(SOCIAL_DISCLAIMER, channels["Instagram_Reels"]["caption"])
        self.assertIn(SOCIAL_DISCLAIMER, channels["Facebook_Page"]["caption"])
        self.assertIn(SOCIAL_DISCLAIMER, channels["Threads"]["main_post"])
        self.assertIn(SOCIAL_DISCLAIMER, channels["YouTube_Shorts"]["description"])

    def test_static_caption_includes_social_disclaimer(self):
        factory = ParvogelStaticPostFactory()
        plan = {
            "format": "photo",
            "theme_id": "dog_emergency_2040",
            "creative_id": "regression-test",
            "date": "2026-12-21",
            "hook_style": "empathy",
        }
        caption = factory.build_caption(plan, self.narrative)
        self.assertIn(SOCIAL_DISCLAIMER, caption)
        self.assertNotIn("http", caption.lower())


class TestWeeklyReviewAutoPeriod(unittest.TestCase):
    def _run_review(self, now, dates):
        import core.weekly_review as wr

        tmp = tempfile.mkdtemp()
        ledger_path = os.path.join(tmp, "published_ledger.json")
        with open(ledger_path, "w", encoding="utf-8") as f:
            json.dump(
                [
                    {
                        "date": day,
                        "theme": "파보겔 마케팅",
                        "publish_results": {"Instagram_Reels": "SUCCESS", "YouTube_Shorts": "SUCCESS"},
                    }
                    for day in dates
                ],
                f,
                ensure_ascii=False,
            )
        old = (wr.REPORTS_DIR, wr.DB_PATH, wr.LEDGER_PATH)
        wr.REPORTS_DIR = os.path.join(tmp, "reports")
        os.makedirs(wr.REPORTS_DIR, exist_ok=True)
        wr.DB_PATH = os.path.join(tmp, "weekly_review.db")
        wr.LEDGER_PATH = ledger_path
        try:
            review = wr.WeeklyReview(now=now)
            return review, review.generate_weekly_report()
        finally:
            wr.REPORTS_DIR, wr.DB_PATH, wr.LEDGER_PATH = old

    LEDGER_DATES = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-20"]

    def test_monday_kst_run_rolls_back_to_previous_completed_week(self):
        # 2026-12-21(월) 01:30 KST — 워크플로 지연으로 월요일 새벽에 실행된 경우
        review, report = self._run_review(datetime(2026, 12, 21, 1, 30, tzinfo=KST), self.LEDGER_DATES)
        self.assertTrue(review.last_week)
        self.assertEqual(review.auto_last_week_reason, "monday_run")
        self.assertEqual(report["period"]["start"], "2026-12-14")
        self.assertEqual(report["period"]["end"], "2026-12-20")
        self.assertEqual(report["content_analysis"]["total_posts"], 12)

    def test_weekend_run_keeps_current_week_when_it_has_posts(self):
        # 2026-12-20(일) 21:00 KST — 정상 스케줄 실행. 이번 주(12/14~12/20)를 그대로 집계
        review, report = self._run_review(datetime(2026, 12, 20, 21, 0, tzinfo=KST), self.LEDGER_DATES)
        self.assertFalse(review.last_week)
        self.assertEqual(review.auto_last_week_reason, "")
        self.assertEqual(report["period"]["start"], "2026-12-14")
        self.assertEqual(report["content_analysis"]["total_posts"], 12)

    def test_empty_current_week_falls_back_to_previous_week(self):
        # 2026-12-23(수) — 이번 주(12/21~12/27) 기록이 0건이면 직전 완료 주로 자동 전환
        review, report = self._run_review(datetime(2026, 12, 23, 12, 0, tzinfo=KST), self.LEDGER_DATES)
        self.assertTrue(review.last_week)
        self.assertEqual(review.auto_last_week_reason, "current_week_empty")
        self.assertEqual(report["period"]["start"], "2026-12-14")
        self.assertEqual(report["period"]["end"], "2026-12-20")
        self.assertGreater(report["content_analysis"]["total_posts"], 0)


if __name__ == "__main__":
    unittest.main()
