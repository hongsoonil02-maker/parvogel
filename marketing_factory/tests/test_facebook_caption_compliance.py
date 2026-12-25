"""MKT-001: 페이스북 캡션 템플릿의 강한 주장 표현 완화·준법 회귀 테스트.

점검 대상 강한 표현:
- '1순위 응급 상비겔'
- '특허성분'
- '체내 흡수 0%'
"""

import ast
import os
import sys

FACTORY = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.abspath(FACTORY))

from core.content_compliance import SOCIAL_DISCLAIMER, find_rule_violations, load_compliance_rules  # noqa: E402
from core.content_formatter import ParvogelContentFormatter  # noqa: E402

SOFTENED_BANNED_PHRASES = (
    "1순위 응급 상비겔",
    "특허성분",
    "체내 흡수 0%",
)


def _extract_dispatcher_facebook_caption() -> str:
    """custom_video_dispatcher.py의 facebook_caption 템플릿 리터럴을 추출한다."""
    path = os.path.join(FACTORY, "core", "custom_video_dispatcher.py")
    with open(path, "r", encoding="utf-8") as f:
        source = f.read()
    tree = ast.parse(source, filename=path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == "facebook_caption":
                    return ast.get_source_segment(source, value) or ""
    raise AssertionError("facebook_caption template not found in custom_video_dispatcher.py")


def test_facebook_page_formatter_softens_strong_claims():
    formatter = ParvogelContentFormatter()
    result = formatter._format_facebook_page({
        "theme_id": "mkt001_test",
        "headline": "새벽 강아지 묽은 변, 먼저 확인할 체크리스트",
        "subheadline": "병원 가기 전 가정에서 챙길 수 있는 기본 장 케어 안내",
    })
    caption = result["caption"]
    for phrase in SOFTENED_BANNED_PHRASES:
        assert phrase not in caption, f"Facebook_Page caption still contains strong claim: {phrase}"
    assert SOCIAL_DISCLAIMER in caption

    rules = load_compliance_rules()
    hits = find_rule_violations(caption, rules)
    assert not hits, f"Facebook_Page caption compliance violations: {hits}"

    fallback = formatter._format_facebook_page({"theme_id": "mkt001_fallback"})
    assert "응급 상비겔" not in fallback["title"]


def test_custom_video_dispatcher_facebook_caption_softens_strong_claims():
    raw_caption = _extract_dispatcher_facebook_caption()
    for phrase in (*SOFTENED_BANNED_PHRASES, "기적"):
        assert phrase not in raw_caption, f"dispatcher facebook_caption still contains strong claim: {phrase}"

    rules = load_compliance_rules()
    hits = find_rule_violations(raw_caption, rules)
    assert not hits, f"dispatcher facebook_caption compliance violations: {hits}"
