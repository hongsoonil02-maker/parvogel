#!/usr/bin/env python3
"""
Test Suite — 파보겔 정적 포스트 트랙(카드뉴스·사진·텍스트) 및 인스타/페이스북 어댑터 확장 검증 (2026-12-15)

검증 축
1. 로테이션: 요일→포맷 표, --post-type 오버라이드, 주말 휴식
2. 중복 방지 가드: (테마×포맷×크리에이티브) 21일 재사용 금지, 캡션 유사도 0.8, 이미지 해시
3. 카드 생성: 1080×1350 5장, 보조사료 고지, 준법·브랜드 격리 통과
4. 링크 위생: 본문 캡션 링크 금지 + 첫 댓글에 parvogel.kr·쿠팡·G마켓, 스마트스토어 제외
5. 어댑터: 인스타 IMAGE/CAROUSEL 컨테이너 + 첫 댓글, 페이스북 사진/다중사진/텍스트 분기 + 첫 댓글
6. 이미지 호스팅: 공개 URL 확보·검증·폴백 리포트
"""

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

from core.image_hosting import host_images, object_name_for, verify_public_url  # noqa: E402
from core.social_post_factory import CARD_SIZE, ParvogelStaticPostFactory  # noqa: E402
from core.static_post_rotation import (  # noqa: E402
    FORMAT_CAROUSEL,
    FORMAT_PHOTO,
    FORMAT_REEL,
    FORMAT_REST,
    StaticPostRotation,
    caption_similarity,
    entry_key,
    format_for_day,
    load_rotation_config,
)
from adapters.facebook_adapter import FacebookAdapter  # noqa: E402
from adapters.instagram_adapter import InstagramAdapter  # noqa: E402

IG_ID = "17841400000000001"
PAGE_ID = "100000000000001"

NARRATIVE = {
    "theme_id": "dog_emergency_2040",
    "headline": "새벽 강아지 물설사, 1초 펌프로 준비",
    "subheadline": "주사기 없이 입가에 톡 — 체내 흡수 0% 장 점막 코팅",
    "pain_point": "갑작스러운 구토와 물설사로 기력이 빠진 아이를 보면 보호자는 무엇부터 해야 할지 막막합니다.",
    "clinical_solution": "초미세 나노 몬모릴로나이트가 짓무른 장 점막을 물리적으로 덮어 독소 흡수를 줄입니다.",
}

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def resp(status_code=200, payload=None, text=""):
    mocked = MagicMock()
    mocked.status_code = status_code
    mocked.json.return_value = payload if payload is not None else {}
    mocked.text = text
    return mocked


class ServingRouter:
    """URL과 파라미터에 따라 응답을 돌려주는 가짜 requests.post/get 라우터."""

    def __init__(self):
        self.posts = []
        self.gets = []
        self._counter = 0

    def _next_id(self, prefix="1789"):
        self._counter += 1
        return f"{prefix}0000000{self._counter:02d}"

    def post(self, url, data=None, files=None, json=None, timeout=None, headers=None):
        data = data or {}
        self.posts.append({"url": url, "data": data, "json": json})
        if "/media_publish" in url:
            return resp(200, {"id": self._next_id("179")})
        if url.endswith("/media"):
            return resp(200, {"id": self._next_id()})
        if "/comments" in url:
            return resp(200, {"id": self._next_id("180")})
        if url.endswith("/photos"):
            return resp(200, {"id": self._next_id("181")})
        if url.endswith("/feed"):
            return resp(200, {"id": f"{PAGE_ID}_555"})
        if "/videos" in url:
            return resp(200, {"id": "video-1"})
        return resp(200, {"id": self._next_id()})

    def get(self, url, params=None, timeout=None, allow_redirects=None, stream=None, headers=None):
        self.gets.append({"url": url, "params": params})
        if "fields=status_code" in str(params):
            return resp(200, {"status_code": "FINISHED"})
        if "post_id" in str(params):
            return resp(200, {"post_id": f"{PAGE_ID}_777"})
        if "permalink" in str(params):
            return resp(200, {"permalink": "https://www.instagram.com/p/TEST/"})
        return resp(200, {"data": []})


class TestRotationSchedule(unittest.TestCase):
    def setUp(self):
        self.config = load_rotation_config()

    def test_weekday_formats_match_config(self):
        expected = {
            "Monday": FORMAT_CAROUSEL,
            "Tuesday": FORMAT_REEL,
            "Wednesday": FORMAT_PHOTO,
            "Thursday": FORMAT_CAROUSEL,
            "Friday": FORMAT_REEL,
            "Saturday": FORMAT_PHOTO,
            "Sunday": FORMAT_REST,
        }
        for day, fmt in expected.items():
            self.assertEqual(format_for_day(day, self.config)["format"], fmt, day)

    def test_instagram_is_not_reels_every_day(self):
        formats = [format_for_day(day, self.config)["format"] for day in DAYS]
        self.assertEqual(formats.count(FORMAT_REEL), 2)
        self.assertEqual(formats.count(FORMAT_CAROUSEL), 2)
        self.assertEqual(formats.count(FORMAT_PHOTO), 2)
        self.assertEqual(formats.count(FORMAT_REST), 1)

    def test_post_type_overrides(self):
        self.assertEqual(format_for_day("Sunday", self.config, post_type="static")["format"], FORMAT_CAROUSEL)
        self.assertEqual(format_for_day("Monday", self.config, post_type="reel")["format"], FORMAT_REEL)
        self.assertEqual(format_for_day("Thursday", self.config, post_type="static")["format"], FORMAT_CAROUSEL)

    def test_rest_day_has_no_candidates(self):
        rotation = StaticPostRotation(history_path=os.path.join(tempfile.mkdtemp(), "history.json"))
        self.assertEqual(rotation.ordered_candidates("Sunday", theme_id="home_first_aid_kit"), [])


class TestRepeatGuard(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.history_path = os.path.join(self.tmpdir, "static_post_history.json")

    def test_three_weeks_of_same_weekday_use_distinct_creatives(self):
        """21일 창에서 같은 (테마×포맷) 조합이 3번 나와도 크리에이티브는 겹치지 않아야 한다."""
        used = {}
        for week in range(3):
            rotation = StaticPostRotation(history_path=self.history_path)
            day = "Monday"
            date = f"2026-12-{7 + week * 7:02d}"
            candidates = rotation.ordered_candidates(day, date=date, theme_id="dog_emergency_2040")
            self.assertTrue(candidates, "후보가 있어야 한다")
            chain = [c["rotation_key"] for c in candidates]
            reused = [key for key in chain if key in used]
            fresh = [key for key in chain if key not in used]
            self.assertTrue(fresh, "남은 새 조합이 있어야 한다")
            chosen = fresh[0]
            self.assertNotIn(chosen, used)
            used[chosen] = date
            rotation.record(candidates[0] if candidates[0]["rotation_key"] == chosen else next(
                c for c in candidates if c["rotation_key"] == chosen
            ), caption=f"캡션 {week}", image_hashes=[f"hash-{week}"])
        self.assertEqual(len(set(used)), 3)

    def test_key_inside_guard_window_is_deprioritized(self):
        rotation = StaticPostRotation(history_path=self.history_path)
        candidates = rotation.ordered_candidates("Monday", date="2026-12-14", theme_id="dog_emergency_2040")
        first = candidates[0]
        rotation.record(first, caption="오늘의 캡션", image_hashes=["abc"])
        again = StaticPostRotation(history_path=self.history_path)
        next_candidates = again.ordered_candidates("Monday", date="2026-12-21", theme_id="dog_emergency_2040")
        self.assertNotEqual(next_candidates[0]["rotation_key"], first["rotation_key"])

    def test_caption_similarity_guard(self):
        rotation = StaticPostRotation(history_path=self.history_path)
        plan = rotation.ordered_candidates("Monday", date="2026-12-14", theme_id="dog_emergency_2040")[0]
        base = "새벽 강아지 물설사, 1초 펌프로 준비. 주사기 없이 입가에 톡."
        rotation.record(plan, caption=base, image_hashes=["h1"])
        again = StaticPostRotation(history_path=self.history_path)
        plan2 = again.ordered_candidates("Monday", date="2026-12-15", theme_id="dog_emergency_2040")[0]
        near_duplicate = base + " 거의 같은 문장"
        self.assertIsNotNone(again.caption_conflict(near_duplicate, plan2))
        self.assertIsNone(again.caption_conflict("완전히 다른 새 문장입니다. 오늘은 주말 대비 점검.", plan2))
        self.assertGreater(caption_similarity(near_duplicate, base), 0.8)

    def test_image_hash_guard(self):
        rotation = StaticPostRotation(history_path=self.history_path)
        plan = rotation.ordered_candidates("Monday", date="2026-12-14", theme_id="dog_emergency_2040")[0]
        rotation.record(plan, caption="캡션", image_hashes=["deadbeef"])
        again = StaticPostRotation(history_path=self.history_path)
        self.assertIsNotNone(again.image_conflict(["deadbeef"]))
        self.assertIsNone(again.image_conflict(["cafebabe"]))

    def test_history_entries_are_pruned_and_saved(self):
        rotation = StaticPostRotation(history_path=self.history_path)
        plan = rotation.ordered_candidates("Monday", date="2026-12-14", theme_id="dog_emergency_2040")[0]
        rotation.record(plan, caption="캡션", image_hashes=["h"])
        with open(self.history_path, encoding="utf-8") as f:
            stored = json.load(f)
        self.assertEqual(len(stored["entries"]), 1)
        self.assertEqual(stored["entries"][0]["rotation_key"], plan["rotation_key"])


class TestStaticPostFactory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp()
        cls.rotation = StaticPostRotation(history_path=os.path.join(cls.tmpdir, "h.json"))
        cls.factory = ParvogelStaticPostFactory()

    def _plan(self, day="Thursday", theme="poodle_7day_miracle", post_type="auto"):
        return self.rotation.ordered_candidates(day, theme_id=theme, post_type=post_type)[0]

    def test_carousel_builds_five_cards_with_required_order(self):
        out = os.path.join(self.tmpdir, "carousel")
        package = self.factory.build_package(self._plan(), NARRATIVE, out)
        self.assertEqual(package["media_type"], "CAROUSEL")
        self.assertEqual([c["kind"] for c in package["cards"]], ["hook", "misconception", "principle", "table", "cta"])
        self.assertEqual(len(package["images"]), 5)
        for path in package["images"]:
            self.assertTrue(os.path.exists(path))
            from PIL import Image
            with Image.open(path) as img:
                self.assertEqual(img.size, CARD_SIZE)

    def test_last_card_contains_supplementary_feed_disclosure(self):
        package = self.factory.build_package(self._plan(), NARRATIVE, os.path.join(self.tmpdir, "disclosure"))
        cta = package["cards"][-1]
        self.assertIn("보조사료", cta["disclaimer"])
        self.assertIn("의약품이 아닙니다", cta["disclaimer"])
        self.assertIn("수의사 진료", cta["disclaimer"])

    def test_caption_has_no_links_and_first_comment_has_market_links(self):
        package = self.factory.build_package(self._plan(), NARRATIVE, os.path.join(self.tmpdir, "links"))
        self.assertNotIn("http", package["caption"].lower())
        comment = package["first_comment"]
        self.assertIn("https://parvogel.kr/", comment)
        self.assertIn("9690739565", comment)
        self.assertIn("4876751217", comment)
        self.assertNotIn("smartstore", comment.lower())
        self.assertIn("보조사료", comment)

    def test_package_passes_compliance_and_brand_guards(self):
        from core.content_compliance import find_rule_violations, load_compliance_rules

        package = self.factory.build_package(self._plan(), NARRATIVE, os.path.join(self.tmpdir, "guard"))
        rules = load_compliance_rules()
        for field in ("caption", "first_comment", "body"):
            self.assertEqual(find_rule_violations(package[field], rules), [], field)
        blob = json.dumps(package, ensure_ascii=False)
        for token in ("몬스멕타", "monsmecta", "에스앤제이", "로타갈", "상비약"):
            self.assertNotIn(token, blob.lower() if token.isascii() else blob, token)

    def test_link_guard_rejects_link_in_caption(self):
        package = self.factory.build_package(self._plan(), NARRATIVE, os.path.join(self.tmpdir, "linkguard"))
        bad = dict(package)
        bad["caption"] = package["caption"] + "\n구매: https://parvogel.kr/"
        with self.assertRaises(ValueError):
            self.factory.assert_package_safe(bad)

    def test_link_guard_rejects_paused_smartstore(self):
        package = self.factory.build_package(self._plan(), NARRATIVE, os.path.join(self.tmpdir, "paused"))
        bad = dict(package)
        bad["first_comment"] = package["first_comment"] + "\n▶ 네이버 스마트스토어: https://smartstore.naver.com/x"
        with self.assertRaises(ValueError):
            self.factory.assert_package_safe(bad)

    def test_photo_post_renders_single_card(self):
        package = self.factory.build_package(
            self._plan(day="Wednesday", theme="bird_parrot_special"), NARRATIVE, os.path.join(self.tmpdir, "photo")
        )
        self.assertEqual(package["media_type"], "IMAGE")
        self.assertEqual(len(package["images"]), 1)

    def test_text_post_has_no_images(self):
        plan = self._plan(day="Monday", theme="dog_emergency_2040")
        plan["format"] = "text"
        package = self.factory.build_package(plan, NARRATIVE, os.path.join(self.tmpdir, "text"))
        self.assertEqual(package["media_type"], "TEXT")
        self.assertEqual(package["images"], [])
        self.assertNotIn("http", package["body"].lower())

    def test_hashtags_rotate_per_creative(self):
        plans = self.rotation.ordered_candidates("Monday", theme_id="dog_emergency_2040")
        tags_a = set(self.factory.pick_hashtags(plans[0]))
        tags_b = set(self.factory.pick_hashtags(plans[1]))
        self.assertEqual(len(tags_a), 10)
        self.assertNotEqual(tags_a, tags_b)

    def test_feeding_table_matches_blog_formatter(self):
        """카드 급여표가 content_formatter의 표와 어긋나지 않는지(드리프트 방지)."""
        with open(os.path.join(FACTORY_DIR, "core", "content_formatter.py"), encoding="utf-8") as f:
            formatter_source = f.read().replace(" ", "")
        with open(os.path.join(FACTORY_DIR, "data", "feeding_table.json"), encoding="utf-8") as f:
            table = json.load(f)
        for row in table["rows"]:
            for cell in row[:3]:
                normalized = str(cell).replace("*", "").replace(" ", "")
                self.assertIn(normalized, formatter_source, f"급여표가 블로그 표와 어긋남: {cell}")

    def test_render_is_deterministic_per_plan(self):
        plan = self._plan()
        first = self.factory.build_package(plan, NARRATIVE, os.path.join(self.tmpdir, "d1"))
        second = self.factory.build_package(plan, NARRATIVE, os.path.join(self.tmpdir, "d2"))
        self.assertEqual(first["image_hashes"], second["image_hashes"])
        self.assertEqual(first["caption"], second["caption"])


class TestInstagramAdapter(unittest.TestCase):
    def setUp(self):
        self.router = ServingRouter()
        self.env = patch.dict(
            os.environ,
            {"META_IG_ACCOUNT_ID": IG_ID, "META_ACCESS_TOKEN": "token", "PARVOGEL_FAST_TEST": "1"},
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        self.patches = [
            patch("adapters.instagram_adapter.requests.post", side_effect=self.router.post),
            patch("adapters.instagram_adapter.requests.get", side_effect=self.router.get),
            patch("adapters.instagram_adapter.time.sleep", return_value=None),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def test_image_post_creates_image_container_and_publishes(self):
        adapter = InstagramAdapter()
        ok = adapter.publish(
            {
                "media_type": "IMAGE",
                "image_urls": ["https://cdn.example.com/a.png"],
                "caption": "링크 없는 캡션",
                "first_comment": "▶ 공식 홈페이지: https://parvogel.kr/",
            }
        )
        self.assertTrue(ok)
        media_calls = [c for c in self.router.posts if c["url"].endswith("/media")]
        self.assertEqual(media_calls[0]["data"]["media_type"] if "media_type" in media_calls[0]["data"] else "IMAGE", "IMAGE")
        self.assertEqual(media_calls[0]["data"]["image_url"], "https://cdn.example.com/a.png")
        self.assertTrue(any("/media_publish" in c["url"] for c in self.router.posts))
        self.assertTrue(any("/comments" in c["url"] for c in self.router.posts))
        self.assertEqual(adapter.last_result.get("media_label"), "Image")

    def test_carousel_creates_children_then_parent(self):
        adapter = InstagramAdapter()
        urls = [f"https://cdn.example.com/{i}.png" for i in range(5)]
        ok = adapter.publish({"media_type": "CAROUSEL", "image_urls": urls, "caption": "카드뉴스"})
        self.assertTrue(ok)
        media_calls = [c for c in self.router.posts if c["url"].endswith("/media")]
        children = [c for c in media_calls if c["data"].get("is_carousel_item") == "true"]
        parents = [c for c in media_calls if c["data"].get("media_type") == "CAROUSEL"]
        self.assertEqual(len(children), 5)
        self.assertEqual(len(parents), 1)
        self.assertEqual(len(parents[0]["data"]["children"].split(",")), 5)

    def test_carousel_requires_two_images(self):
        adapter = InstagramAdapter()
        self.assertFalse(adapter.publish({"media_type": "CAROUSEL", "image_urls": ["https://cdn.example.com/a.png"]}))

    def test_reels_path_is_preserved(self):
        adapter = InstagramAdapter()
        ok = adapter.publish({"media_type": "REELS", "video_url": "https://parvogel.kr/assets/x.mp4", "caption": "릴스"})
        self.assertTrue(ok)
        self.assertTrue(any(c["data"].get("media_type") == "REELS" for c in self.router.posts))

    def test_quant_account_is_blocked(self):
        adapter = InstagramAdapter()
        with patch.dict(os.environ, {"META_IG_ACCOUNT_ID": "17841400565015107"}):
            self.assertFalse(
                adapter.publish({"media_type": "IMAGE", "image_urls": ["https://cdn.example.com/a.png"]})
            )
        self.assertEqual(self.router.posts, [])

    def test_first_comment_failure_does_not_fail_publish(self):
        def failing_comment(url, data=None, files=None, json=None, timeout=None, headers=None):
            if "/comments" in url:
                return resp(400, {"error": {"message": "no permission"}}, text="no permission")
            return self.router.post(url, data=data, timeout=timeout)

        with patch("adapters.instagram_adapter.requests.post", side_effect=failing_comment):
            adapter = InstagramAdapter()
            ok = adapter.publish(
                {"media_type": "IMAGE", "image_urls": ["https://cdn.example.com/a.png"], "first_comment": "링크"}
            )
        self.assertTrue(ok)
        self.assertIn("first_comment_error", adapter.last_result)


class TestFacebookAdapter(unittest.TestCase):
    def setUp(self):
        self.router = ServingRouter()
        self.env = patch.dict(
            os.environ,
            {"META_FB_PAGE_ID": PAGE_ID, "META_FB_PAGE_TOKEN": "token", "PARVOGEL_FAST_TEST": "1"},
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        self.patches = [
            patch("adapters.facebook_adapter.requests.post", side_effect=self.router.post),
            patch("adapters.facebook_adapter.requests.get", side_effect=self.router.get),
            patch("adapters.facebook_adapter.time.sleep", return_value=None),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def test_single_photo_with_public_url_and_first_comment(self):
        adapter = FacebookAdapter()
        ok = adapter.publish(
            {
                "media_type": "PHOTO",
                "image_urls": ["https://cdn.example.com/a.png"],
                "caption": "사진+짧은 글",
                "first_comment": "▶ 공식 홈페이지: https://parvogel.kr/",
            }
        )
        self.assertTrue(ok)
        photos = [c for c in self.router.posts if c["url"].endswith("/photos")]
        self.assertEqual(len(photos), 1)
        self.assertEqual(photos[0]["data"]["url"], "https://cdn.example.com/a.png")
        comments = [c for c in self.router.posts if "/comments" in c["url"]]
        self.assertEqual(len(comments), 1)
        self.assertIn(f"{PAGE_ID}_777", comments[0]["url"])

    def test_multi_photo_uploads_unpublished_then_feed(self):
        adapter = FacebookAdapter()
        urls = [f"https://cdn.example.com/{i}.png" for i in range(5)]
        ok = adapter.publish({"media_type": "PHOTOS", "image_urls": urls, "caption": "카드뉴스 5장"})
        self.assertTrue(ok)
        photos = [c for c in self.router.posts if c["url"].endswith("/photos")]
        self.assertEqual(len(photos), 5)
        self.assertTrue(all(c["data"]["published"] == "false" for c in photos))
        feeds = [c for c in self.router.posts if c["url"].endswith("/feed")]
        self.assertEqual(len(feeds), 1)
        attached = [k for k in feeds[0]["data"] if k.startswith("attached_media")]
        self.assertEqual(len(attached), 5)

    def test_text_post_branch_is_reachable_when_no_video(self):
        adapter = FacebookAdapter()
        ok = adapter.publish({"media_type": "TEXT", "caption": "고민형 텍스트 글", "first_comment": "링크"})
        self.assertTrue(ok)
        feeds = [c for c in self.router.posts if c["url"].endswith("/feed")]
        self.assertEqual(len(feeds), 1)
        self.assertEqual(feeds[0]["data"]["message"], "고민형 텍스트 글")
        self.assertNotIn("link", feeds[0]["data"])

    def test_photo_publish_uses_local_file_when_no_url(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp.close()
        adapter = FacebookAdapter()
        ok = adapter.publish({"media_type": "PHOTO", "images": [tmp.name], "caption": "로컬 사진"})
        self.assertTrue(ok)
        photos = [c for c in self.router.posts if c["url"].endswith("/photos")]
        self.assertEqual(len(photos), 1)
        self.assertNotIn("url", photos[0]["data"])
        os.unlink(tmp.name)

    def test_video_branch_still_used_for_mp4(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
        tmp.write(b"0" * 32)
        tmp.close()
        adapter = FacebookAdapter()
        ok = adapter.publish({"video_path": tmp.name, "caption": "릴스"})
        self.assertTrue(ok)
        self.assertTrue(any("/videos" in c["url"] for c in self.router.posts))
        os.unlink(tmp.name)

    def test_quant_page_is_blocked(self):
        adapter = FacebookAdapter()
        with patch.dict(os.environ, {"META_FB_PAGE_ID": "1122720527593728"}):
            self.assertFalse(adapter.publish({"media_type": "TEXT", "caption": "글"}))
        self.assertEqual(self.router.posts, [])


class TestImageHosting(unittest.TestCase):
    def test_object_name_is_dated_and_flat(self):
        name = object_name_for("/tmp/out/parvogel_x_1.png", "20261215")
        self.assertEqual(name, "social/20261215/parvogel_x_1.png")

    def test_static_provider_builds_public_url_and_verifies(self):
        with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
            with patch("core.image_hosting.verify_public_url", return_value=(True, "ok")):
                with patch.dict(os.environ, {"PARVOGEL_IMAGE_HOST": "static"}, clear=False):
                    report = host_images([tmp.name], date_tag="20261215")
        data = report.as_dict()
        self.assertEqual(data["provider"], "static_site")
        url = list(data["urls"].values())[0]
        self.assertTrue(url.startswith("https://parvogel.kr/assets/social/20261215/"))

    def test_failed_verification_is_reported_and_falls_back(self):
        with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
            with patch("core.image_hosting.verify_public_url", return_value=(False, "http_404")):
                with patch.dict(os.environ, {"PARVOGEL_IMAGE_HOST": "static"}, clear=False):
                    report = host_images([tmp.name], date_tag="20261215")
        data = report.as_dict()
        self.assertEqual(data["urls"], {})
        self.assertTrue(any(entry["status"] == "unverified" for entry in data["attempts"]))
        self.assertTrue(data["needs"])

    def test_hosting_can_be_disabled(self):
        with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
            with patch.dict(os.environ, {"PARVOGEL_IMAGE_HOST": "off"}, clear=False):
                report = host_images([tmp.name])
        self.assertEqual(report.as_dict()["provider"], "none")

    def test_verify_public_url_requires_https(self):
        ok, reason = verify_public_url("http://example.com/x.png")
        self.assertFalse(ok)
        self.assertEqual(reason, "not_https")

    def test_verify_public_url_accepts_image_content_type(self):
        head = MagicMock(status_code=200, headers={"Content-Type": "image/png"})
        with patch("core.image_hosting.requests.head", return_value=head):
            ok, reason = verify_public_url("https://cdn.example.com/x.png")
        self.assertTrue(ok, reason)

    def test_verify_public_url_rejects_html(self):
        head = MagicMock(status_code=200, headers={"Content-Type": "text/html"})
        with patch("core.image_hosting.requests.head", return_value=head):
            ok, reason = verify_public_url("https://parvogel.kr/404.html")
        self.assertFalse(ok)
        self.assertIn("content_type", reason)

    def test_github_provider_not_configured_without_token(self):
        env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_TOKEN", "GH_TOKEN", "GITHUB_REPOSITORY", "SOCIAL_ASSET_REPO")}
        with patch.dict(os.environ, env, clear=True):
            with tempfile.NamedTemporaryFile(suffix=".png") as tmp:
                report = host_images([tmp.name], verify=False, providers=["github_branch"])
        data = report.as_dict()
        self.assertTrue(any("not_configured" in entry["status"] for entry in data["attempts"]))


class TestMasterWiring(unittest.TestCase):
    def setUp(self):
        from core.marketing_master import ParvogelMarketingMaster

        self.master = ParvogelMarketingMaster.__new__(ParvogelMarketingMaster)  # 네트워크·파일 부작용 없이 헬퍼만 검사

    def _package(self, fmt="carousel", urls=("https://cdn.example.com/1.png", "https://cdn.example.com/2.png")):
        return {
            "format": fmt,
            "images": ["/tmp/a.png", "/tmp/b.png"][: 2 if fmt == "carousel" else 1],
            "image_urls": list(urls) if urls is not None else [],
            "caption": "링크 없는 캡션",
            "first_comment": "▶ https://parvogel.kr/",
            "body": "텍스트 본문",
        }

    def test_instagram_payload_switches_to_carousel(self):
        data = {"caption": "원래 캡션", "video_path": "/tmp/x.mp4"}
        status = self.master._apply_static_payload("Instagram_Reels", data, self._package())
        self.assertEqual(status, "")
        self.assertEqual(data["media_type"], "CAROUSEL")
        self.assertNotIn("video_path", data)
        self.assertEqual(data["caption"], "링크 없는 캡션")
        self.assertEqual(len(data["image_urls"]), 2)

    def test_instagram_payload_fails_without_public_urls(self):
        data = {"caption": "원래 캡션", "video_path": "/tmp/x.mp4"}
        status = self.master._apply_static_payload("Instagram_Reels", data, self._package(urls=None))
        self.assertTrue(status.startswith("FAILED_NO_PUBLIC_IMAGE_URL"))

    def test_facebook_payload_uses_photos_and_text(self):
        data = {"caption": "원래", "video_path": "/tmp/x.mp4"}
        self.master._apply_static_payload("Facebook_Page", data, self._package())
        self.assertEqual(data["media_type"], "PHOTOS")
        self.assertNotIn("video_path", data)

        text_data = {"caption": "원래", "video_path": "/tmp/x.mp4"}
        self.master._apply_static_payload("Facebook_Page", text_data, self._package(fmt="text"))
        self.assertEqual(text_data["media_type"], "TEXT")
        self.assertEqual(text_data["caption"], "텍스트 본문")

    def test_other_channels_are_untouched(self):
        data = {"caption": "원래 캡션", "video_path": "/tmp/x.mp4"}
        status = self.master._apply_static_payload("TikTok", data, self._package())
        self.assertEqual(status, "")
        self.assertEqual(data["caption"], "원래 캡션")
        self.assertIn("video_path", data)

    def test_prepare_static_post_attaches_hosted_urls(self):
        """호스팅이 성공하면 인스타 payload에 공개 URL이 그대로 실린다."""
        from core.static_post_rotation import StaticPostRotation as Rotation

        tmpdir = tempfile.mkdtemp()
        self.master.static_rotation = Rotation(history_path=os.path.join(tmpdir, "h.json"))
        self.master.static_factory = ParvogelStaticPostFactory()

        def fake_host(paths, date_tag=None, verify=True, providers=None):
            report = MagicMock()
            report.as_dict.return_value = {
                "provider": "static_site",
                "attempts": [{"provider": "static_site", "status": "ok", "detail": "테스트"}],
                "urls": {p: f"https://parvogel.kr/assets/social/{os.path.basename(p)}" for p in paths},
                "needs": [],
            }
            return report

        with patch("core.marketing_master.host_images", side_effect=fake_host):
            plan, package, hosting, note = self.master._prepare_static_post(
                active_day="Monday", narrative=NARRATIVE, date_tag="20261215", dry_run=False, post_type="auto"
            )
        self.assertIsNotNone(plan)
        self.assertEqual(plan["format"], FORMAT_CAROUSEL)
        self.assertEqual(len(package["image_urls"]), 5)
        self.assertEqual(note, "")
        data = {"caption": "원래"}
        self.master._apply_static_payload("Instagram_Reels", data, package)
        self.assertEqual(data["media_type"], "CAROUSEL")
        self.assertTrue(all(url.startswith("https://parvogel.kr/") for url in data["image_urls"]))

    def test_prepare_static_post_skips_on_reel_day(self):
        from core.static_post_rotation import StaticPostRotation as Rotation

        self.master.static_rotation = Rotation(history_path=os.path.join(tempfile.mkdtemp(), "h.json"))
        self.master.static_factory = ParvogelStaticPostFactory()
        plan, package, hosting, note = self.master._prepare_static_post(
            active_day="Tuesday", narrative=NARRATIVE, date_tag="20261215", dry_run=True, post_type="auto"
        )
        self.assertIsNone(plan)
        self.assertEqual(note, "FORMAT_REEL")

    def test_prepare_static_post_marks_hosting_unavailable(self):
        from core.static_post_rotation import StaticPostRotation as Rotation

        tmpdir = tempfile.mkdtemp()
        self.master.static_rotation = Rotation(history_path=os.path.join(tmpdir, "h.json"))
        self.master.static_factory = ParvogelStaticPostFactory()

        def empty_host(paths, date_tag=None, verify=True, providers=None):
            report = MagicMock()
            report.as_dict.return_value = {
                "provider": "none",
                "attempts": [{"provider": "none", "status": "failed", "detail": "버킷 없음"}],
                "urls": {},
                "needs": ["firebase_storage: 버킷 없음"],
            }
            return report

        with patch("core.marketing_master.host_images", side_effect=empty_host):
            plan, package, hosting, note = self.master._prepare_static_post(
                active_day="Monday", narrative=NARRATIVE, date_tag="20261215", dry_run=False, post_type="auto"
            )
        self.assertIsNotNone(plan)
        self.assertEqual(note, "IMAGE_HOSTING_UNAVAILABLE")
        data = {"caption": "원래"}
        status = self.master._apply_static_payload("Instagram_Reels", data, package)
        self.assertTrue(status.startswith("FAILED_NO_PUBLIC_IMAGE_URL"))
        fb_data = {"caption": "원래"}
        self.assertEqual(self.master._apply_static_payload("Facebook_Page", fb_data, package), "")
        self.assertEqual(fb_data["media_type"], "PHOTOS")

    def test_pillow_missing_disables_static_track_gracefully(self):
        """워크플로에 Pillow가 아직 없어도 기존 영상 파이프라인은 계속 돌아야 한다."""
        from core.static_post_rotation import StaticPostRotation as Rotation

        tmpdir = tempfile.mkdtemp()
        self.master.static_rotation = Rotation(history_path=os.path.join(tmpdir, "h.json"))
        self.master.static_factory = ParvogelStaticPostFactory()
        with patch("core.social_post_factory.PIL_AVAILABLE", False):
            with self.assertRaises(RuntimeError):
                self.master.static_factory.build_package(
                    self.master.static_rotation.ordered_candidates("Monday", theme_id="dog_emergency_2040")[0],
                    NARRATIVE,
                    os.path.join(tmpdir, "out"),
                )
            plan, package, _hosting, note = self.master._prepare_static_post(
                active_day="Monday", narrative=NARRATIVE, date_tag="20261215", dry_run=True, post_type="auto"
            )
        self.assertIsNone(package)
        self.assertIn("PILLOW", note.upper())

    def test_rest_day_flag_set_for_sunday(self):
        from core.static_post_rotation import StaticPostRotation as Rotation

        self.master._static_rest_day = False
        self.master.static_rotation = Rotation(history_path=os.path.join(tempfile.mkdtemp(), "h.json"))
        self.master.static_factory = ParvogelStaticPostFactory()
        plan, package, _hosting, note = self.master._prepare_static_post(
            active_day="Sunday", narrative=NARRATIVE, date_tag="20261215", dry_run=True, post_type="auto"
        )
        self.assertIsNone(plan)
        self.assertEqual(note, "FORMAT_REST")
        self.assertTrue(self.master._static_rest_day)

    def test_rest_day_flag_cleared_when_static_forced(self):
        from core.static_post_rotation import StaticPostRotation as Rotation

        self.master._static_rest_day = True
        self.master.static_rotation = Rotation(history_path=os.path.join(tempfile.mkdtemp(), "h.json"))
        self.master.static_factory = ParvogelStaticPostFactory()
        plan, package, _hosting, note = self.master._prepare_static_post(
            active_day="Sunday", narrative=NARRATIVE, date_tag="20261215", dry_run=True, post_type="static"
        )
        self.assertIsNotNone(plan)
        self.assertFalse(self.master._static_rest_day)

    def test_static_ledger_entry_marks_skip(self):
        entry = self.master._static_ledger_entry(None, None, {}, "FORMAT_REEL")
        self.assertTrue(entry["skipped"])
        self.assertEqual(entry["note"], "FORMAT_REEL")

    def test_static_ledger_entry_records_hosting(self):
        plan = {"format": "carousel", "theme_id": "t", "creative_id": "c", "rotation_key": "t|carousel|c", "hero_image": "h"}
        package = {"images": ["/tmp/x.png"], "image_urls": ["https://cdn/x.png"]}
        entry = self.master._static_ledger_entry(plan, package, {"provider": "static_site", "needs": []})
        self.assertEqual(entry["hosting_provider"], "static_site")
        self.assertEqual(entry["cards"], 1)


if __name__ == "__main__":
    unittest.main()
