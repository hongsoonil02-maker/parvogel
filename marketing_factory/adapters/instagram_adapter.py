#!/usr/bin/env python3
"""
Instagram Reels Adapter — Meta Graph API 자동 업로드
- Instagram Business/Creator 계정에 Reels 업로드
- Resumable Upload 세션을 통해 로컬 비디오 파일을 직접 Instagram Reels로 업로드 지원
- META_ACCESS_TOKEN, META_IG_ACCOUNT_ID 필요 (영구 시스템 토큰 지원)
"""

import os
import json
import time
import requests
from typing import Dict, Any, List
from .base_adapter import BaseMarketingAdapter


class InstagramAdapter(BaseMarketingAdapter):
    name = "Instagram_Reels"

    def validate_config(self) -> bool:
        ig_id = os.getenv("META_IG_ACCOUNT_ID")
        # 100-Bagger Instagram 계정(17841400565015107) 오발송 원천 차단
        if not ig_id or str(ig_id).strip() == "17841400565015107":
            return False
        return bool(
            os.getenv("META_ACCESS_TOKEN")
            and ig_id
        )

    def publish(self, content_data: Dict[str, Any]) -> bool:
        """media_type(REELS|IMAGE|CAROUSEL)에 따라 발행 경로를 나누고, 정적 포스트는 첫 댓글에 링크를 단다."""
        ig_account_id = os.getenv("META_IG_ACCOUNT_ID")
        access_token = os.getenv("META_ACCESS_TOKEN")

        # Strict Brand Guard: 100Bagger Instagram 계정(17841400565015107 / 100baggerquantlab) 오배포 원천 차단
        if str(ig_account_id).strip() == "17841400565015107":
            print(f"[Strict Brand Guard] 🚨 차단됨: 100-Bagger Instagram 계정({ig_account_id})으로 파보겔 콘텐츠가 배포되는 것을 원천 차단했습니다.")
            return False

        media_type = str(content_data.get("media_type") or "").upper()
        image_urls = [str(u).strip() for u in (content_data.get("image_urls") or []) if str(u).strip()]
        caption = content_data.get("caption", content_data.get("description", ""))
        first_comment = str(content_data.get("first_comment") or "").strip()

        published = False
        if media_type == "CAROUSEL" or (media_type != "REELS" and len(image_urls) >= 2):
            published = self.publish_carousel(ig_account_id, access_token, image_urls, caption)
        elif media_type == "IMAGE" or (media_type != "REELS" and len(image_urls) == 1):
            published = self.publish_image(ig_account_id, access_token, image_urls[0], caption)
        else:
            published = self.publish_reel(ig_account_id, access_token, content_data)

        if published and first_comment:
            media_id = str((self.last_result or {}).get("id") or "")
            self.post_first_comment(media_id, first_comment)
        return published

    def publish_reel(self, ig_account_id: str, access_token: str, content_data: Dict[str, Any]) -> bool:
        """기존 릴스 경로(9:16 영상) — 로컬 파일 업로드 또는 공개 URL 컨테이너."""
        video_path = content_data.get("video_path") or ""
        video_url = content_data.get("video_url") or ""
        caption = content_data.get("caption", content_data.get("description", ""))

        # Auto-resolve canonical HTTPS URL on parvogel.kr ONLY if explicitly requested
        if not video_url and video_path and os.getenv("USE_REMOTE_IG_URL") == "1":
            candidate = f"https://parvogel.kr/assets/{os.path.basename(video_path)}"
            try:
                head_resp = requests.head(candidate, timeout=6, allow_redirects=True)
                if head_resp.status_code == 200 and "video" in head_resp.headers.get("Content-Type", "").lower():
                    video_url = candidate
            except Exception:
                pass

        container_id = ""
        if video_url:
            container_id = self._create_remote_reel_container(ig_account_id, access_token, video_url, caption)

        if not container_id and video_path and os.path.exists(video_path):
            container_id = self._upload_local_reel_container(ig_account_id, access_token, video_path, caption)

        if not container_id:
            if not video_url and (not video_path or not os.path.exists(video_path)):
                print(f"[FAIL] Instagram video source missing (video_url={video_url}, video_path={video_path})")
            return False

        return self._publish_container(ig_account_id, access_token, container_id, label="Reel")

    # ── 정적 포스트(단일 이미지 / 캐러셀) ────────────────────────────────
    def publish_image(self, ig_account_id: str, access_token: str, image_url: str, caption: str) -> bool:
        """단일 이미지 포스트 — 공개 HTTPS image_url 필수."""
        if not image_url:
            print("[FAIL] Instagram image_url missing for IMAGE post")
            return False
        try:
            resp = requests.post(
                f"https://graph.facebook.com/v20.0/{ig_account_id}/media",
                data={"image_url": image_url, "caption": caption[:2200], "access_token": access_token},
                timeout=20,
            )
            if resp.status_code not in (200, 201):
                print(f"[FAIL] Instagram image container error: {resp.status_code} - {resp.text[:200]}")
                return False
            container_id = resp.json().get("id", "")
            if not container_id:
                print(f"[FAIL] Instagram image container id missing: {resp.text[:200]}")
                return False
            print(f"[INFO] Instagram image container created: {container_id}")
            return self._publish_container(ig_account_id, access_token, container_id, label="Image")
        except Exception as exc:
            print(f"[EXCEPTION] Instagram image publish: {exc}")
            return False

    def publish_carousel(self, ig_account_id: str, access_token: str, image_urls: List[str], caption: str) -> bool:
        """캐러셀(2~10장) — 자식 컨테이너 생성 → 부모 CAROUSEL 컨테이너 → 발행."""
        urls = [u for u in image_urls if u][:10]
        if len(urls) < 2:
            print(f"[FAIL] Instagram carousel needs 2~10 image urls (got {len(urls)})")
            return False
        child_ids: List[str] = []
        for index, url in enumerate(urls, start=1):
            try:
                resp = requests.post(
                    f"https://graph.facebook.com/v20.0/{ig_account_id}/media",
                    data={"image_url": url, "is_carousel_item": "true", "access_token": access_token},
                    timeout=20,
                )
                if resp.status_code not in (200, 201):
                    print(f"[FAIL] Instagram carousel child {index} error: {resp.status_code} - {resp.text[:200]}")
                    return False
                child_id = resp.json().get("id", "")
                if not child_id:
                    print(f"[FAIL] Instagram carousel child {index} id missing")
                    return False
                child_ids.append(child_id)
            except Exception as exc:
                print(f"[EXCEPTION] Instagram carousel child {index}: {exc}")
                return False
        try:
            resp = requests.post(
                f"https://graph.facebook.com/v20.0/{ig_account_id}/media",
                data={
                    "media_type": "CAROUSEL",
                    "children": ",".join(child_ids),
                    "caption": caption[:2200],
                    "access_token": access_token,
                },
                timeout=20,
            )
            if resp.status_code not in (200, 201):
                print(f"[FAIL] Instagram carousel container error: {resp.status_code} - {resp.text[:200]}")
                return False
            container_id = resp.json().get("id", "")
            print(f"[INFO] Instagram carousel container created: {container_id} ({len(child_ids)} items)")
            return self._publish_container(ig_account_id, access_token, container_id, label="Carousel")
        except Exception as exc:
            print(f"[EXCEPTION] Instagram carousel publish: {exc}")
            return False

    def post_first_comment(self, media_id: str, message: str) -> bool:
        """발행 후 첫 댓글에 구매 링크를 단다(본문 캡션 링크 제거에 따른 전환 동선).

        Instagram Graph API 의 POST /{ig-media-id}/comments 는 `instagram_manage_comments`
        권한이 필요하다. 권한이 없거나 실패하면 발행 자체는 성공으로 두고 사유만 남긴다.
        """
        if not media_id or not message:
            return False
        if os.getenv("META_IG_FIRST_COMMENT", "1").strip() in ("0", "false", "off"):
            print("[INFO] Instagram first comment disabled (META_IG_FIRST_COMMENT=0)")
            return False
        try:
            delay = int(os.getenv("PARVOGEL_FIRST_COMMENT_DELAY", "75") or 75)
        except ValueError:
            delay = 75
        try:
            sleep_for = 3 if os.getenv("PARVOGEL_FAST_TEST") == "1" else max(0, min(delay, 120))
            time.sleep(sleep_for)
            resp = requests.post(
                f"https://graph.facebook.com/v20.0/{media_id}/comments",
                data={"message": message[:2200], "access_token": os.getenv("META_ACCESS_TOKEN")},
                timeout=20,
            )
            if resp.status_code in (200, 201):
                comment_id = resp.json().get("id", "")
                self.last_result = {**(self.last_result or {}), "first_comment_id": comment_id}
                print(f"[SUCCESS] Instagram first comment posted (ID: {comment_id})")
                return True
            self.last_result = {**(self.last_result or {}), "first_comment_error": f"http_{resp.status_code}"}
            print(f"[WARN] Instagram first comment failed: {resp.status_code} - {resp.text[:200]}")
        except Exception as exc:
            self.last_result = {**(self.last_result or {}), "first_comment_error": str(exc)[:120]}
            print(f"[WARN] Instagram first comment exception: {exc}")
        return False

    def _create_remote_reel_container(self, ig_account_id: str, access_token: str, video_url: str, caption: str) -> str:
        """Meta가 공개 HTTPS URL에서 MP4를 직접 다운로드하여 릴스 컨테이너 생성 (rupload 오류 우회)"""
        init_url = f"https://graph.facebook.com/v20.0/{ig_account_id}/media"
        payload = {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption[:2200],
            "share_to_feed": True,
            "access_token": access_token,
        }
        try:
            print(f"[INFO] Creating Instagram Reel via remote HTTPS fetch: {video_url}")
            resp = requests.post(init_url, data=payload, timeout=20)
            if resp.status_code in [200, 201]:
                cid = resp.json().get("id", "")
                if cid:
                    print(f"[INFO] Instagram remote Reel container created: {cid}")
                    return cid
            print(f"[WARN] Instagram remote URL init failed: {resp.status_code} - {resp.text[:200]}")
        except Exception as e:
            print(f"[WARN] Instagram remote URL exception: {e}")
        return ""

    def _ensure_faststart(self, video_path: str):
        """Meta rupload 서버가 moov 아톰 후방 배치 MP4를 거부하는 문제 방지용 faststart 리먹스"""
        try:
            with open(video_path, "rb") as f:
                head = f.read(4096)
            if b"moov" in head:
                return video_path, None
            import subprocess, tempfile
            fd, tmp_path = tempfile.mkstemp(suffix=".mp4", prefix="ig_faststart_")
            os.close(fd)
            res = subprocess.run(
                ["ffmpeg", "-y", "-i", video_path, "-c", "copy", "-movflags", "+faststart", tmp_path],
                capture_output=True, text=True
            )
            if res.returncode == 0 and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 0:
                print("[INFO] Applied +faststart MP4 optimization for Instagram Reels")
                return tmp_path, tmp_path
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception as e:
            print(f"[WARN] Faststart helper skipped: {e}")
        return video_path, None

    def _transcode_ig_lightweight(self, video_path: str):
        """Meta rupload 400 ProcessingFailedError 재시도용 경량 Reels 규격(CFR 30fps, yuv420p, <=2.5Mbps, AAC 128k, +faststart) 재인코딩"""
        try:
            import subprocess, tempfile
            fd, tmp_path = tempfile.mkstemp(suffix=".mp4", prefix="ig_reencode_")
            os.close(fd)
            res = subprocess.run(
                [
                    "ffmpeg", "-y", "-i", video_path,
                    "-c:v", "libx264", "-preset", "fast", "-crf", "24",
                    "-maxrate", "2500k", "-bufsize", "5000k",
                    "-pix_fmt", "yuv420p", "-r", "30", "-g", "60",
                    "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
                    "-movflags", "+faststart",
                    tmp_path,
                ],
                capture_output=True, text=True, timeout=180
            )
            if res.returncode == 0 and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 0:
                mb = os.path.getsize(tmp_path) / (1024 * 1024)
                print(f"[INFO] Created Instagram-optimized lightweight MP4 ({mb:.2f} MB) for retry")
                return tmp_path
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception as e:
            print(f"[WARN] Instagram lightweight transcode skipped: {e}")
        return None

    def _upload_local_reel_container(self, ig_account_id: str, access_token: str, video_path: str, caption: str) -> str:
        """Meta Resumable Upload 프로토콜을 사용해 로컬 비디오 직접 업로드 (간헐적 400 ProcessingFailedError 대응 새 컨테이너 재시도 포함)"""
        upload_src_path, tmp_faststart = self._ensure_faststart(video_path)
        temp_files = [tmp_faststart] if tmp_faststart else []
        init_url = f"https://graph.facebook.com/v20.0/{ig_account_id}/media"
        init_payload = {
            "media_type": "REELS",
            "upload_type": "resumable",
            "caption": caption[:2200],
            "share_to_feed": True,
            "access_token": access_token
        }
        max_upload_attempts = 3
        lightweight_done = False

        try:
            for attempt in range(1, max_upload_attempts + 1):
                file_size = os.path.getsize(upload_src_path)

                # 1. 컨테이너 초기화 (upload_type=resumable) — 실패 후 재시도 시 반드시 새 컨테이너 생성
                init_resp = requests.post(init_url, data=init_payload, timeout=15)
                if init_resp.status_code not in [200, 201]:
                    try:
                        err = init_resp.json().get("error", {})
                        if err.get("code") == 190:
                            print(f"[FAIL] Instagram token expired (190): {err.get('message', '')[:150]}")
                            return ""
                    except Exception:
                        pass
                    print(f"[FAIL] Instagram init error (attempt {attempt}/{max_upload_attempts}): {init_resp.status_code} - {init_resp.text[:200]}")
                    if attempt < max_upload_attempts:
                        time.sleep(5 * attempt)
                        continue
                    return ""

                init_data = init_resp.json()
                container_id = init_data.get("id")
                upload_url = init_data.get("uri")

                if not upload_url:
                    print(f"[FAIL] Instagram upload uri missing in response: {init_data}")
                    return ""

                # 2. 로컬 비디오 바이너리 스트리밍 업로드 (rupload.facebook.com)
                upload_headers = {
                    "Authorization": f"OAuth {access_token}",
                    "offset": "0",
                    "file_size": str(file_size),
                    "Content-Type": "application/octet-stream"
                }

                try:
                    with open(upload_src_path, "rb") as vf:
                        up_resp = requests.post(upload_url, data=vf, headers=upload_headers, timeout=120)
                except Exception as up_err:
                    print(f"[WARN] Instagram binary upload exception (attempt {attempt}/{max_upload_attempts}): {up_err}")
                    if attempt < max_upload_attempts:
                        time.sleep(5 * attempt)
                        continue
                    return ""

                if up_resp.status_code in [200, 201]:
                    print(f"[INFO] Instagram local video uploaded to container: {container_id} (attempt {attempt}, {file_size / (1024 * 1024):.2f} MB)")
                    return container_id

                print(f"[WARN] Instagram binary upload failed (attempt {attempt}/{max_upload_attempts}): {up_resp.status_code} - {up_resp.text[:200]}")
                if attempt < max_upload_attempts:
                    # 1차 실패 후 파일이 15MB 초과이거나 ProcessingFailedError면 Reels 최적 경량 재인코딩 후 새 컨테이너로 재시도
                    if not lightweight_done and (file_size > 15 * 1024 * 1024 or "ProcessingFailedError" in up_resp.text):
                        reencoded = self._transcode_ig_lightweight(video_path)
                        if reencoded:
                            upload_src_path = reencoded
                            temp_files.append(reencoded)
                            lightweight_done = True
                    time.sleep(5 * attempt)

            print("[FAIL] Instagram binary upload failed after all retry attempts")
            return ""
        except Exception as e:
            print(f"[EXCEPTION] Instagram upload local reel: {e}")
            return ""
        finally:
            for tf in temp_files:
                if tf and os.path.exists(tf):
                    try:
                        os.remove(tf)
                    except Exception:
                        pass

    def _publish_reel(self, ig_account_id: str, access_token: str, container_id: str) -> bool:
        """하위 호환용 별칭(기존 호출 경로 유지)."""
        return self._publish_container(ig_account_id, access_token, container_id, label="Reel")

    def _publish_container(self, ig_account_id: str, access_token: str, container_id: str, label: str = "Media") -> bool:
        status_url = f"https://graph.facebook.com/v20.0/{container_id}"
        url = f"https://graph.facebook.com/v20.0/{ig_account_id}/media_publish"
        payload = {
            "creation_id": container_id,
            "access_token": access_token
        }
        max_retries = 30
        print(f"[INFO] Waiting for Instagram {label} processing...")
        for attempt in range(max_retries):
            time.sleep(5)
            try:
                st_resp = requests.get(
                    status_url,
                    params={"fields": "status_code,status", "access_token": access_token},
                    timeout=10,
                )
                if st_resp.status_code == 200:
                    st_data = st_resp.json()
                    sc = st_data.get("status_code", "")
                    if sc == "ERROR":
                        print(f"[FAIL] Instagram {label} container processing error: {st_data}")
                        return False
                    if sc == "IN_PROGRESS":
                        continue

                resp = requests.post(url, data=payload, timeout=15)
                if resp.status_code in [200, 201]:
                    media_id = resp.json().get("id", "unknown")
                    permalink = ""
                    try:
                        p_resp = requests.get(
                            f"https://graph.facebook.com/v20.0/{media_id}",
                            params={"fields": "permalink,media_type,media_product_type", "access_token": access_token},
                            timeout=10,
                        )
                        if p_resp.status_code == 200:
                            permalink = p_resp.json().get("permalink", "")
                    except Exception:
                        pass
                    self.last_result = {"id": media_id, "url": permalink, "media_label": label}
                    print(f"[SUCCESS] Instagram {label} published (ID: {media_id}{f' | {permalink}' if permalink else ''})")
                    return True

                resp_data = resp.json()
                err_obj = resp_data.get("error", {})
                error_msg = err_obj.get("message", "")
                err_code = err_obj.get("code")
                err_sub = err_obj.get("error_subcode")
                if (
                    err_code == 9007
                    or err_sub == 2207027
                    or "processing" in error_msg.lower()
                    or "not ready" in error_msg.lower()
                    or "not available" in error_msg.lower()
                ):
                    continue
                else:
                    print(f"[FAIL] Instagram {label} publish error: {resp.status_code} - {resp.text[:200]}")
                    return False
            except Exception as e:
                print(f"[EXCEPTION] Instagram {label} publish attempt {attempt+1}: {e}")

        print(f"[FAIL] Instagram {label} publishing timed out")
        return False
