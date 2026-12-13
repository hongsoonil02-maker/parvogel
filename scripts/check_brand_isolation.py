#!/usr/bin/env python3
"""
브랜드 격리 자동 검사 (Build/CI Gate)

파보겔(ParvoGel) 라이브 사이트·공개 에셋에 타 브랜드(몬스멕타/에스앤제이/SNJ/로타겔)가
다시 섞여 들어가지 않도록 배포 전에 저장소를 스캔한다.

검사 대상
- src/data/posts.json (사이트 블로그·프리렌더 콘텐츠)
- src/locales/ (다국어 문구)
- src/ (사이트 컴포넌트·설정)
- public/ (서비스되는 정적 파일: 파일명 + 텍스트 내용)
- index.html

사용법
    python3 scripts/check_brand_isolation.py [--root .]

위반이 있으면 목록을 출력하고 exit code 1로 실패한다.
"""

import argparse
import os
import re
import sys
from typing import Iterable, List, Tuple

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


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="ParvoGel brand isolation check")
    parser.add_argument("--root", default=".", help="repository root (default: .)")
    args = parser.parse_args(argv[1:])

    root = os.path.abspath(args.root)
    name_violations, content_violations = scan(root)

    if not name_violations and not content_violations:
        print("[BRAND ISOLATION] OK — 파보겔 사이트·공개 에셋에 타 브랜드 토큰이 없습니다.")
        return 0

    print("[BRAND ISOLATION] FAILED — 타 브랜드(몬스멕타/에스앤제이/SNJ/로타겔) 노출이 발견되었습니다.")
    for rel in name_violations:
        print(f"  - filename: {rel}")
    for hit in content_violations:
        print(f"  - content : {hit}")
    print("파보겔/한국아그로 표기로 교체하거나 에셋을 삭제한 뒤 다시 실행하세요.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
