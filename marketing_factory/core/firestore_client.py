#!/usr/bin/env python3
"""
Firestore Client Factory — 마케팅 팩토리 공용 Firebase Admin 초기화 모듈

`parvogel-petcare-vip` 프로젝트의 Firestore를 쓰는 모든 모듈(shorts_feed, naver_queue)이
같은 방식으로 인증 정보를 읽도록 단일화한다.

자격 증명 우선순위
1. `PARVOGEL_FIREBASE_SA_BASE64` — GitHub Actions(local worker PC 포함)에서 쓰는 base64 서비스 계정 JSON
2. `PARVOGEL_FIREBASE_SA_PATH` — 서비스 계정 JSON 파일 경로
3. `marketing_factory/config/secrets/parvogel-firebase-sa.json` (기본 경로)

자격 증명이 없거나 firebase-admin 미설치면 `None`을 반환하고, 호출측은 로컬 파일 폴백으로
동작한다(로컬 marketing_queue.json 폴백 유지). 오프라인 테스트용으로
`PARVOGEL_FIRESTORE_DISABLED=1`을 주면 항상 None을 반환한다.
"""

import base64
import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
DEFAULT_SA_PATH = os.path.join(FACTORY_DIR, "config", "secrets", "parvogel-firebase-sa.json")
DEFAULT_PROJECT_ID = "parvogel-petcare-vip"

_firestore_client = None
_init_failed = False


def _truthy(value: str) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def _load_service_account_info():
    """base64 환경변수 → 파일 경로 순으로 서비스 계정 JSON(dict)을 찾는다."""
    raw_b64 = os.getenv("PARVOGEL_FIREBASE_SA_BASE64", "").strip()
    if raw_b64:
        try:
            decoded = base64.b64decode(raw_b64).decode("utf-8")
            info = json.loads(decoded)
            if isinstance(info, dict) and info.get("project_id"):
                return info
            print("[WARN] PARVOGEL_FIREBASE_SA_BASE64 decoded but has no project_id")
        except Exception as exc:
            print(f"[WARN] PARVOGEL_FIREBASE_SA_BASE64 could not be decoded: {exc}")

    sa_path = os.getenv("PARVOGEL_FIREBASE_SA_PATH") or DEFAULT_SA_PATH
    if os.path.exists(sa_path):
        try:
            with open(sa_path, "r", encoding="utf-8") as f:
                info = json.load(f)
            if isinstance(info, dict) and info.get("project_id"):
                return info
        except Exception as exc:
            print(f"[WARN] Firebase service account file could not be read: {exc}")
    return None


def is_firestore_configured() -> bool:
    """자격 증명이 준비돼 있는지만 확인한다(실제 연결은 하지 않음)."""
    if _truthy(os.getenv("PARVOGEL_FIRESTORE_DISABLED", "")):
        return False
    if os.getenv("PARVOGEL_FIREBASE_SA_BASE64", "").strip():
        return True
    sa_path = os.getenv("PARVOGEL_FIREBASE_SA_PATH") or DEFAULT_SA_PATH
    return os.path.exists(sa_path)


def get_firestore_client(force_reload: bool = False):
    """공용 Firestore 클라이언트(없으면 None). 최초 1회만 초기화한다."""
    global _firestore_client, _init_failed
    if force_reload:
        _firestore_client = None
        _init_failed = False
    if _firestore_client is not None:
        return _firestore_client
    if _init_failed:
        return None
    if _truthy(os.getenv("PARVOGEL_FIRESTORE_DISABLED", "")):
        print("[firestore] PARVOGEL_FIRESTORE_DISABLED is set — using local fallback only.")
        _init_failed = True
        return None

    try:
        import firebase_admin
        from firebase_admin import credentials, firestore
    except ImportError as exc:
        print(f"[WARN] firebase-admin not installed: {exc}")
        _init_failed = True
        return None

    info = _load_service_account_info()
    if info is None:
        print(
            "[WARN] Firebase service account not found "
            f"(env PARVOGEL_FIREBASE_SA_BASE64 or file {DEFAULT_SA_PATH})"
        )
        _init_failed = True
        return None

    project_id = os.getenv("PARVOGEL_FIREBASE_PROJECT_ID", "").strip() or info.get("project_id") or DEFAULT_PROJECT_ID
    try:
        if not firebase_admin._apps:
            cred = credentials.Certificate(info)
            firebase_admin.initialize_app(cred, {"projectId": project_id})
        _firestore_client = firestore.client()
        print(f"[firestore] Connected to project '{project_id}'")
        return _firestore_client
    except Exception as exc:
        print(f"[WARN] Firestore initialization failed: {exc}")
        _init_failed = True
        return None


def reset_client_cache() -> None:
    """테스트에서 캐시를 비울 때 사용."""
    global _firestore_client, _init_failed
    _firestore_client = None
    _init_failed = False
