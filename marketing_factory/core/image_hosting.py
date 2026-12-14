#!/usr/bin/env python3
"""
ImageHosting — 정적 포스트 카드 이미지를 '공개 HTTPS URL'로 올린다

왜 필요한가
- Meta Graph API(인스타그램 IMAGE/CAROUSEL 컨테이너)는 이미지 바이너리를 직접 받지 않고
  **공개 접근 가능한 image_url**만 받는다. 페이스북은 로컬 파일도 되지만 인스타는 안 된다.
- 러너에서 방금 만든 PNG는 어디에도 공개돼 있지 않으므로 발행 전에 호스팅이 필요하다.

호스팅 경로(우선순위, 모두 발행 전 HEAD 검증)
1. firebase_storage — 이미 쓰는 `parvogel-petcare-vip` 서비스 계정(GitHub Secret
   `PARVOGEL_FIREBASE_SA_BASE64`) 재사용. 버킷만 있으면 추가 시크릿이 필요 없다.
2. github_branch   — `social-assets` 브랜치에 커밋하고 raw.githubusercontent.com 으로 서빙.
   GitHub Actions 의 GITHUB_TOKEN(contents: write)으로 동작한다.
3. static_site     — `public/assets/social/...` 이 이미 배포돼 있는 경우(수동 배포 자산).
4. 실패 시 — 어느 경로도 공개 URL을 만들지 못하면 사유를 그대로 돌려주고, 오케스트레이터는
   인스타 발행을 건너뛴다(페이스북은 로컬 파일 업로드로 계속 진행).

`PARVOGEL_IMAGE_HOST=auto|firebase|github|static|off` 로 경로를 고정할 수 있다.
"""

import base64
import json
import os
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)

DEFAULT_STATIC_BASE = "https://parvogel.kr"
STATIC_PREFIX = "assets/social"
GITHUB_API = "https://api.github.com"
DEFAULT_ASSET_BRANCH = "social-assets"

PROVIDER_ORDER: Tuple[str, ...] = ("firebase_storage", "github_branch", "static_site")


def _truthy(value: str) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def object_name_for(path: str, date_tag: Optional[str] = None) -> str:
    """저장소 밖 공개 이름 — 날짜 폴더 아래 파일명 그대로."""
    name = os.path.basename(path)
    tag = str(date_tag or "").strip() or "latest"
    return f"social/{tag}/{name}"


def verify_public_url(url: str, timeout: float = 10.0) -> Tuple[bool, str]:
    """공개 접근 가능한 이미지 URL인지 확인한다(HEAD, 실패 시 부분 GET)."""
    if not url or not url.lower().startswith("https://"):
        return False, "not_https"
    try:
        resp = requests.head(url, timeout=timeout, allow_redirects=True)
        if resp.status_code in (405, 501):  # HEAD 미지원 호스트
            resp = requests.get(url, timeout=timeout, stream=True)
            resp.close()
        if resp.status_code != 200:
            return False, f"http_{resp.status_code}"
        content_type = (resp.headers.get("Content-Type") or "").lower()
        if content_type and not content_type.startswith("image/") and "octet-stream" not in content_type:
            return False, f"content_type:{content_type}"
        return True, "ok"
    except Exception as exc:  # 네트워크 실패도 '검증 불가'로 보고한다
        return False, f"error:{exc.__class__.__name__}"


class HostingReport:
    """발행 전 호스팅 시도 결과(리포트·로그·PR 본문에 그대로 쓰는 구조)."""

    def __init__(self) -> None:
        self.attempts: List[Dict[str, Any]] = []
        self.urls: Dict[str, str] = {}
        self.provider: str = "none"

    def add(self, provider: str, status: str, detail: str = "", urls: Optional[Dict[str, str]] = None) -> None:
        entry = {"provider": provider, "status": status, "detail": detail}
        if urls:
            entry["urls"] = len(urls)
        self.attempts.append(entry)
        if urls:
            self.urls.update(urls)
            self.provider = provider

    def needs(self) -> List[str]:
        """사람이 채워야 하는 설정 목록(자동 발행이 안 될 때의 안내)."""
        needs: List[str] = []
        for entry in self.attempts:
            if entry["status"].startswith("not_configured") or entry["status"].startswith("failed"):
                needs.append(f"{entry['provider']}: {entry['detail']}")
        return needs

    def as_dict(self) -> Dict[str, Any]:
        return {
            "provider": self.provider,
            "attempts": self.attempts,
            "urls": self.urls,
            "needs": self.needs(),
        }


class FirebaseStorageProvider:
    name = "firebase_storage"

    def __init__(self) -> None:
        self.bucket_name = os.getenv("PARVOGEL_FIREBASE_STORAGE_BUCKET", "").strip()
        self._client = None

    def _service_account(self) -> Optional[Dict[str, Any]]:
        try:
            try:
                from core.firestore_client import _load_service_account_info  # 공용 자격증명 로더 재사용
            except (ImportError, ValueError):
                from .firestore_client import _load_service_account_info
            return _load_service_account_info()
        except Exception:
            raw = os.getenv("PARVOGEL_FIREBASE_SA_BASE64", "").strip()
            if not raw:
                return None
            try:
                info = json.loads(base64.b64decode(raw).decode("utf-8"))
                return info if isinstance(info, dict) else None
            except Exception:
                return None

    def is_configured(self) -> Tuple[bool, str]:
        if _truthy(os.getenv("PARVOGEL_FIRESTORE_DISABLED", "")):
            return False, "not_configured: PARVOGEL_FIRESTORE_DISABLED"
        info = self._service_account()
        if not info:
            return False, "not_configured: PARVOGEL_FIREBASE_SA_BASE64/서비스계정 파일 없음"
        try:
            import firebase_admin  # noqa: F401
        except ImportError:
            return False, "not_configured: firebase-admin 미설치"
        return True, "ok"

    def _bucket_candidates(self, project_id: str) -> List[str]:
        if self.bucket_name:
            return [self.bucket_name]
        public = os.getenv("PARVOGEL_FIREBASE_STORAGE_PUBLIC_BUCKET", "").strip()
        names = [f"{project_id}.firebasestorage.app", f"{project_id}.appspot.com"]
        if public:
            names.insert(0, public)
        return names

    def upload(self, paths: Sequence[str], date_tag: Optional[str]) -> Tuple[Dict[str, str], str]:
        info = self._service_account() or {}
        project_id = str(info.get("project_id") or "").strip()
        if not project_id:
            return {}, "failed: 서비스 계정에 project_id 없음"

        import firebase_admin
        from firebase_admin import credentials, storage as fb_storage

        try:
            firebase_admin.get_app()
        except ValueError:
            firebase_admin.initialize_app(credentials.Certificate(info))

        last_error = ""
        for bucket_name in self._bucket_candidates(project_id):
            urls: Dict[str, str] = {}
            try:
                bucket = fb_storage.bucket(bucket_name)
                for path in paths:
                    object_name = object_name_for(path, date_tag)
                    blob = bucket.blob(object_name)
                    blob.upload_from_filename(path, content_type="image/png")
                    try:
                        blob.make_public()
                    except Exception as exc:  # 버킷 정책상 공개 불가 → 공개 URL 검증에서 걸러진다
                        last_error = f"make_public 실패({exc.__class__.__name__})"
                    urls[path] = f"https://storage.googleapis.com/{bucket_name}/{object_name}"
                return urls, f"bucket={bucket_name}"
            except Exception as exc:
                last_error = f"{bucket_name}: {exc.__class__.__name__}: {str(exc)[:160]}"
                continue
        return {}, f"failed: {last_error or '버킷 접근 실패'}"


class GitHubBranchProvider:
    name = "github_branch"

    def __init__(self) -> None:
        self.token = os.getenv("GITHUB_TOKEN", "").strip() or os.getenv("GH_TOKEN", "").strip()
        self.repo = os.getenv("SOCIAL_ASSET_REPO", "").strip() or os.getenv("GITHUB_REPOSITORY", "").strip()
        self.branch = os.getenv("SOCIAL_ASSET_BRANCH", "").strip() or DEFAULT_ASSET_BRANCH

    def is_configured(self) -> Tuple[bool, str]:
        if not self.token:
            return False, "not_configured: GITHUB_TOKEN 없음"
        if not self.repo:
            return False, "not_configured: SOCIAL_ASSET_REPO/GITHUB_REPOSITORY 없음"
        return True, "ok"

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _ensure_branch(self) -> Tuple[bool, str]:
        timeout = 20
        try:
            resp = requests.get(f"{GITHUB_API}/repos/{self.repo}/branches/{self.branch}", headers=self._headers(), timeout=timeout)
            if resp.status_code == 200:
                return True, "exists"
            if resp.status_code not in (404,):
                return False, f"failed: branch lookup http_{resp.status_code}"
            repo_resp = requests.get(f"{GITHUB_API}/repos/{self.repo}", headers=self._headers(), timeout=timeout)
            default_branch = (repo_resp.json() or {}).get("default_branch", "master") if repo_resp.status_code == 200 else "master"
            ref_resp = requests.get(
                f"{GITHUB_API}/repos/{self.repo}/git/ref/heads/{default_branch}", headers=self._headers(), timeout=timeout
            )
            if ref_resp.status_code != 200:
                return False, f"failed: base ref http_{ref_resp.status_code}"
            sha = (ref_resp.json() or {}).get("object", {}).get("sha", "")
            if not sha:
                return False, "failed: base ref sha 없음"
            create = requests.post(
                f"{GITHUB_API}/repos/{self.repo}/git/refs",
                headers=self._headers(),
                json={"ref": f"refs/heads/{self.branch}", "sha": sha},
                timeout=timeout,
            )
            if create.status_code in (201, 422):
                return True, "created"
            return False, f"failed: branch create http_{create.status_code}"
        except Exception as exc:
            return False, f"failed: {exc.__class__.__name__}"

    def upload(self, paths: Sequence[str], date_tag: Optional[str]) -> Tuple[Dict[str, str], str]:
        ok, detail = self._ensure_branch()
        if not ok:
            return {}, detail
        urls: Dict[str, str] = {}
        for path in paths:
            object_name = object_name_for(path, date_tag)
            try:
                with open(path, "rb") as f:
                    encoded = base64.b64encode(f.read()).decode("ascii")
            except OSError as exc:
                return urls, f"failed: 파일 읽기 실패 {exc}"
            payload: Dict[str, Any] = {
                "message": f"chore(social-assets): add card {os.path.basename(path)}",
                "content": encoded,
                "branch": self.branch,
            }
            contents_url = f"{GITHUB_API}/repos/{self.repo}/contents/{object_name}"
            existing = requests.get(contents_url, headers=self._headers(), params={"ref": self.branch}, timeout=20)
            if existing.status_code == 200:
                payload["sha"] = (existing.json() or {}).get("sha", "")
            put = requests.put(contents_url, headers=self._headers(), json=payload, timeout=30)
            if put.status_code not in (200, 201):
                return urls, f"failed: contents put http_{put.status_code} {put.text[:120]}"
            urls[path] = f"https://raw.githubusercontent.com/{self.repo}/{self.branch}/{object_name}"
        return urls, f"branch={self.branch}"


class StaticSiteProvider:
    """이미 `public/assets/social/...` 로 배포된 자산만 URL을 만든다(업로드 없음)."""

    name = "static_site"

    def __init__(self) -> None:
        self.base = os.getenv("PARVOGEL_STATIC_ASSET_BASE", DEFAULT_STATIC_BASE).rstrip("/")

    def is_configured(self) -> Tuple[bool, str]:
        return True, "ok"

    def upload(self, paths: Sequence[str], date_tag: Optional[str]) -> Tuple[Dict[str, str], str]:
        urls = {path: f"{self.base}/{STATIC_PREFIX}/{object_name_for(path, date_tag).split('social/', 1)[-1]}" for path in paths}
        return urls, f"base={self.base}"


def _provider(name: str):
    return {
        "firebase_storage": FirebaseStorageProvider,
        "github_branch": GitHubBranchProvider,
        "static_site": StaticSiteProvider,
    }[name]()


def host_images(
    paths: Sequence[str],
    date_tag: Optional[str] = None,
    verify: bool = True,
    providers: Optional[Sequence[str]] = None,
) -> HostingReport:
    """카드 이미지들을 공개 URL로 올린다. 실패는 예외가 아니라 리포트로 돌려준다."""
    report = HostingReport()
    existing = [p for p in paths if p and os.path.exists(p)]
    if not existing:
        report.add("none", "skipped", "호스팅할 이미지 없음")
        return report

    mode = os.getenv("PARVOGEL_IMAGE_HOST", "auto").strip().lower() or "auto"
    if mode == "off":
        report.add("none", "disabled", "PARVOGEL_IMAGE_HOST=off")
        return report

    order = [mode] if mode in PROVIDER_ORDER else list(providers or PROVIDER_ORDER)
    pending = list(existing)

    for name in order:
        if not pending:
            break
        provider = _provider(name)
        configured, config_detail = provider.is_configured()
        if not configured:
            report.add(name, config_detail.split(":")[0].strip(), config_detail)
            continue
        urls, detail = provider.upload(pending, date_tag)
        if not urls:
            report.add(name, "failed", detail)
            continue
        if verify:
            verified: Dict[str, str] = {}
            for path, url in urls.items():
                ok, reason = verify_public_url(url)
                if ok:
                    verified[path] = url
                else:
                    report.add(name, "unverified", f"{os.path.basename(path)}: {reason}")
            urls = verified
        if urls:
            report.add(name, "ok", detail, urls)
            pending = [p for p in pending if p not in urls]
        else:
            report.add(name, "failed", f"{detail} (공개 검증 실패)")
    if pending:
        report.add("none", "failed", f"공개 URL 미확보 {len(pending)}장")
    return report


if __name__ == "__main__":
    target = sys.argv[1:]
    result = host_images(target, date_tag="preview").as_dict()
    print(json.dumps(result, ensure_ascii=False, indent=2))
