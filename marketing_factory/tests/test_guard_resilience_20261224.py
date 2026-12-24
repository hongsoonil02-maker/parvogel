"""2026-12-24 가드 사고 재발 방지 테스트.

사고: P0에서 금지 패턴에 '100% 천연' 등이 추가됐는데 스레드 Type C 템플릿에
그 표현이 남아 있어, 무작위로 Type C가 뽑힌 날 포맷 단계 가드가 예외를 던져
전 채널 발행이 중단됐다(run 51487612181).

- 모든 스레드 템플릿이 준법 규칙을 통과해야 한다.
- 포맷 단계 가드는 한 채널만 차단하고 전체를 중단시키지 않아야 한다.
"""
import json
import os
import sys

FACTORY = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.abspath(FACTORY))

from core.content_compliance import find_rule_violations, load_compliance_rules  # noqa: E402
from core.threads_generator import EXPERT_TEMPLATES  # noqa: E402


def test_all_threads_templates_pass_compliance():
    rules = load_compliance_rules()
    for type_name, templates in EXPERT_TEMPLATES.items():
        for i, tpl in enumerate(templates):
            hits = find_rule_violations(json.dumps(tpl, ensure_ascii=False), rules)
            assert not hits, f"{type_name}[{i}] 금지 표현 잔존: {hits}"


def test_formatting_guard_blocks_single_channel_only():
    src_path = os.path.join(FACTORY, "core", "marketing_master.py")
    with open(src_path, encoding="utf-8") as f:
        src = f.read()
    # 포맷 단계에서 채널 단위 차단(blocked_channels)으로 처리해야 한다.
    assert "blocked_channels" in src
    assert "del formatted_channels[ch_name]" in src
