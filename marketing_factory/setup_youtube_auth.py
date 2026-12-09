#!/usr/bin/env python3
"""
YouTube 1-Click OAuth Setup & Auto-Upload Script
— 구글 계정 1회 로그인으로 만료된 YouTube Refresh Token을 즉시 갱신하고,
  렌더링된 파보겔 숏폼 3편(버전 A, B, C)을 YouTube Shorts로 즉시 자동 업로드합니다.
"""

import os
import sys
import json
import time
import base64
import argparse
import subprocess
import webbrowser
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
import requests

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(CURRENT_DIR)

# .env 파일 로드 (marketing_factory/.env 및 루트 .env)
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(CURRENT_DIR, ".env"))
    load_dotenv(os.path.join(PROJECT_DIR, ".env"))
except ImportError:
    pass

CLIENT_ID = os.environ.get("YOUTUBE_CLIENT_ID") or os.environ.get("GOOGLE_CLIENT_ID") or ""
CLIENT_SECRET = os.environ.get("YOUTUBE_CLIENT_SECRET") or os.environ.get("GOOGLE_CLIENT_SECRET") or ""
REDIRECT_URI = "http://localhost:8080/"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
SCOPE = " ".join(SCOPES)
GITHUB_REPO = "hongsoonil02-maker/parvogel"

auth_code_holder = {"code": None, "error": None}


class OAuthCallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        params = urllib.parse.parse_qs(parsed.query)
        if "code" in params:
            auth_code_holder["code"] = params["code"][0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            html = """
            <html><body style="font-family:sans-serif;text-align:center;padding:50px;background:#0f172a;color:#f8fafc;">
            <h1 style="color:#10b981;">🎉 유튜브 OAuth 인증 성공!</h1>
            <p style="font-size:18px;">업로드 + 고정댓글(youtube.force-ssl) 권한 Refresh Token이 발급되었습니다.<br>이 창을 닫으셔도 됩니다.</p>
            </body></html>
            """
            self.wfile.write(html.encode("utf-8"))
        else:
            auth_code_holder["error"] = params.get("error", ["unknown"])[0]
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"Authorization failed or code missing.")

    def log_message(self, format, *args):
        pass  # 침묵


def update_env_file(filepath: str, new_token: str):
    if not os.path.exists(filepath):
        return
    with open(filepath, "r", encoding="utf-8") as f:
        lines = f.readlines()

    found = False
    new_lines = []
    for line in lines:
        if line.startswith("YOUTUBE_REFRESH_TOKEN="):
            new_lines.append(f"YOUTUBE_REFRESH_TOKEN={new_token}\n")
            found = True
        else:
            new_lines.append(line)
    if not found:
        new_lines.append(f"\nYOUTUBE_REFRESH_TOKEN={new_token}\n")

    with open(filepath, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
    print(f"✓ Updated YouTube token in: {filepath}")


def sync_secret_to_github(secret_name: str, secret_value: str, repo: str = GITHUB_REPO) -> bool:
    """GitHub Actions 저장소 시크릿을 REST API + PyNaCl로 자동 동기화"""
    try:
        from nacl import encoding, public
        cred_out = subprocess.check_output(
            ["git", "credential-manager", "get"],
            input="protocol=https\nhost=github.com\n\n",
            text=True,
            timeout=15,
        )
        gh_token = next(
            (l.split("=", 1)[1].strip() for l in cred_out.splitlines() if l.startswith("password=")),
            "",
        )
        if not gh_token:
            print("[WARN] GitHub credential not found; skipping GitHub Secret sync.")
            return False

        headers = {
            "Authorization": f"Bearer {gh_token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "parvogel-oauth-sync",
        }
        pk_resp = requests.get(
            f"https://api.github.com/repos/{repo}/actions/secrets/public-key",
            headers=headers,
            timeout=15,
        )
        if pk_resp.status_code != 200:
            print(f"[WARN] GitHub public-key fetch failed: HTTP {pk_resp.status_code}")
            return False

        pk_data = pk_resp.json()
        pub_key = public.PublicKey(pk_data["key"].encode("utf-8"), encoding.Base64Encoder())
        encrypted = base64.b64encode(public.SealedBox(pub_key).encrypt(secret_value.encode("utf-8"))).decode("utf-8")

        put_resp = requests.put(
            f"https://api.github.com/repos/{repo}/actions/secrets/{secret_name}",
            headers=headers,
            json={"encrypted_value": encrypted, "key_id": pk_data["key_id"]},
            timeout=15,
        )
        if put_resp.status_code in (201, 204):
            print(f"✓ Synced GitHub Actions Secret: {repo} -> {secret_name}")
            return True
        print(f"[WARN] GitHub Secret sync failed: HTTP {put_resp.status_code} - {put_resp.text[:150]}")
        return False
    except Exception as e:
        print(f"[WARN] GitHub Secret sync exception: {e}")
        return False


def verify_granted_scopes(access_token: str) -> list:
    try:
        resp = requests.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"access_token": access_token},
            timeout=15,
        )
        if resp.status_code == 200:
            return resp.json().get("scope", "").split()
    except Exception:
        pass
    return []


def run_auth_and_upload(token_only: bool = False, sync_github: bool = False, timeout_sec: int = 300, open_browser: bool = True):
    print("=" * 65)
    print("🎬 [YOUTUBE SHORTS OAUTH SETUP (upload + force-ssl)]")
    print("=" * 65)

    if not CLIENT_ID or not CLIENT_SECRET:
        print("❌ [오류] YOUTUBE_CLIENT_ID 또는 CLIENT_SECRET이 설정되지 않았습니다.")
        print("   marketing_factory/.env 파일의 설정을 확인해 주세요.")
        return False

    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
    }
    auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)

    if open_browser:
        print("\n👉 브라우저에서 Google 계정(파보겔 공식 유튜브 채널 계정) 승인을 진행합니다...", flush=True)
        print(f"🔗 인증 URL (자동으로 안 열릴 시 복사): {auth_url}\n", flush=True)
        try:
            webbrowser.open(auth_url)
        except Exception:
            pass
    else:
        print("\n⏳ 기존 브라우저 탭의 콜백(새로고침)을 수신 대기합니다...", flush=True)

    server = HTTPServer(("localhost", 8080), OAuthCallbackHandler)
    server.timeout = 5
    deadline = time.time() + timeout_sec
    print(f"⏳ http://localhost:8080/ 에서 로그인 콜백 대기 중 (최대 {timeout_sec}초)...", flush=True)
    while not auth_code_holder["code"] and not auth_code_holder["error"] and time.time() < deadline:
        server.handle_request()
    server.server_close()

    if not auth_code_holder["code"]:
        print(f"❌ 인증 코드 수신 실패/시간초과 (error={auth_code_holder['error']})", flush=True)
        return False

    code = auth_code_holder["code"]
    print("✓ Authorization Code 수신 완료. 토큰 교환 요청 중...", flush=True)

    token_resp = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT_URI,
    }, timeout=15)

    if token_resp.status_code == 200:
        data = token_resp.json()
        refresh_token = data.get("refresh_token")
        access_token = data.get("access_token", "")
        if not refresh_token:
            print("[WARN] Refresh token이 응답에 없습니다 (기존 승인 유지 상태). 새 토큰 강제 발급 필요.")
            return False

        granted = verify_granted_scopes(access_token) if access_token else data.get("scope", "").split()
        has_upload = "https://www.googleapis.com/auth/youtube.upload" in granted
        has_comments = "https://www.googleapis.com/auth/youtube.force-ssl" in granted
        print(f"🎉 새 Refresh Token 발급 성공 (len={len(refresh_token)})")
        print(f"   • youtube.upload    : {'OK' if has_upload else 'MISSING'}")
        print(f"   • youtube.force-ssl : {'OK' if has_comments else 'MISSING'}")

        env_paths = [
            os.path.join(CURRENT_DIR, ".env"),
            os.path.join(PROJECT_DIR, ".env"),
        ]
        for ep in env_paths:
            update_env_file(ep, refresh_token)

        if sync_github:
            sync_secret_to_github("YOUTUBE_REFRESH_TOKEN", refresh_token)

        os.environ["YOUTUBE_CLIENT_ID"] = CLIENT_ID
        os.environ["YOUTUBE_CLIENT_SECRET"] = CLIENT_SECRET
        os.environ["YOUTUBE_REFRESH_TOKEN"] = refresh_token

        if token_only:
            print("\n✅ 토큰 갱신 및 스코프 검증 완료 (--token-only 모드로 즉시 업로드 생략).", flush=True)
            return has_upload and has_comments

        print("\n🚀 갱신된 토큰으로 파보겔 숏폼 3편 YouTube Shorts 업로드 시작...")
        sys.path.insert(0, CURRENT_DIR)
        from core.shortform_release_manager import ShortformReleaseManager
        manager = ShortformReleaseManager()
        res = manager.execute_release(force=True)
        print("\n[업로드 결과 요약]:")
        for v_id, info in res.get("results", {}).items():
            print(f"  • {v_id:25}: YouTube_Shorts -> {info.get('platform_statuses', {}).get('YouTube_Shorts')}")
        return True
    else:
        print(f"❌ 토큰 교환 실패: HTTP {token_resp.status_code} - {token_resp.text}")
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="YouTube OAuth setup with upload + comment(force-ssl) scopes")
    parser.add_argument("--token-only", action="store_true", help="Only refresh & save OAuth token without uploading videos")
    parser.add_argument("--sync-github", action="store_true", help="Also sync YOUTUBE_REFRESH_TOKEN to GitHub Actions Secrets")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser; listen for callback refresh")
    parser.add_argument("--timeout", type=int, default=300, help="Callback wait timeout in seconds")
    args = parser.parse_args()
    ok = run_auth_and_upload(
        token_only=args.token_only,
        sync_github=args.sync_github,
        timeout_sec=args.timeout,
        open_browser=not args.no_browser,
    )
    sys.exit(0 if ok else 1)
