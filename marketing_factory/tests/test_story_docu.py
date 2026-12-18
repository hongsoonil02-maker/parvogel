#!/usr/bin/env python3
"""
Test Suite — 파보겔 리얼 임상 스토리텔링 다큐(real_clinical_docu) 주력 라우팅 검증
- 7일 모두 YouTube Shorts·Instagram Reels가 real_clinical_docu로 라우팅되는지
- 요일별 사건·경과 중심 훅이 서로 중복되지 않는지(7종)
- 4비트 회복 아크(crisis → standing → eating → 엔드카드) 플랜과 자산 풀
- 수요일 gomi_parrot_proof 포함 및 마지막 3~4초 bottle_front.png 엔드카드
- 워크플로 기본값 auto_mix 가 story_docu 트랙으로 해석되는지
- 브랜드 격리·사료관리법 금지 토큰 부재
"""

import json
import os
import re
import sys
import unittest

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
sys.path.insert(0, FACTORY_DIR)

from core.content_enricher import ParvogelContentEnricher
from core.content_compliance import find_rule_violations, load_compliance_rules
from core.video_maker import (
    ParvogelVideoMaker,
    STORY_DOCU_ASSET_POOL,
    STORY_DOCU_ENDCARD_REL,
    STORY_DOCU_GOMI_BEATS,
)
from core.marketing_master import ParvogelMarketingMaster

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

FORBIDDEN_TOKENS = [
    "몬스멕타", "monsmecta", "로타갈", "베타콜", "에스앤제이",
    "송아지", "자돈", "무료샘플", "무료 샘플", "상비약", "상비제",
    "박선생", "온라인동물병원", "정식허가", "몽모릴로나이트",
    "koreaagro/products/11119190020", "vp/products/8454837497",
]


class TestStoryDocuRollout(unittest.TestCase):

    def setUp(self):
        self.calendar_path = os.path.join(FACTORY_DIR, "data", "daily_calendar.json")
        with open(self.calendar_path, "r", encoding="utf-8") as f:
            self.calendar = json.load(f)
        self.schedule = self.calendar["schedule"]
        self.enricher = ParvogelContentEnricher()
        self.video_maker = ParvogelVideoMaker()

    def test_all_days_route_youtube_and_reels_to_real_clinical_docu(self):
        for day in DAYS:
            theme = self.schedule[day]
            self.assertEqual(theme.get("youtube_format"), "real_clinical_docu", day)
            self.assertEqual(theme.get("reels_format"), "real_clinical_docu", day)
            narrative = self.enricher.generate_narrative(day)
            self.assertEqual(narrative.get("youtube_format"), "real_clinical_docu", day)
            self.assertEqual(narrative.get("reels_format"), "real_clinical_docu", day)

    def test_seven_unique_time_crisis_turnaround_hooks(self):
        hooks = [self.schedule[day].get("docu_hook", "") for day in DAYS]
        self.assertEqual(len(set(hooks)), 7, "요일별 docu_hook 7종이 서로 달라야 한다")
        time_pattern = re.compile(r"(새벽|밤|저녁|오전|오후|\d+\s*시)")
        for day, hook in zip(DAYS, hooks):
            self.assertTrue(time_pattern.search(hook), f"{day}: 구체적 시간 표현 없음 -> {hook}")
            self.assertGreaterEqual(len(hook), 18, f"{day}: 훅이 너무 짧음 -> {hook}")
            # 제품명 나열형 훅 금지
            self.assertNotIn("상비템 파보겔", hook)
            self.assertNotIn("파보겔 응급", hook)
            narrative = self.enricher.generate_narrative(day)
            self.assertEqual(narrative.get("headline"), hook, f"{day}: 제목이 사건·경과 훅이어야 한다")

    def test_docu_badges_and_four_beat_captions(self):
        for day in DAYS:
            theme = self.schedule[day]
            self.assertTrue(theme.get("docu_badge"), day)
            captions = theme.get("docu_captions") or {}
            self.assertEqual(set(captions.keys()), {"crisis", "standing", "eating", "endcard"}, day)
            self.assertIn("고정댓글", captions["endcard"], day)
            if day == "Wednesday":
                self.assertEqual(theme.get("docu_extra_clip"), "gomi_parrot_proof")
            else:
                self.assertNotIn("gomi_parrot_proof", theme.get("docu_extra_clip") or "")

    def test_calendar_and_narratives_have_no_forbidden_tokens(self):
        blob = json.dumps(self.calendar, ensure_ascii=False).lower()
        for tok in FORBIDDEN_TOKENS:
            self.assertNotIn(tok.lower(), blob, f"Forbidden token '{tok}' in daily_calendar.json")
        rules = load_compliance_rules()
        self.assertEqual(find_rule_violations(blob, rules), [])

        for day in DAYS:
            narrative = self.enricher.generate_narrative(day)
            nblob = json.dumps(narrative, ensure_ascii=False).lower()
            for tok in FORBIDDEN_TOKENS:
                self.assertNotIn(tok.lower(), nblob, f"Forbidden token '{tok}' in {day} narrative")
            self.assertEqual(find_rule_violations(nblob, rules), [], day)

    def test_story_docu_plan_has_four_beats_and_endcard(self):
        for day in DAYS:
            plan = self.video_maker.build_story_docu_plan(2026, day)
            beats = plan["beats"]
            self.assertEqual([b["role"] for b in beats], ["crisis", "standing", "eating"], day)
            for beat in beats:
                self.assertIn(beat["kind"], ("video", "image"))
                self.assertGreater(beat["duration"], 2.0)
                self.assertTrue(beat["label"], day)
            self.assertEqual(plan["endcard"]["rel_path"], STORY_DOCU_ENDCARD_REL)
            self.assertEqual(STORY_DOCU_ENDCARD_REL, "public/images/bottle_front.png")
            self.assertGreaterEqual(plan["endcard"]["seconds"], 3.0)
            self.assertLessEqual(plan["endcard"]["seconds"], 4.0)
            self.assertEqual(plan["endcard"]["cta"], "고정댓글에서 공식 구매처 확인")
            self.assertTrue(plan["hook"])
            self.assertTrue(plan["top_badge"])

    def test_wednesday_includes_gomi_parrot_proof(self):
        plan = self.video_maker.build_story_docu_plan(51, "Wednesday")
        self.assertTrue(plan["gomi_parrot_proof"])
        self.assertTrue(all(b.get("gomi_parrot_proof") for b in plan["beats"]))
        gomi_paths = [b["rel_path"] for b in plan["beats"]]
        self.assertEqual(gomi_paths, [p for p, _ in STORY_DOCU_GOMI_BEATS])
        self.assertTrue(any("gomi" in p for p in gomi_paths))

    def test_week_rotation_covers_all_clinical_clips(self):
        clips = []
        for day in DAYS:
            plan = self.video_maker.build_story_docu_plan(51, day)
            for beat in plan["beats"]:
                if beat["kind"] == "video":
                    clips.append(beat["rel_path"])
        joined = "\n".join(clips)
        for expected in (
            "parvogel_case_01_seizure.mp4",
            "parvogel_case_02_lethargy.mp4",
            "parvogel_case_03_standing.mp4",
            "parvogel_case_04_alertness.mp4",
            "parvogel_case_05_eating.mp4",
            "김동준원장_동영상 4-1.mp4",
            "김동준원장_동영상 6-1.mp4",
        ):
            self.assertIn(expected, joined, f"일주일 로테이션에 {expected} 누락")
        pool_all = STORY_DOCU_ASSET_POOL["crisis"] + STORY_DOCU_ASSET_POOL["standing"] + STORY_DOCU_ASSET_POOL["eating"]
        for clip in clips:
            self.assertIn(os.path.basename(clip), pool_all)

    def test_plans_are_non_duplicate_across_days_and_weeks(self):
        def sig(plan):
            return (
                tuple(plan["clip_sequence"]),
                plan["endcard"]["seconds"],
                tuple(round(b["duration"], 2) for b in plan["beats"]),
                tuple(round(b.get("start", 0.0), 2) for b in plan["beats"]),
                plan["top_badge"],
                plan["hook"],
            )

        for week in (51, 52, 1):
            sigs = [sig(self.video_maker.build_story_docu_plan(week, day)) for day in DAYS]
            self.assertEqual(len(set(sigs)), 7, f"W{week}: 요일별 다큐 플랜이 중복되면 안 된다")

        for day in DAYS:
            s51 = sig(self.video_maker.build_story_docu_plan(51, day))
            s52 = sig(self.video_maker.build_story_docu_plan(52, day))
            self.assertNotEqual(s51, s52, f"{day}: 주차별로 플랜이 달라져야 한다")

    def test_auto_mix_track_resolves_to_story_docu_every_day(self):
        self.assertEqual(ParvogelMarketingMaster.STORY_DOCU_TRACK, "story_docu")
        for day in DAYS:
            self.assertEqual(
                ParvogelMarketingMaster.resolve_active_track("auto_mix", day, ""),
                "story_docu",
                day,
            )
        # 명시적으로 리뷰 후크 요일을 켜면 그 요일만 review_hook
        self.assertEqual(ParvogelMarketingMaster.resolve_active_track("auto_mix", "Tuesday", "Tuesday,Friday"), "review_hook")
        self.assertEqual(ParvogelMarketingMaster.resolve_active_track("auto_mix", "Monday", "Tuesday,Friday"), "story_docu")
        self.assertEqual(ParvogelMarketingMaster.resolve_active_track("review_hook", "Monday", ""), "review_hook")
        self.assertEqual(ParvogelMarketingMaster.resolve_active_track("real_clinical_docu", "Monday", ""), "story_docu")

        narrative = self.enricher.generate_narrative("Monday")
        self.assertTrue(ParvogelMarketingMaster.is_story_docu_track("auto_mix", narrative))
        self.assertTrue(ParvogelMarketingMaster.is_story_docu_track("story_docu", {}))
        self.assertFalse(ParvogelMarketingMaster.is_story_docu_track("standard", {"youtube_format": "ranking"}))


if __name__ == "__main__":
    unittest.main()
