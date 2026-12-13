#!/usr/bin/env python3
"""
브랜드 격리 자동 검사 (Build/CI Gate)

파보겔(ParvoGel) 라이브 사이트·공개 에셋에 타 브랜드(몬스멕타/에스앤제이/SNJ/로타겔)가
다시 섞여 들어가지 않도록 배포 전에 저장소를 스캔한다. 추가로 SNS 채널 레지스트리와
배포 환경(.env)의 블루스카이 핸들이 퀀트랩(100-Bagger Quant Lab) 개인 계정으로
연결되어 있지 않은지 검사한다.

검사 대상
- src/data/posts.json (사이트 블로그·프리렌더 콘텐츠)
- src/locales/ (다국어 문구)
- src/ (사이트 컴포넌트·설정)
- public/ (서비스되는 정적 파일: 파일명 + 텍스트 내용)
- index.html
- marketing_factory/config/brand_isolation_registry.json 의 two_track_channels 블루스카이 핸들
- .env / marketing_factory/.env 의 BLUESKY_HANDLE (파일이 있을 때만)

사용법
    python3 scripts/check_brand_isolation.py [--root .]

위반이 있으면 목록을 출력하고 exit code 1로 실패한다.
"""

import argparse
import json
import os
import re
import sys
from typing import Dict, Iterable, List, Optional, Tuple

# 파보겔 라이브 사이트에 절대 노출되면 안 되는 타 브랜드 토큰
BRAND_TOKENS: Tuple[str, ...] = (
    "monsmecta",
    "몬스멧타",
    "몬스멕타",
    "에스앤제이",
    "snj-vet",
    "rotagel",
    "로타겔",
    "로타갈",
)

TEXT_EXTENSIONS = {
    ".json", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
    ".html", ".htm", ".css", ".md", ".txt", ".xml", ".yml", ".yaml",
    ".csv", ".svg",
}

SCAN_DIRS = ("src", "public")
SCAN_FILES = ("index.html",)

# 파일명에 브랜드 토큰이 들어가면 공개 URL로 그대로 노출된다.
FILENAME_PATTERN = re.compile(r"monsmecta|몬스멧타|몬스멕타|에스앤제이|snj[-_ ]?vet|rotagel|로타겔|로타갈", re.IGNORECASE)

# ── 블루스카이 채널 격리 ──────────────────────────────────────────────────────
REGISTRY_REL = os.path.join("marketing_factory", "config", "brand_isolation_registry.json")
ENV_FILES = (".env", os.path.join("marketing_factory", ".env"))

# 퀀트랩(100-Bagger) 개인 계정 — 파보겔·한국아그로 트랙은 절대 발행 금지
QUANT_ACCOUNT_RULES: Dict[str, Tuple[str, ...]] = {
    "exact_handles": ("hongsoonil02.bsky.social",),
    "substrings": ("100bagger", "quantlab"),
}
# 파보겔·한국아그로 전용 계정 — 퀀트랩 트랙은 절대 발행 금지
PARVOGEL_ACCOUNT_RULES: Dict[str, Tuple[str, ...]] = {
    "exact_handles": (),
    "substrings": ("parvogel", "monsmecta", "rotagal", "koreaagro"),
}


def _iter_files(root: str) -> Iterable[str]:
    for rel_dir in SCAN_DIRS:
        base = os.path.join(root, rel_dir)
        if not os.path.isdir(base):
            continue
        for dirpath, _dirnames, filenames in os.walk(base):
            for name in filenames:
                yield os.path.join(dirpath, name)
    for rel_file in SCAN_FILES:
        path = os.path.join(root, rel_file)
        if os.path.isfile(path):
            yield path


def _text_matches(path: str) -> List[Tuple[int, str]]:
    if os.path.splitext(path)[1].lower() not in TEXT_EXTENSIONS:
        return []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except OSError:
        return []
    hits: List[Tuple[int, str]] = []
    for lineno, line in enumerate(lines, start=1):
        for token in BRAND_TOKENS:
            if token.lower() in line.lower():
                hits.append((lineno, token))
                break
    return hits


def scan(root: str) -> Tuple[List[str], List[str]]:
    """(파일명 위반, 내용 위반) 목록을 돌려준다."""
    name_violations: List[str] = []
    content_violations: List[str] = []

    for path in _iter_files(root):
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        if FILENAME_PATTERN.search(os.path.basename(path)):
            name_violations.append(rel)
        for lineno, token in _text_matches(path):
            content_violations.append(f"{rel}:{lineno}: '{token}'")
    return name_violations, content_violations


def normalize_bluesky_handle(handle: Optional[str]) -> str:
    normalized = (handle or "").strip().lower()
    return normalized[1:] if normalized.startswith("@") else normalized


def _compact(text: str) -> str:
    """구분자('.', '-', '_', 공백)를 지운 비교용 문자열."""
    return "".join(ch for ch in text if ch.isalnum())


def bluesky_handle_violation(
    handle: Optional[str],
    exact_handles: Iterable[str],
    substrings: Iterable[str],
) -> Optional[str]:
    """금지 핸들이면 사유 문자열, 정상(또는 미설정)이면 None."""
    normalized = normalize_bluesky_handle(handle)
    if not normalized:
        return None
    for forbidden in exact_handles:
        if normalized == normalize_bluesky_handle(forbidden):
            return f"금지된 핸들 '{normalized}' (퀀트랩 개인/타 브랜드 계정)"
    compact = _compact(normalized)
    for token in substrings:
        compact_token = _compact(str(token))
        if compact_token and compact_token in compact:
            return f"금지 토큰 '{token}' 이 핸들 '{normalized}' 에 포함됨"
    return None


def _track_denylist(track_name: str, bluesky_channel: Dict[str, object]) -> Dict[str, Tuple[str, ...]]:
    """트랙 이름 + 레지스트리에 선언된 금지 목록을 합쳐 반환한다."""
    upper = track_name.upper()
    base: Dict[str, Tuple[str, ...]] = {"exact_handles": (), "substrings": ()}
    if "QUANT" in upper or "100BAGGER" in upper:
        # 퀀트랩 트랙은 자기 개인 계정을 쓰되, 파보겔 계정으로는 발행 금지
        base = PARVOGEL_ACCOUNT_RULES
    elif "PARVOGEL" in upper or "AGRO" in upper:
        # 파보겔 트랙은 파보겔 전용 계정만 사용, 퀀트랩 개인 계정 금지
        base = QUANT_ACCOUNT_RULES

    declared_exact = bluesky_channel.get("forbidden_handles") or []
    declared_substrings = bluesky_channel.get("forbidden_substrings") or []
    return {
        "exact_handles": tuple(base["exact_handles"]) + tuple(str(h) for h in declared_exact),
        "substrings": tuple(base["substrings"]) + tuple(str(s) for s in declared_substrings),
    }


def _load_registry(root: str) -> Dict[str, object]:
    path = os.path.join(root, REGISTRY_REL)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except OSError:
        return {}
    except ValueError:
        return {"__invalid__": path}
    return data if isinstance(data, dict) else {}


def _read_env_handle(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                if key.strip().upper() == "BLUESKY_HANDLE":
                    value = value.strip().strip("'\"")
                    return value or None
    except OSError:
        return None
    return None


def check_bluesky_channels(root: str) -> List[str]:
    """(1) 레지스트리 트랙별 블루스카이 핸들 (2) 배포 .env 의 BLUESKY_HANDLE 검사."""
    violations: List[str] = []

    registry = _load_registry(root)
    if registry.get("__invalid__"):
        violations.append(f"{REGISTRY_REL}: JSON 파싱 실패 ({registry['__invalid__']})")
        registry = {}

    tracks = registry.get("two_track_channels", {}) if isinstance(registry, dict) else {}
    if not isinstance(tracks, dict):
        tracks = {}

    for track_name, track in tracks.items():
        if not isinstance(track, dict):
            continue
        channels = track.get("channels", {}) or {}
        bluesky_channel = channels.get("bluesky", {}) if isinstance(channels, dict) else {}
        if not isinstance(bluesky_channel, dict) or not bluesky_channel:
            continue
        handle = bluesky_channel.get("handle")
        deny = _track_denylist(str(track_name), bluesky_channel)
        reason = bluesky_handle_violation(handle, deny["exact_handles"], deny["substrings"])
        if reason:
            violations.append(f"{REGISTRY_REL}: {track_name}.channels.bluesky → {reason}")

    # 배포 직전 .env 프리플라이트 — 파보겔 저장소이므로 퀀트랩 개인 계정이면 위반.
    for env_rel in ENV_FILES:
        env_path = os.path.join(root, env_rel)
        if not os.path.isfile(env_path):
            continue
        handle = _read_env_handle(env_path)
        reason = bluesky_handle_violation(
            handle, QUANT_ACCOUNT_RULES["exact_handles"], QUANT_ACCOUNT_RULES["substrings"]
        )
        if reason:
            violations.append(f"{env_rel.replace(os.sep, '/')}: BLUESKY_HANDLE → {reason}")

    return violations


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="ParvoGel brand isolation check")
    parser.add_argument("--root", default=".", help="repository root (default: .)")
    args = parser.parse_args(argv[1:])

    root = os.path.abspath(args.root)
    name_violations, content_violations = scan(root)
    bluesky_violations = check_bluesky_channels(root)

    if not name_violations and not content_violations and not bluesky_violations:
        print("[BRAND ISOLATION] OK — 파보겔 사이트·공개 에셋에 타 브랜드 토큰이 없고, 블루스카이 채널도 퀀트랩 계정과 분리되어 있습니다.")
        return 0

    if name_violations or content_violations:
        print("[BRAND ISOLATION] FAILED — 타 브랜드(몬스멕타/에스앤제이/SNJ/로타겔) 노출이 발견되었습니다.")
        for rel in name_violations:
            print(f"  - filename: {rel}")
        for hit in content_violations:
            print(f"  - content : {hit}")
        print("파보겔/한국아그로 표기로 교체하거나 에셋을 삭제한 뒤 다시 실행하세요.")

    if bluesky_violations:
        print("[BLUESKY ISOLATION] FAILED — 블루스카이 채널이 퀀트랩(100-Bagger) 계정과 섞여 있습니다.")
        for hit in bluesky_violations:
            print(f"  - channel : {hit}")
        print("파보겔 전용 블루스카이 계정(@parvogel.official)으로 교체한 뒤 다시 실행하세요.")

    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
