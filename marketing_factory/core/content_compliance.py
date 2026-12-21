#!/usr/bin/env python3
"""
ContentCompliance — 사료관리법·동물약품 광고 가이드라인 단일 규칙 엔진

`marketing_factory/config/compliance_rules.json` 한 파일만 규칙 소스로 삼아
- 금지어/패턴 치환(순화)
- 금지어/패턴 잔존 검사(발행 차단)
을 제공한다. 데일리 파이프라인(content_enricher → content_formatter → adapters)과
리뷰 쇼츠 생성기·오케스트레이터가 모두 이 모듈을 통과해야 한다.

P0-4: 기존에는 `compliance_rules.json`을 아무도 데일리 경로에서 읽지 않았고,
`content_enricher.BANNED_PHRASES`는 정의만 된 죽은 코드였다.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
DEFAULT_COMPLIANCE_PATH = os.path.join(FACTORY_DIR, "config", "compliance_rules.json")

# 소셜 캡션(유튜브 쇼츠·인스타 릴스·페이스북 페이지·스레드 초안) 하단에 공통으로 넣는
# 사료관리법 준법 고지문. 문장을 채널마다 따로 두지 않고 여기 한 곳에서 관리한다.
SOCIAL_DISCLAIMER = (
    "*보조사료는 질병 치료를 대체하지 않으며, "
    "혈변·구토·무기력이 동반되면 동물병원 진료를 권장합니다."
)

# 규칙 파일에 없더라도 항상 적용되는 최소 안전망 (패턴 → 순화어)
FALLBACK_PATTERN_REPLACEMENTS: Dict[str, str] = {
    "수액 한 방울 없이": "주사기 부담 없이",
    "수액 없이": "주사기 부담 없이",
    "단독 급여만으로": "꾸준한 급여와 함께",
    "100% 완치": "빠른 활력 회복",
    "특효": "핵심 케어",
    "기적처럼": "놀랍게도",
    "기적의": "감동의",
    "기적": "감동",
    "완치": "회복",
    "치료": "케어",
    "처방": "급여",
}

# 법령상 필요한 부정문·고지문은 금지어 검사에서 제외한다.
# (예: "질병의 예방 및 치료를 위한 의약품이 아닙니다")
DEFAULT_ALLOWED_PHRASES: Tuple[str, ...] = (
    "질병의 예방 및 치료를 위한 의약품이 아닙니다",
    "질병의 직접적인 치료를 목적으로 하는",
    "치료를 목적으로 하지 않",
    "질병 치료를 대체하지 않",
    "치료를 대체하지 않",
    "수의사의 진료 및 수액 처치와 병행",
    "수의사 상담",
    "수의사 진료",
)

_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}


def load_compliance_rules(path: Optional[str] = None) -> Dict[str, Any]:
    """준법 규칙 파일을 로드한다(파일 수정 시 자동 재로드)."""
    config_path = path or DEFAULT_COMPLIANCE_PATH
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"[COMPLIANCE] rules file not found: {config_path}")
    mtime = os.path.getmtime(config_path)
    cached = _CACHE.get(config_path)
    if cached and cached[0] == mtime:
        return cached[1]
    with open(config_path, "r", encoding="utf-8") as f:
        rules = json.load(f)
    _CACHE[config_path] = (mtime, rules)
    return rules


def _rule_section(rules: Dict[str, Any]) -> Dict[str, Any]:
    return (rules or {}).get("rules", {}) or {}


def get_banned_terms(rules: Dict[str, Any]) -> List[str]:
    """금지어 목록(긴 표현 우선)."""
    terms = [str(item.get("banned", "")).strip() for item in _rule_section(rules).get("prohibited_terms", [])]
    return [t for t in terms if t]


def get_pattern_specs(rules: Dict[str, Any]) -> List[Tuple[str, str]]:
    """(정규식 패턴, 사유) 목록 — 표면 문자열로 잡히지 않는 변형까지 차단."""
    specs: List[Tuple[str, str]] = []
    for item in _rule_section(rules).get("prohibited_patterns", []):
        pattern = str(item.get("pattern", "")).strip()
        if pattern:
            specs.append((pattern, str(item.get("reason", ""))))
    return specs


def get_replacement_pairs(rules: Dict[str, Any]) -> List[Tuple[str, str]]:
    """치환 사전: 금지어 치환 + 패턴 순화어를 긴 표현부터 정렬."""
    pairs: List[Tuple[str, str]] = []
    for item in _rule_section(rules).get("prohibited_terms", []):
        banned = str(item.get("banned", "")).strip()
        replacement = str(item.get("replacement", "")).strip()
        if banned and replacement:
            pairs.append((banned, replacement))

    pattern_replacements = dict(FALLBACK_PATTERN_REPLACEMENTS)
    pattern_replacements.update({
        str(k): str(v)
        for k, v in (_rule_section(rules).get("pattern_replacements", {}) or {}).items()
        if str(k).strip() and str(v).strip()
    })
    pairs.extend(pattern_replacements.items())

    # 긴 표현을 먼저 치환해야 "치료제"가 "치료"+"제"로 쪼개지지 않는다.
    seen = set()
    ordered: List[Tuple[str, str]] = []
    for bad, safe in sorted(pairs, key=lambda p: len(p[0]), reverse=True):
        if bad in seen:
            continue
        seen.add(bad)
        ordered.append((bad, safe))
    return ordered


def get_allowed_phrases(rules: Dict[str, Any]) -> List[str]:
    phrases = list(DEFAULT_ALLOWED_PHRASES)
    section = _rule_section(rules)
    for value in (section.get("mandatory_disclaimers", {}) or {}).values():
        if str(value).strip():
            phrases.append(str(value).strip())
    for value in section.get("allowed_phrases", []) or []:
        if str(value).strip():
            phrases.append(str(value).strip())
    return phrases


def _mask_allowed(text: str, rules: Dict[str, Any]) -> str:
    masked = text
    for phrase in get_allowed_phrases(rules):
        if phrase and phrase in masked:
            masked = masked.replace(phrase, "")
    return masked


def sanitize_with_rules(text: str, rules: Optional[Dict[str, Any]] = None) -> Tuple[str, List[str]]:
    """금지어·패턴을 순화어로 치환하고, 치환된 원문 목록을 돌려준다.

    필수 고지문(예: "질병 치료를 대체하지 않습니다")은 법령상 필요한 문장이므로
    치환 대상에서 보호하고 원문 그대로 유지한다.
    """
    if not text:
        return text or "", []
    active_rules = rules if rules is not None else load_compliance_rules()

    protected = text
    placeholders: List[Tuple[str, str]] = []
    for idx, phrase in enumerate(sorted(get_allowed_phrases(active_rules), key=len, reverse=True)):
        if phrase and phrase in protected:
            token = f"\x00SAFE{idx}\x00"
            protected = protected.replace(phrase, token)
            placeholders.append((token, phrase))

    cleaned = protected
    replaced: List[str] = []
    for bad, safe in get_replacement_pairs(active_rules):
        if bad in cleaned:
            cleaned = cleaned.replace(bad, safe)
            replaced.append(bad)

    for token, phrase in placeholders:
        cleaned = cleaned.replace(token, phrase)
    return cleaned, replaced


def find_rule_violations(text: str, rules: Optional[Dict[str, Any]] = None) -> List[str]:
    """순화 후에도 남은 금지어·금지 패턴을 찾는다(고지문은 제외)."""
    if not text:
        return []
    active_rules = rules if rules is not None else load_compliance_rules()
    scannable = _mask_allowed(text, active_rules)
    lowered = scannable.lower()
    hits: List[str] = []

    for term in get_banned_terms(active_rules):
        if term.lower() in lowered:
            hits.append(term)

    for pattern, _reason in get_pattern_specs(active_rules):
        try:
            for match in re.finditer(pattern, scannable):
                found = match.group(0).strip()
                if found and found not in hits:
                    hits.append(found)
        except re.error:
            # 잘못된 정규식은 조용히 넘기지 않고 검사 실패로 알린다.
            hits.append(f"INVALID_PATTERN:{pattern}")
    return hits


def assert_rules_compliant(text: str, context: str = "content", rules: Optional[Dict[str, Any]] = None) -> None:
    hits = find_rule_violations(text, rules)
    if hits:
        raise ValueError(f"[COMPLIANCE GUARD] 금지 표현 감지({context}): {hits}")


def required_disclaimer(product: str = "b2c_dog") -> str:
    """제품군별 필수 고지문."""
    rules = load_compliance_rules()
    return str(_rule_section(rules).get("mandatory_disclaimers", {}).get(product, "")).strip()
