#!/usr/bin/env python3
"""
Facebook Page Adapter — Meta Graph API 자동 포스팅

발행 분기(기존에는 video_path가 항상 있어 피드/사진 분기가 죽어 있었다)
- VIDEO  : 로컬 MP4 → /{page}/videos
- PHOTO  : 사진 1장(공개 URL 또는 로컬 파일) → /{page}/photos
- PHOTOS : 사진 2~10장(비공개 업로드 후 attached_media 로 피드 글) → /{page}/feed
- TEXT   : 고민형 텍스트 글 → /{page}/feed
- 정적 포스트(PHOTO/PHOTOS/TEXT)는 발행 후 /{post_id}/comments 로 **첫 댓글**에 구매 링크를 단다.
  (인스타는 본문 캡션 링크를 빼고 첫 댓글로 유도하는 것과 같은 동선)
"""

import os
import time
import requests
from typing import Any, Dict, List, Optional, Tuple
from .base_adapter import BaseMarketingAdapter


class FacebookAdapter(BaseMarketingAdapter):
    name = "Facebook_Page"

    def validate_config(self) -> bool:
        page_id = os.getenv("META_FB_PAGE_ID")
        # 100-Bagger Facebook 페이지(1122720527593728) 오발송 원천 차단
        if not page_id or str(page_id).strip() == "1122720527593728":
            return False
        return bool(
            os.getenv("META_FB_PAGE_TOKEN")
            and page_id
        )

    def publish(self, content_data: Dict[str, Any]) -> bool:
        page_id = os.getenv("META_FB_PAGE_ID")
        page_token = os.getenv("META_FB_PAGE_TOKEN")

        # Strict Brand Guard: 100-Bagger Facebook 페이지 오배포 원천 차단
        if str(page_id).strip() == "1122720527593728":
            print(f"[Strict Brand Guard] 🚨 차단됨: 100-Bagger Facebook 페이지({page_id})로 파보겔 콘텐츠가 배포되는 것을 원천 차단했습니다.")
            return False

        video_path = content_data.get("video_path") or ""
        media_type = str(content_data.get("media_type") or "").upper()
        message = content_data.get("caption") or content_data.get("text") or content_data.get("body") or content_data.get("description", "")
        title = content_data.get("title", "파보겔 임상 케이스")
        image_urls = [str(u).strip() for u in (content_data.get("image_urls") or []) if str(u).strip()]
        image_paths = [str(p).strip() for p in (content_data.get("images") or []) if str(p).strip()]
        first_comment = str(content_data.get("first_comment") or "").strip()

        has_video = bool(video_path and os.path.exists(video_path))
        has_images = bool(image_urls or image_paths)

        if media_type == "VIDEO" or (media_type not in ("PHOTO", "PHOTOS", "TEXT") and has_video):
            return self._upload_video(page_id, page_token, video_path, title, message)

        if media_type in ("PHOTO", "PHOTOS") or (media_type != "TEXT" and has_images):
            published, post_id = self._publish_photos(page_id, page_token, image_urls, image_paths, message)
        else:
            published, post_id = self._publish_feed_post(page_id, page_token, message, content_data.get("links", {}).get("landing", ""))

        if published and post_id and first_comment:
            self._post_first_comment(page_token, post_id, first_comment)
        return published

    # ── 사진(단일/여러 장) ──────────────────────────────────────────────
    def _publish_photos(
        self,
        page_id: str,
        page_token: str,
        image_urls: List[str],
        image_paths: List[str],
        message: str,
    ) -> Tuple[bool, str]:
        sources = self._photo_sources(image_urls, image_paths)
        if not sources:
            print("[FAIL] Facebook photo publish requested but no image source available")
            return False, ""

        if len(sources) == 1:
            return self._publish_single_photo(page_id, page_token, sources[0], message)
        return self._publish_multi_photo(page_id, page_token, sources, message)

    @staticmethod
    def _photo_sources(image_urls: List[str], image_paths: List[str]) -> List[Dict[str, Any]]:
        """로컬 파일과 공개 URL은 같은 이미지의 두 표현이므로 절대 합치지 않는다.

        로컬 파일이 있으면 그것을 우선 사용하고, 없을 때만 공개 URL을 쓴다.
        (과거에는 둘을 합쳐 카드뉴스가 중복 업로드될 수 있었다.)
        """
        local = [{"path": path} for path in image_paths if path and os.path.exists(path)]
        if local:
            return local
        seen = set()
        sources: List[Dict[str, Any]] = []
        for url in image_urls:
            if url and url not in seen:
                seen.add(url)
                sources.append({"url": url})
        return sources

    def _publish_single_photo(self, page_id: str, page_token: str, source: Dict[str, Any], message: str) -> Tuple[bool, str]:
        url = f"https://graph.facebook.com/v18.0/{page_id}/photos"
        data: Dict[str, Any] = {"caption": message[:5000], "published": "true", "access_token": page_token}
        files = None
        try:
            if source.get("url"):
                data["url"] = source["url"]
                resp = requests.post(url, data=data, timeout=60)
            else:
                with open(source["path"], "rb") as fh:
                    files = {"source": (os.path.basename(source["path"]), fh, "image/png")}
                    resp = requests.post(url, data=data, files=files, timeout=120)
            if resp.status_code in (200, 201):
                photo_id = str(resp.json().get("id", ""))
                post_id = self._resolve_post_id(photo_id, page_token) or photo_id
                self.last_result = {
                    "id": post_id,
                    "photo_id": photo_id,
                    "url": f"https://www.facebook.com/{page_id}/posts/{post_id.split('_')[-1]}" if post_id else "",
                }
                print(f"[SUCCESS] Facebook photo published (photo: {photo_id} | post: {post_id})")
                return True, post_id
            print(f"[FAIL] Facebook photo error: {resp.status_code} - {resp.text[:200]}")
        except Exception as exc:
            print(f"[EXCEPTION] Facebook photo publish: {exc}")
        return False, ""

    def _publish_multi_photo(
        self,
        page_id: str,
        page_token: str,
        sources: List[Dict[str, Any]],
        message: str,
    ) -> Tuple[bool, str]:
        photo_ids: List[str] = []
        for index, source in enumerate(sources[:10], start=1):
            upload_url = f"https://graph.facebook.com/v18.0/{page_id}/photos"
            data = {"published": "false", "access_token": page_token}
            try:
                if source.get("url"):
                    data["url"] = source["url"]
                    resp = requests.post(upload_url, data=data, timeout=60)
                else:
                    with open(source["path"], "rb") as fh:
                        resp = requests.post(
                            upload_url, data=data, files={"source": (os.path.basename(source["path"]), fh, "image/png")}, timeout=120
                        )
                if resp.status_code not in (200, 201):
                    print(f"[FAIL] Facebook photo upload {index} error: {resp.status_code} - {resp.text[:200]}")
                    return False, ""
                photo_ids.append(str(resp.json().get("id", "")))
            except Exception as exc:
                print(f"[EXCEPTION] Facebook photo upload {index}: {exc}")
                return False, ""
        return self._publish_feed_with_photos(page_id, page_token, message, photo_ids)

    def _publish_feed_with_photos(self, page_id: str, page_token: str, message: str, photo_ids: List[str]) -> Tuple[bool, str]:
        url = f"https://graph.facebook.com/v18.0/{page_id}/feed"
        data: Dict[str, Any] = {"message": message[:5000], "access_token": page_token}
        for index, photo_id in enumerate(photo_ids):
            data[f"attached_media[{index}]"] = f'{{"media_fbid":"{photo_id}"}}'
        try:
            resp = requests.post(url, data=data, timeout=45)
            if resp.status_code in (200, 201):
                post_id = str(resp.json().get("id", ""))
                self.last_result = {
                    "id": post_id,
                    "photo_ids": photo_ids,
                    "url": f"https://www.facebook.com/{page_id}/posts/{post_id.split('_')[-1]}" if post_id else "",
                }
                print(f"[SUCCESS] Facebook multi-photo post published (ID: {post_id}, {len(photo_ids)}장)")
                return True, post_id
            print(f"[FAIL] Facebook feed attached_media error: {resp.status_code} - {resp.text[:200]}")
        except Exception as exc:
            print(f"[EXCEPTION] Facebook multi-photo feed: {exc}")
        return False, ""

    def _resolve_post_id(self, photo_id: str, page_token: str) -> str:
        """사진 객체에서 피드 스토리(post) ID를 얻는다 — 첫 댓글을 달 대상."""
        if not photo_id:
            return ""
        try:
            resp = requests.get(
                f"https://graph.facebook.com/v18.0/{photo_id}",
                params={"fields": "post_id", "access_token": page_token},
                timeout=15,
            )
            if resp.status_code == 200:
                return str(resp.json().get("post_id") or photo_id)
        except Exception:
            pass
        return photo_id

    def _post_first_comment(self, page_token: str, post_id: str, message: str) -> bool:
        if not post_id or not message:
            return False
        if os.getenv("META_FB_FIRST_COMMENT", "1").strip() in ("0", "false", "off"):
            print("[INFO] Facebook first comment disabled (META_FB_FIRST_COMMENT=0)")
            return False
        try:
            delay = int(os.getenv("PARVOGEL_FIRST_COMMENT_DELAY", "75") or 75)
        except ValueError:
            delay = 75
        try:
            time.sleep(3 if os.getenv("PARVOGEL_FAST_TEST") == "1" else max(0, min(delay, 120)))
            resp = requests.post(
                f"https://graph.facebook.com/v18.0/{post_id}/comments",
                data={"message": message[:8000], "access_token": page_token},
                timeout=20,
            )
            if resp.status_code in (200, 201):
                comment_id = str(resp.json().get("id", ""))
                self.last_result = {**(self.last_result or {}), "first_comment_id": comment_id}
                print(f"[SUCCESS] Facebook first comment posted (ID: {comment_id})")
                return True
            print(f"[WARN] Facebook first comment failed: {resp.status_code} - {resp.text[:200]}")
        except Exception as exc:
            print(f"[WARN] Facebook first comment exception: {exc}")
        return False

    # ── 텍스트/링크 피드 ────────────────────────────────────────────────
    def _publish_feed_post(self, page_id: str, page_token: str, message: str, link: str = "") -> Tuple[bool, str]:
        url = f"https://graph.facebook.com/v18.0/{page_id}/feed"
        payload = {
            "message": message,
            "access_token": page_token
        }
        if link:
            payload["link"] = link

        try:
            resp = requests.post(url, data=payload, timeout=15)
            if resp.status_code in [200, 201]:
                post_id = resp.json().get("id", "unknown")
                self.last_result = {"id": post_id, "url": f"https://www.facebook.com/{post_id}"}
                print(f"[SUCCESS] Facebook Feed Post published (ID: {post_id})")
                return True, str(post_id)
            else:
                print(f"[FAIL] Facebook feed error: {resp.status_code} - {resp.text[:200]}")
        except Exception as e:
            print(f"[EXCEPTION] Facebook publish feed: {e}")
        return False, ""

    def _upload_video(self, page_id: str, page_token: str, video_path: str, title: str, description: str) -> bool:
        url = f"https://graph-video.facebook.com/v18.0/{page_id}/videos"
        payload = {
            "title": title[:100],
            "description": description[:5000],
            "access_token": page_token
        }

        try:
            with open(video_path, "rb") as vf:
                files = {"source": vf}
                resp = requests.post(url, data=payload, files=files, timeout=120)

            if resp.status_code in [200, 201]:
                video_id = resp.json().get("id", "unknown")
                self.last_result = {
                    "id": video_id,
                    "url": f"https://www.facebook.com/{page_id}/videos/{video_id}",
                }
                print(f"[SUCCESS] Facebook Video/Reels uploaded (ID: {video_id})")
                return True
            else:
                print(f"[FAIL] Facebook video error: {resp.status_code} - {resp.text[:200]}")
        except Exception as e:
            print(f"[EXCEPTION] Facebook upload video: {e}")
        return False
