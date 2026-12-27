#!/usr/bin/env python3
"""
Marketing Master — 파보겔(Parvogel) 순수 B2C 멀티채널 마케팅 자동화 총괄 오케스트레이터
- KST(Asia/Seoul) 기준 매일 1회 자동 실행 (GitHub Actions 단일 운영)
- 요일별·ISO 주차별 비중복 숏폼 자동 제작 — 리얼 임상 스토리텔링 다큐(real_clinical_docu) 주력:
  · 매일 구체적 시간 + 위기 상황 + 반전 회복 결과 훅 + 4비트 회복 아크
    (crisis/seizure·lethargy → standing → eating → 마지막 3~4초 bottle_front.png 고정댓글 CTA)
  · 수요일은 반려조 '꼬미' gomi_parrot_proof 전·후 사진 증거 비트 포함
  · 워크플로 기본값 auto_mix에서도 story_docu 트랙이 매일 적용(리뷰 후크는 명시 시에만)
  · 랭킹/펌프 가이드 포맷은 레거시로 내리고, 보조 트랙으로만 필요 시 생성
- 엄격한 브랜드 분리 & 정책 가드 (타 브랜드/축산/B2B 무료샘플/상비약 원천 차단)
- 배포 실패 시 Discord 알림 + 엄격 종료코드(False Green 차단)
"""

import os
import sys
import json
import datetime
import math
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Tuple

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

KST = datetime.timezone(datetime.timedelta(hours=9))

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
DATA_DIR = os.path.join(FACTORY_DIR, "data")
OUTPUT_DIR = os.path.join(FACTORY_DIR, "output")
DRAFTS_DIR = os.path.join(FACTORY_DIR, "drafts")
CONFIG_DIR = os.path.join(FACTORY_DIR, "config")

sys.path.insert(0, FACTORY_DIR)

from core.content_enricher import ParvogelContentEnricher, now_kst
from core.content_compliance import find_rule_violations, load_compliance_rules
from core.store_links import LEGACY_DEAD_URL_TOKENS, assert_store_links_sane, format_store_lines, get_store_links
from core.content_formatter import ParvogelContentFormatter
from core.video_maker import ParvogelVideoMaker
from core.viral_shortform_engine import ViralShortformEngine
from core.outsource_dispatcher import OutsourceDispatcher
from core.dashboard_service import DashboardService
from core.ranking_shorts_generator import ParvogelRankingShortsGenerator
from core.pump_shorts_generator import PumpShortsGenerator
from core.queue_server import push_post_to_queue
from core.social_post_factory import ParvogelStaticPostFactory
from core.static_post_rotation import (
    FORMAT_CAROUSEL,
    FORMAT_PHOTO,
    FORMAT_REST,
    POST_TYPE_AUTO,
    STATIC_FORMATS,
    StaticPostRotation,
)
from core.image_hosting import host_images
from adapters.telegram_adapter import TelegramAdapter
from adapters.discord_adapter import DiscordAdapter
from adapters.twitter_adapter import TwitterAdapter
from adapters.youtube_adapter import YouTubeAdapter
from adapters.instagram_adapter import InstagramAdapter
from adapters.facebook_adapter import FacebookAdapter
from adapters.tiktok_adapter import TikTokAdapter
from adapters.bluesky_adapter import BlueskyAdapter
from adapters.naver_blog_adapter import NaverBlogBrowserAdapter
from adapters.file_draft_adapter import FileDraftAdapter
from adapters.threads_adapter import ThreadsAdapter
from adapters.kakao_channel_adapter import KakaoChannelAdapter


FORBIDDEN_PUBLISH_TOKENS = [
    "몬스멕타", "monsmecta", "에스앤제이", "031-321-6562", "0313216562",
    "080-881-1289", "0808811289", "로타갈", "베타콜", "송아지", "자돈",
    "엠오바이오", "무료 샘플", "무료샘플", "정식허가", "몽모릴로나이트",
    "상비약", "상비제", "?sample=petshop", "?sample=breeder",
    *LEGACY_DEAD_URL_TOKENS,
]

COMPLIANCE_RULES = load_compliance_rules()


def assert_payload_safe(payload: Any, context: str = "publish"):
    """브랜드 격리 + 준법(compliance_rules.json) + 죽은 링크 토큰을 한 번에 검사한다."""
    blob = json.dumps(payload, ensure_ascii=False)
    lowered = blob.lower()
    for tok in FORBIDDEN_PUBLISH_TOKENS:
        if tok.lower() in lowered:
            raise ValueError(f"[BRAND/POLICY GUARD VIOLATION] Forbidden token '{tok}' found in {context}!")
    hits = find_rule_violations(blob, COMPLIANCE_RULES)
    if hits:
        raise ValueError(f"[COMPLIANCE GUARD VIOLATION] {hits} found in {context}!")


def is_sample_reviews_path(path: Optional[str]) -> bool:
    """샘플/데모 리뷰 파일인지 판정한다. 라이브 발행에는 절대 쓰지 않는다."""
    name = os.path.basename(str(path or "")).lower()
    return name.startswith("sample_") or "_sample" in name or name.startswith("demo_")


def load_channel_strategy() -> Dict[str, Any]:
    """채널별 차별화 전략 설정 로드"""
    strategy_path = os.path.join(CONFIG_DIR, "channel_strategy.json")
    if os.path.exists(strategy_path):
        try:
            with open(strategy_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[WARN] Failed to load channel strategy: {e}")
    return {}


class ParvogelMarketingMaster:
    """파보겔 마케팅 공장 총괄 지휘 엔진 (GitHub Actions 단일 소스 기준)"""

    DAY_TO_INDEX = {
        "Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3,
        "Friday": 4, "Saturday": 5, "Sunday": 6,
    }
    STORY_DOCU_TRACK = "story_docu"

    @staticmethod
    def resolve_active_track(raw_track: Optional[str], active_day: str, review_days_env: str = "") -> str:
        """트랙 라우팅 — 워크플로 기본값 auto_mix에서도 스토리텔링 다큐를 주력으로 쓴다.

        - auto_mix: REVIEW_HOOK_DAYS를 명시적으로 켜지 않는 한 매일 story_docu
        - review_hook: 요청 시에만(명시 --track review_hook 또는 REVIEW_HOOK_DAYS 해당 요일)
        - real_clinical_docu / docu → story_docu 로 정규화
        """
        rt = (raw_track or "standard").strip().lower()
        if rt == "auto_mix":
            review_days = {d.strip().lower() for d in (review_days_env or "").split(",") if d.strip()}
            if active_day and active_day.lower() in review_days:
                return "review_hook"
            return ParvogelMarketingMaster.STORY_DOCU_TRACK
        if rt in ("story_docu", "real_clinical_docu", "docu", "docu_story"):
            return ParvogelMarketingMaster.STORY_DOCU_TRACK
        return rt

    @staticmethod
    def is_story_docu_track(active_track: str, narrative: Dict[str, Any]) -> bool:
        if (active_track or "").lower() == ParvogelMarketingMaster.STORY_DOCU_TRACK:
            return True
        return (
            str(narrative.get("youtube_format", "")).lower() == "real_clinical_docu"
            or str(narrative.get("reels_format", "")).lower() == "real_clinical_docu"
        )

    def __init__(self):
        self.enricher = ParvogelContentEnricher()
        self.formatter = ParvogelContentFormatter()
        self.video_maker = ParvogelVideoMaker()
        self.ranking_generator = ParvogelRankingShortsGenerator()
        self.pump_generator = PumpShortsGenerator()
        self.viral_engine = ViralShortformEngine()
        self.outsource_dispatcher = OutsourceDispatcher()
        self.dashboard_service = DashboardService()
        self.draft_adapter = FileDraftAdapter(DRAFTS_DIR)

        self.adapters = [
            TelegramAdapter(),
            DiscordAdapter(),
            TwitterAdapter(),
            BlueskyAdapter(),
            YouTubeAdapter(),
            InstagramAdapter(),
            FacebookAdapter(),
            TikTokAdapter(),
            NaverBlogBrowserAdapter(),
            ThreadsAdapter(),
            KakaoChannelAdapter()
        ]
        # 정적 포스트 트랙(카드뉴스·사진·텍스트) — 매일 릴스만 올라가던 문제를 없앤다
        self.static_factory = ParvogelStaticPostFactory()
        self.static_rotation = StaticPostRotation()

        self.ledger_path = os.path.join(DATA_DIR, "published_ledger.json")
        
        # 자동화 업그레이드: 크리에이티브 피로도 추적
        self.fatigue_tracker_path = os.path.join(DATA_DIR, "creative_fatigue.json")
        self.fatigue_data = self._load_fatigue_data()
        
        # 자동화 업그레이드: 경쟁사 모니터링
        self.competitor_data_path = os.path.join(DATA_DIR, "competitor_monitoring.json")
        self.competitor_data = self._load_competitor_data()
        
        # 자동화 업그레이드: A/B 테스트 결과 추적
        self.ab_test_path = os.path.join(DATA_DIR, "ab_test_results.json")
        self.ab_test_data = self._load_ab_test_data()

    def _load_fatigue_data(self) -> Dict[str, Any]:
        """크리에이티브 피로도 데이터 로드"""
        if os.path.exists(self.fatigue_tracker_path):
            try:
                with open(self.fatigue_tracker_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {"creatives": {}, "thresholds": {"impression_frequency": 5, "ctr_drop_pct": 30, "engagement_drop_pct": 25}}
        return {"creatives": {}, "thresholds": {"impression_frequency": 5, "ctr_drop_pct": 30, "engagement_drop_pct": 25}}

    def _save_fatigue_data(self):
        with open(self.fatigue_tracker_path, "w", encoding="utf-8") as f:
            json.dump(self.fatigue_data, f, indent=2, ensure_ascii=False)

    def _load_competitor_data(self) -> Dict[str, Any]:
        """경쟁사 모니터링 데이터 로드"""
        if os.path.exists(self.competitor_data_path):
            try:
                with open(self.competitor_data_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {"competitors": [], "last_check": None}
        return {"competitors": [], "last_check": None}

    def _save_competitor_data(self):
        with open(self.competitor_data_path, "w", encoding="utf-8") as f:
            json.dump(self.competitor_data, f, indent=2, ensure_ascii=False)

    def _load_ab_test_data(self) -> Dict[str, Any]:
        """A/B 테스트 결과 데이터 로드"""
        if os.path.exists(self.ab_test_path):
            try:
                with open(self.ab_test_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {"tests": {}, "completed": []}
        return {"tests": {}, "completed": []}

    def _save_ab_test_data(self):
        with open(self.ab_test_path, "w", encoding="utf-8") as f:
            json.dump(self.ab_test_data, f, indent=2, ensure_ascii=False)

    def check_creative_fatigue(self, creative_id: str, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """크리에이티브 피로도 체크 및 교체 권장"""
        creative = self.fatigue_data["creatives"].get(creative_id, {
            "impressions": 0,
            "clicks": 0,
            "engagements": 0,
            "first_seen": datetime.datetime.now(KST).isoformat(),
            "versions_shown": 1
        })
        
        # 메트릭 업데이트
        creative["impressions"] += metrics.get("impressions", 0)
        creative["clicks"] += metrics.get("clicks", 0)
        creative["engagements"] += metrics.get("engagements", 0)
        creative["last_updated"] = datetime.datetime.now(KST).isoformat()
        
        # 피로도 계산
        ctr = creative["clicks"] / max(creative["impressions"], 1)
        engagement_rate = creative["engagements"] / max(creative["impressions"], 1)
        
        thresholds = self.fatigue_data["thresholds"]
        fatigue_signals = []
        
        # 빈도 체크
        freq = creative["impressions"] / max(1, (datetime.datetime.now(KST) - datetime.datetime.fromisoformat(creative["first_seen"])).days)
        if freq > thresholds["impression_frequency"]:
            fatigue_signals.append(f"High frequency: {freq:.1f} impressions/day")
        
        # CTR 하락 체크 (초기 대비)
        if creative["versions_shown"] > 1:
            # 이전 버전 대비 비교 로직 필요
            pass
        
        creative["fatigue_score"] = len(fatigue_signals) * 25  # 0-100
        creative["fatigue_signals"] = fatigue_signals
        creative["recommend_refresh"] = creative["fatigue_score"] >= 50
        
        self.fatigue_data["creatives"][creative_id] = creative
        self._save_fatigue_data()
        
        return {
            "creative_id": creative_id,
            "fatigue_score": creative["fatigue_score"],
            "signals": fatigue_signals,
            "recommend_refresh": creative["recommend_refresh"],
            "ctr": ctr,
            "engagement_rate": engagement_rate
        }

    def auto_retry_failed_channels(self, failed_channels: List[str], content_data: Dict[str, Any], max_retries: int = 3) -> Dict[str, Any]:
        """실패한 채널 자동 재시도 (지수 백오프)"""
        results = {}
        for channel_name in failed_channels:
            adapter = next((a for a in self.adapters if a.name == channel_name), None)
            if not adapter:
                results[channel_name] = "ADAPTER_NOT_FOUND"
                continue
            
            for attempt in range(max_retries):
                try:
                    wait_time = (2 ** attempt) * 5  # 5s, 10s, 20s
                    if attempt > 0:
                        print(f"[RETRY] {channel_name} attempt {attempt + 1}/{max_retries} after {wait_time}s")
                        time.sleep(wait_time)
                    
                    success = adapter.publish(content_data)
                    if success:
                        results[channel_name] = f"SUCCESS_ON_RETRY_{attempt + 1}"
                        break
                    else:
                        results[channel_name] = f"FAILED_ATTEMPT_{attempt + 1}"
                except Exception as e:
                    results[channel_name] = f"ERROR_ATTEMPT_{attempt + 1}: {str(e)}"
            
            if channel_name not in results:
                results[channel_name] = "MAX_RETRIES_EXCEEDED"
        
        return results

    def run_competitor_monitoring(self) -> Dict[str, Any]:
        """경쟁사 모니터링 실행 (키워드 순위, 콘텐츠 트렌드)"""
        # 실제 구현 시: SerpAPI, Ahrefs API, 또는 수동 크롤링 활용
        # 여기서는 프레임워크만 제공
        monitoring_result = {
            "timestamp": datetime.datetime.now(KST).isoformat(),
            "keywords_checked": [
                "강아지 설사 보조사료",
                "파보장염 치료제",
                "강아지 장 건강 영양제",
                "반려동물 설사약",
                "고양이 설사 영양제"
            ],
            "competitors": [
                {
                    "name": "경쟁사 A",
                    "product": "장케어 영양제",
                    "ranking_changes": {"강아지 설사 보조사료": "+2", "파보장염 치료제": "-1"},
                    "content_trends": ["수의사 추천 강조", "임상 데이터 공개", "무료 샘플 이벤트"]
                },
                {
                    "name": "경쟁사 B",
                    "product": "프로바이오틱스",
                    "ranking_changes": {"강아지 장 건강 영양제": "+3"},
                    "content_trends": ["유산균 수 강조", "맛 기호성 마케팅", "정기구독 할인"]
                }
            ],
            "insights": [
                "경쟁사 A가 '무료 샘플' 이벤트로 신규 유입 증가 중",
                "수의사 추천 콘텐츠가 상위 노출 핵심 요소",
                "임상 데이터 공개 브랜드가 신뢰도 우위"
            ],
            "recommended_actions": [
                "파보겔도 수의사 임상 케이스 콘텐츠 강화",
                "체험단/리뷰 이벤트 검토 (단, 사료관리법 준수)",
                "차별화 포인트: '1초 펌프', '체내 흡수 0%', '전 연령 안심' 강조"
            ]
        }
        
        self.competitor_data["last_check"] = monitoring_result["timestamp"]
        self.competitor_data["history"] = self.competitor_data.get("history", []) + [monitoring_result]
        # 최근 30일만 유지
        cutoff = datetime.datetime.now(KST) - datetime.timedelta(days=30)
        self.competitor_data["history"] = [
            h for h in self.competitor_data["history"]
            if datetime.datetime.fromisoformat(h["timestamp"]) > cutoff
        ]
        self._save_competitor_data()
        
        return monitoring_result

    def run_ab_test_analysis(self) -> Dict[str, Any]:
        """A/B 테스트 결과 분석 및 승자 결정"""
        # 진행 중인 테스트 확인
        active_tests = {k: v for k, v in self.ab_test_data["tests"].items() if v.get("status") == "running"}
        completed = []
        
        for test_id, test in active_tests.items():
            # 최소 샘플 수 체크 (예: 변형당 100회 노출)
            min_samples = test.get("min_samples_per_variant", 100)
            variants_ready = all(
                v.get("impressions", 0) >= min_samples 
                for v in test["variants"].values()
            )
            
            if variants_ready:
                # 통계적 유의성 검정 (간단한 z-test)
                winner = self._determine_ab_winner(test)
                test["status"] = "completed"
                test["winner"] = winner
                test["completed_at"] = datetime.datetime.now(KST).isoformat()
                completed.append(test_id)
                
                # 승자 버전을 기본으로 승격 권장
                if winner:
                    print(f"[A/B TEST] {test_id} completed. Winner: {winner['variant']} (p-value: {winner['p_value']:.4f})")
        
        # 완료된 테스트 이동
        for test_id in completed:
            self.ab_test_data["completed"][test_id] = self.ab_test_data["tests"].pop(test_id)
        
        self._save_ab_test_data()
        
        return {
            "active_tests": len(active_tests),
            "completed_this_run": completed,
            "total_completed": len(self.ab_test_data["completed"])
        }

    def _determine_ab_winner(self, test: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """A/B 테스트 승자 결정 (단순 전환율 비교)"""
        variants = test["variants"]
        if len(variants) != 2:
            return None
        
        var_names = list(variants.keys())
        var_a, var_b = variants[var_names[0]], variants[var_names[1]]
        
        conv_a = var_a.get("conversions", 0) / max(var_a.get("impressions", 1), 1)
        conv_b = var_b.get("conversions", 0) / max(var_b.get("impressions", 1), 1)
        
        # 단순 비교 (실제로는 통계적 유의성 검정 필요)
        if abs(conv_a - conv_b) < 0.001:  # 0.1% 미만 차이는 무승부
            return None
        
        winner_name = var_names[0] if conv_a > conv_b else var_names[1]
        winner_data = var_a if conv_a > conv_b else var_b
        loser_data = var_b if conv_a > conv_b else var_a
        
        # 간단한 p-value 근사 (두 비율 z-test)
        p_a = conv_a
        p_b = conv_b
        n_a = var_a.get("impressions", 1)
        n_b = var_b.get("impressions", 1)
        p_pool = (var_a.get("conversions", 0) + var_b.get("conversions", 0)) / (n_a + n_b)
        se = math.sqrt(p_pool * (1 - p_pool) * (1/n_a + 1/n_b))
        z = abs(p_a - p_b) / max(se, 0.0001)
        p_value = 2 * (1 - 0.5 * (1 + math.erf(z / math.sqrt(2)))) if se > 0 else 1.0
        
        return {
            "variant": winner_name,
            "conversion_rate": winner_data.get("conversions", 0) / max(winner_data.get("impressions", 1), 1),
            "lift_pct": ((winner_data.get("conversions", 0) / max(winner_data.get("impressions", 1), 1)) / 
                        max(loser_data.get("conversions", 0) / max(loser_data.get("impressions", 1), 1), 0.0001) - 1) * 100,
            "p_value": p_value,
            "statistically_significant": p_value < 0.05
        }

    def start_ab_test(self, test_id: str, variants: Dict[str, Dict[str, Any]], min_samples: int = 100) -> bool:
        """새 A/B 테스트 시작"""
        if test_id in self.ab_test_data["tests"]:
            return False
        
        self.ab_test_data["tests"][test_id] = {
            "status": "running",
            "started_at": datetime.datetime.now(KST).isoformat(),
            "variants": {k: {"impressions": 0, "clicks": 0, "conversions": 0, **v} for k, v in variants.items()},
            "min_samples_per_variant": min_samples,
            "metric": "conversion_rate"
        }
        self._save_ab_test_data()
        return True

    def record_ab_test_event(self, test_id: str, variant: str, event_type: str):
        """A/B 테스트 이벤트 기록 (노출/클릭/전환)"""
        if test_id not in self.ab_test_data["tests"]:
            return
        if variant not in self.ab_test_data["tests"][test_id]["variants"]:
            return
        
        var_data = self.ab_test_data["tests"][test_id]["variants"][variant]
        if event_type == "impression":
            var_data["impressions"] = var_data.get("impressions", 0) + 1
        elif event_type == "click":
            var_data["clicks"] = var_data.get("clicks", 0) + 1
        elif event_type == "conversion":
            var_data["conversions"] = var_data.get("conversions", 0) + 1
        
        self._save_ab_test_data()

    def _load_ledger(self) -> List[Dict[str, Any]]:
        if os.path.exists(self.ledger_path):
            try:
                with open(self.ledger_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []
        return []

    def _save_ledger(self, ledger: List[Dict[str, Any]]):
        os.makedirs(os.path.dirname(self.ledger_path), exist_ok=True)
        with open(self.ledger_path, "w", encoding="utf-8") as f:
            json.dump(ledger, f, indent=2, ensure_ascii=False)

    def _remote_ledger_entry(self, date_str: str) -> Optional[Dict[str, Any]]:
        """Firestore 발행 장부에서 해당 날짜 항목을 읽는다(없으면 None)."""
        try:
            from core.publish_ledger import load_remote_entry
            return load_remote_entry(date_str)
        except Exception as exc:
            print(f"[WARN] Remote publish ledger load skipped: {exc}")
            return None

    def _save_remote_ledger_entry(self, entry: Dict[str, Any]) -> bool:
        try:
            from core.publish_ledger import save_remote_entry
            return bool(save_remote_entry(entry))
        except Exception as exc:
            print(f"[WARN] Remote publish ledger save skipped: {exc}")
            return False

    def _is_duplicate_today(self, date_str: str) -> bool:
        lock_path = os.path.join(DATA_DIR, "last_published_date.txt")
        if os.path.exists(lock_path):
            try:
                with open(lock_path, "r", encoding="utf-8") as lf:
                    if lf.read().strip() == date_str:
                        return True
            except Exception:
                pass
        ledger = self._load_ledger()
        entry = next((e for e in reversed(ledger) if e.get("date") == date_str), None)
        remote = self._remote_ledger_entry(date_str)
        if remote:
            # 로컬/원격 중 성공 채널이 더 많은 쪽을 기준으로 중복을 판정한다.
            def _success_count(e):
                return sum(1 for v in (e or {}).get("publish_results", {}).values()
                           if str(v).startswith("SUCCESS"))
            if _success_count(remote) >= _success_count(entry):
                entry = remote
        if not entry:
            return False
        pub = entry.get("publish_results", {})
        yt_ok = str(pub.get("YouTube_Shorts", "")).startswith("SUCCESS")
        core_success = sum(1 for k in ("YouTube_Shorts", "Instagram_Reels", "TikTok", "Bluesky", "Discord") if str(pub.get(k, "")).startswith("SUCCESS"))
        if yt_ok and core_success >= 3:
            return True
        return False

    def run_daily_pipeline(
        self,
        target_day: Optional[str] = None,
        force: bool = False,
        dry_run: bool = False,
        strict_youtube: bool = False,
        track: Optional[str] = None,
        reviews_file: Optional[str] = None,
        hook_pattern: str = "auto",
        publish_at: Optional[str] = None,
        post_type: str = POST_TYPE_AUTO,
    ) -> Dict[str, Any]:
        start_time = now_kst()
        self._static_rest_day = False  # 요일 로테이션이 '휴식'이면 인스타·페북은 발행하지 않는다
        assert_store_links_sane()  # channels_config.json에 죽은 상품 URL이 남아 있으면 즉시 중단
        date_str = start_time.strftime("%Y-%m-%d")
        date_tag = start_time.strftime("%Y%m%d")
        iso_week = start_time.isocalendar()[1]
        active_day = target_day or start_time.strftime("%A")
        raw_track = (track or os.getenv("MARKETING_TRACK", "standard")).strip().lower()
        review_days_env = os.getenv("REVIEW_HOOK_DAYS", "")
        active_track = self.resolve_active_track(raw_track, active_day, review_days_env)

        if not force and not target_day and not dry_run and self._is_duplicate_today(date_str):
            print(f"⏭️  Duplicate run blocked: {date_str} already completed successfully. Use --force to override.")
            return {"date": date_str, "status": "SKIP_DUPLICATE", "publish_results": {}}

        print("=" * 68)
        print(f"🏭 [PARVOGEL MARKETING FACTORY] Daily Run: {date_str} ({active_day}, W{iso_week:02d}) {'[DRY-RUN]' if dry_run else '[LIVE]'}")
        print("=" * 68)

        # 1. AI / 주차 변주 B2C 내러티브 생성
        print("\n[STEP 1/5] Generating B2C companion-pet clinical narrative...")
        narrative = self.enricher.generate_narrative(target_day)
        print(f"✓ Theme  : {narrative.get('headline')}")
        print(f"✓ Source : {narrative.get('source')}")
        print(f"✓ Format : YouTube={narrative.get('youtube_format', 'real_clinical_docu')} | Reels={narrative.get('reels_format', 'real_clinical_docu')}")

        # 2. 전 채널 포맷팅 + 브랜드/정책 가드 검증
        print("\n[STEP 2/5] Formatting content & verifying Brand/Policy Guard...")
        formatted_channels = self.formatter.format_all_channels(narrative)
        # 한 채널의 가드 위반이 전체 파이프라인을 중단시키지 않게 해당 채널만 제외한다.
        # (2026-12-24: 스레드 템플릿의 금지 표현 하나로 전 채널 발행이 멈춘 사고 재발 방지)
        blocked_channels = {}
        for ch_name, ch_payload in list(formatted_channels.items()):
            try:
                assert_payload_safe(ch_payload, context=f"channel:{ch_name}")
            except Exception as guard_exc:
                print(f"⛔ [GUARD] {ch_name} blocked at formatting stage: {guard_exc}")
                blocked_channels[ch_name] = f"BLOCKED_COMPLIANCE ({guard_exc})"
                del formatted_channels[ch_name]
        print(f"✓ Brand/Policy Guard PASSED across {len(formatted_channels)} channels"
              + (f" (blocked: {', '.join(blocked_channels)})" if blocked_channels else ""))

        # 3. 요일별·주차별 맞춤형 비중복 숏폼 렌더링
        print("\n[STEP 3/5] Rendering day-specific non-duplicate 9:16 Shorts...")
        target_video = narrative.get("video_file", "parvogel_real_clinical_28s_landing.mp4")
        yt_format = narrative.get("youtube_format", "real_clinical_docu")
        reels_format = narrative.get("reels_format", "real_clinical_docu")
        story_docu_active = self.is_story_docu_track(active_track, narrative)
        ranking_idx = narrative.get("ranking_day_index")
        if ranking_idx is None:
            ranking_idx = self.DAY_TO_INDEX.get(active_day, start_time.weekday())

        # 제목·후킹은 제품명 나열이 아닌 사건·경과 중심 훅을 그대로 사용한다
        top_title = narrative.get("docu_hook") or narrative.get("headline", "우리 집 펫 구급함 1순위 파보겔")
        docu_captions = narrative.get("docu_captions") if isinstance(narrative.get("docu_captions"), dict) else None
        if story_docu_active and docu_captions:
            bottom_sub = str(docu_captions.get("endcard") or "고정댓글에서 공식 구매처 확인")
            rendered_video = self.video_maker.generate_daily_shorts(
                video_filename=target_video,
                top_title=top_title,
                bottom_sub=bottom_sub,
                date_tag=date_tag,
                iso_week=iso_week,
                docu_format=True,
                day_name=active_day,
                docu_captions=docu_captions,
                docu_badge=narrative.get("docu_badge"),
            )
        elif story_docu_active:
            rendered_video = self.video_maker.generate_daily_shorts(
                video_filename=target_video,
                top_title=top_title,
                bottom_sub="주사기 없이 1초 펌프 급여 | 응급 상비겔 파보겔",
                date_tag=date_tag,
                iso_week=iso_week,
                docu_format=True,
                day_name=active_day,
                docu_badge=narrative.get("docu_badge"),
            )
        else:
            rendered_video = self.video_maker.generate_daily_shorts(
                video_filename=target_video,
                top_title=top_title,
                bottom_sub="주사기 없이 1초 펌프 급여 | 응급 상비겔 파보겔",
                date_tag=date_tag,
                iso_week=iso_week,
            )
        if rendered_video:
            print(f"✓ Rendered primary/daily video : {os.path.basename(rendered_video)}")
        else:
            print("! Primary video rendering returned None.")

        need_ranking = (yt_format == "ranking" or reels_format == "ranking")
        rendered_ranking = None
        if need_ranking:
            try:
                rendered_ranking = self.ranking_generator.generate_daily_ranking_shorts(
                    day_index=ranking_idx,
                    date_tag=date_tag,
                    iso_week=iso_week,
                )
                if rendered_ranking:
                    print(f"✓ Rendered ranking shorts      : {os.path.basename(rendered_ranking)}")
            except Exception as e:
                print(f"! Ranking shorts generation notice: {e}")

        need_pump = (yt_format == "pump_guide" or reels_format == "pump_guide")
        rendered_pump = None
        if need_pump:
            try:
                rendered_pump = self.pump_generator.generate_daily_pump_shorts(date_tag=date_tag)
                if rendered_pump:
                    print(f"✓ Rendered clinical pump shorts: {os.path.basename(rendered_pump)}")
            except Exception as e:
                print(f"! Clinical pump shorts generation notice: {e}")

        # 3-2. 리뷰 공감형 후킹 트랙 (`--track review_hook`) 및 Higgsfield 720p B-roll 통합 렌더링
        rendered_review = None
        review_master: Optional[Dict[str, Any]] = None
        if active_track == "review_hook":
            try:
                from core.review_shorts_generator import ReviewShortsGenerator
                from core.shortform_renderer import ShortformAutoRenderer

                rev_src = reviews_file
                if not rev_src:
                    for cand_name in ("parvogel_reviews.csv", "parvogel_reviews.json"):
                        cand_path = os.path.join(DATA_DIR, cand_name)
                        if os.path.exists(cand_path):
                            rev_src = cand_path
                            break
                if rev_src and is_sample_reviews_path(rev_src) and not dry_run:
                    raise ValueError(
                        "Sample/demo reviews must not be published live. "
                        "Provide real reviews with source/consent, or run --dry-run."
                    )
                if not rev_src and not dry_run:
                    raise ValueError(
                        "review_hook live run requires a real reviews file "
                        "(parvogel_reviews.csv/json or --reviews-file)."
                    )
                rev_gen = ReviewShortsGenerator()
                review_master = rev_gen.generate_master_json(
                    product_name="ParvoGel",
                    reviews_source=rev_src,
                    hook_pattern=hook_pattern or "auto",
                    date_str=date_str,
                )
                assert_payload_safe(review_master, context="track:review_hook")
                os.makedirs(OUTPUT_DIR, exist_ok=True)
                rev_json_path = os.path.join(OUTPUT_DIR, f"review_master_{date_tag}.json")
                with open(rev_json_path, "w", encoding="utf-8") as rf:
                    json.dump(review_master, rf, ensure_ascii=False, indent=2)
                rendered_review = ShortformAutoRenderer().render_shortform_video(review_master)
                if rendered_review:
                    print(f"✓ Rendered review_hook shorts : {os.path.basename(rendered_review)}")
            except Exception as e:
                print(f"! review_hook shorts notice: {e}")

        # 채널별 최적 영상 라우팅 테이블 구성 (교차 중복 최소화)
        def _select_video(adapter_name: str) -> Optional[str]:
            if active_track == "review_hook" and rendered_review and adapter_name in ("YouTube_Shorts", "Instagram_Reels"):
                return rendered_review
            if adapter_name == "YouTube_Shorts":
                if yt_format == "ranking" and rendered_ranking:
                    return rendered_ranking
                if yt_format == "pump_guide" and rendered_pump:
                    return rendered_pump
                return rendered_video or rendered_ranking or rendered_pump
            if adapter_name == "Instagram_Reels":
                if reels_format == "pump_guide" and rendered_pump:
                    return rendered_pump
                if reels_format == "ranking" and rendered_ranking:
                    return rendered_ranking
                return rendered_video or rendered_pump or rendered_ranking
            if adapter_name == "TikTok":
                # TikTok은 YouTube와 가급적 다른 포맷을 우선 배정해 플랫폼 간 다양성 확보
                yt_vid = _select_video("YouTube_Shorts")
                for cand in (rendered_video, rendered_pump, rendered_ranking):
                    if cand and cand != yt_vid:
                        return cand
                return yt_vid
            return rendered_video or rendered_ranking or rendered_pump

        # 3-3. 정적 포스트 트랙 — 요일 로테이션(카드뉴스·사진·텍스트)으로 포맷을 섞는다
        static_plan: Optional[Dict[str, Any]] = None
        static_package: Optional[Dict[str, Any]] = None
        static_hosting: Dict[str, Any] = {}
        static_note = ""
        try:
            static_plan, static_package, static_hosting, static_note = self._prepare_static_post(
                active_day=active_day,
                narrative=narrative,
                date_tag=date_tag,
                dry_run=dry_run,
                post_type=post_type,
            )
            if static_package:
                print(f"✓ Static post           : {static_plan['format']} / {static_plan['creative_id']} "
                      f"(cards={len(static_package['images'])}, host={static_hosting.get('provider', 'n/a')})")
            else:
                print(f"· Static post           : {static_note or 'none'}")
        except Exception as e:
            static_note = f"STATIC_TRACK_ERROR: {e}"
            print(f"! Static post track notice: {e}")

        # 4. 멀티스레드 병렬 배포 및 아카이브 저장
        print("\n[STEP 4/5] Publishing and archiving content...")
        results: Dict[str, str] = dict(blocked_channels)
        live_urls: Dict[str, Any] = {}

        ledger = self._load_ledger()
        prev_entry = next((e for e in reversed(ledger) if e.get("date") == date_str), None)
        prev_success = set()
        if not force:
            for source_entry in (prev_entry, self._remote_ledger_entry(date_str)):
                if not source_entry:
                    continue
                for ch, st in source_entry.get("publish_results", {}).items():
                    if st == "SUCCESS" or (isinstance(st, str) and st.startswith("SUCCESS")):
                        prev_success.add(ch)

        if dry_run:
            for adapter in self.adapters:
                ch_cfg = self.formatter.config.get("channels", {}).get(adapter.name, {})
                enabled = ch_cfg.get("enabled", True)
                publish_mode = ch_cfg.get("publish_mode", "auto")
                vid = _select_video(adapter.name)
                cfg_ok = adapter.validate_config()
                if adapter.name in blocked_channels:
                    continue  # 포맷 단계 가드 차단 상태 유지
                elif not enabled or publish_mode == "off":
                    results[adapter.name] = "DISABLED"
                elif active_day not in ch_cfg.get("publish_days", [active_day]):
                    results[adapter.name] = "SKIPPED_SCHEDULE"
                elif publish_mode != "auto":
                    results[adapter.name] = "DRY_RUN_DRAFT_ONLY"
                elif getattr(self, "_static_rest_day", False) and adapter.name in ("Instagram_Reels", "Facebook_Page"):
                    results[adapter.name] = "SKIPPED_REST_DAY (요일 로테이션: 휴식)"
                elif static_package and adapter.name in ("Instagram_Reels", "Facebook_Page"):
                    results[adapter.name] = (
                        f"DRY_RUN_READY (static {static_plan['format']}/{static_plan['creative_id']}, "
                        f"cards={len(static_package['images'])}, hosting=skipped)"
                    )
                else:
                    results[adapter.name] = f"DRY_RUN_READY (cfg={cfg_ok}, video={os.path.basename(vid) if vid else 'none'})"
        else:
            with ThreadPoolExecutor(max_workers=3) as executor:
                future_to_adapter = {}
                for adapter in self.adapters:
                    ch_key = adapter.name
                    ch_cfg = self.formatter.config.get("channels", {}).get(ch_key, {})
                    enabled = ch_cfg.get("enabled", True)
                    publish_mode = ch_cfg.get("publish_mode", "auto")

                    if adapter.name in blocked_channels:
                        continue  # 포맷 단계 가드 차단 상태 유지
                    if not enabled or publish_mode == "off":
                        results[adapter.name] = "DISABLED"
                        continue

                    if active_day not in ch_cfg.get("publish_days", [active_day]):
                        results[adapter.name] = "SKIPPED_SCHEDULE"
                        continue

                    if publish_mode != "auto":
                        results[adapter.name] = "SKIPPED_DRAFT_ONLY"
                        continue

                    if getattr(self, "_static_rest_day", False) and adapter.name in ("Instagram_Reels", "Facebook_Page"):
                        print(f"🛌 [REST] {adapter.name}: 요일 로테이션상 휴식일이라 인스타·페북은 발행하지 않습니다.")
                        results[adapter.name] = "SKIPPED_REST_DAY (요일 로테이션: 휴식)"
                        continue

                    if adapter.name in prev_success:
                        print(f"⏩ [SKIP] {adapter.name} already successfully published today.")
                        results[adapter.name] = "SUCCESS (PREVIOUS)"
                        continue

                    if adapter.validate_config() and not (adapter.name == "Naver_Blog" and os.getenv("GITHUB_ACTIONS") == "true"):
                        data = formatted_channels.get(ch_key, {}).copy()
                        chosen_video = _select_video(adapter.name)
                        if chosen_video:
                            data["video_path"] = chosen_video
                        data["campaign_id"] = f"PARVOGEL_{active_day.upper()}_W{iso_week:02d}_{date_tag}"
                        if adapter.name == "YouTube_Shorts":
                            if review_master:
                                data["title"] = review_master.get("title", data.get("title", ""))
                                data["description"] = review_master.get("caption", data.get("description", ""))
                                data["pinned_comment"] = review_master.get("pinned_comment", "")
                            else:
                                store_lines = "\n".join(format_store_lines(include_site=False))
                                data.setdefault(
                                    "pinned_comment",
                                    "파보겔 공식 정품 안내\n"
                                    f"▶ 공식 홈페이지: {get_store_links()['site']} ((주)한국아그로 02-6949-5708)\n"
                                    f"{store_lines}",
                                )
                            sched_at = publish_at or os.getenv("YOUTUBE_PUBLISH_AT", "").strip()
                            if sched_at:
                                data["publish_at"] = sched_at
                        static_skip = self._apply_static_payload(adapter.name, data, static_package)
                        if static_skip:
                            results[adapter.name] = static_skip
                            continue
                        try:
                            assert_payload_safe(data, context=f"live:{adapter.name}")
                        except Exception as guard_exc:
                            # 한 채널의 가드 위반이 전체 실행/장부를 날리지 않게 채널만 차단한다.
                            print(f"⛔ [GUARD] {adapter.name} blocked: {guard_exc}")
                            results[adapter.name] = f"BLOCKED_COMPLIANCE ({guard_exc})"
                            continue
                        future = executor.submit(adapter.publish, data)
                        future_to_adapter[future] = adapter
                    elif getattr(adapter, "blocked_reason", None):
                        # 브랜드 격리 가드(예: 퀀트랩 개인 블루스카이 계정)로 발행이 차단됨
                        results[adapter.name] = f"BLOCKED_BRAND_ISOLATION ({adapter.blocked_reason})"
                    elif adapter.name in ("Naver_Blog", "Threads"):
                        ch_data = formatted_channels.get(ch_key, {})
                        if ch_data:
                            queued = push_post_to_queue(
                                title=ch_data.get("title", narrative.get("headline", "파보겔 임상 스토리")),
                                body=ch_data.get("body", ch_data.get("main_post", "")),
                                links=ch_data.get("links", {}),
                                target_brand="KOREA_AGRO",
                                product_id="PARVOGEL_D2C",
                                channel=adapter.name
                            )
                            sync_tag = "QUEUED_HYBRID" if queued.get("firestore_synced") else "QUEUED_LOCAL_ONLY"
                            results[adapter.name] = f"{sync_tag} ({queued['id']})"
                        else:
                            results[adapter.name] = "QUEUED_HYBRID"
                    else:
                        results[adapter.name] = "SKIPPED_NO_KEY"

                for future in as_completed(future_to_adapter):
                    adapter = future_to_adapter[future]
                    ad_name = adapter.name
                    try:
                        success = future.result()
                        if success:
                            meta = getattr(adapter, "last_result", None) or {}
                            if meta.get("url"):
                                live_urls[ad_name] = meta["url"]
                            elif meta.get("id"):
                                live_urls[ad_name] = meta["id"]
                            elif meta.get("uri"):
                                live_urls[ad_name] = meta["uri"]
                            suffix = f" ({live_urls[ad_name]})" if ad_name in live_urls else ""
                            if meta.get("status") == "INBOX_DRAFT":
                                results[ad_name] = f"INBOX_DRAFT{suffix}"
                            else:
                                results[ad_name] = f"SUCCESS{suffix}"
                        elif ad_name in ("Naver_Blog", "Threads"):
                            ch_data = formatted_channels.get(ad_name, {})
                            queued = push_post_to_queue(
                                title=ch_data.get("title", narrative.get("headline", "파보겔 임상 스토리")),
                                body=ch_data.get("body", ch_data.get("main_post", "")),
                                links=ch_data.get("links", {}),
                                target_brand="KOREA_AGRO",
                                product_id="PARVOGEL_D2C",
                                channel=ad_name
                            )
                            sync_tag = "QUEUED_HYBRID_FALLBACK" if queued.get("firestore_synced") else "QUEUED_LOCAL_ONLY_FALLBACK"
                            results[ad_name] = f"{sync_tag} ({queued['id']})"
                        else:
                            results[ad_name] = "FAILED"
                    except Exception as e:
                        results[ad_name] = f"ERROR: {e}"

        # 4-2. 원고 drafts/ 보관
        draft_files: Dict[str, str] = {}
        for ch_name, ch_content in formatted_channels.items():
            draft_path = self.draft_adapter.publish_draft(ch_name, ch_content, date_str)
            draft_basename = os.path.basename(draft_path)
            draft_files[ch_name] = f"marketing_factory/drafts/{draft_basename}"
            ch_cfg = self.formatter.config.get("channels", {}).get(ch_name, {})
            if ch_cfg.get("publish_mode") == "draft_only" or ch_name not in results:
                results[ch_name] = f"ARCHIVED_DRAFT: {draft_basename}"
            if ch_name == "Naver_Blog":
                print(
                    f"📝 [NAVER DRAFT READY] Compliance PASSED -> {draft_files[ch_name]} "
                    "(화·금 버드 임시저장 루틴 전달용)"
                )

        # 5. 배포 장부 업데이트 (상대경로 사용, 리눅스/윈도우 호환)
        rel_rendered = None
        if rendered_video:
            try:
                rel_rendered = os.path.relpath(rendered_video, FACTORY_DIR).replace(os.sep, "/")
            except Exception:
                rel_rendered = os.path.basename(rendered_video)

        yt_selected = _select_video("YouTube_Shorts")
        ledger_entry = {
            "timestamp": start_time.isoformat(),
            "date": date_str,
            "day": active_day,
            "iso_week": iso_week,
            "mode": "DRY_RUN" if dry_run else "LIVE",
            "active_track": active_track,
            "story_docu": story_docu_active,
            "docu_hook": narrative.get("docu_hook"),
            "theme": narrative.get("headline"),
            "video_file": target_video,
            "youtube_video_used": os.path.basename(yt_selected) if yt_selected else None,
            "rendered_video": rel_rendered or rendered_video,
            "rendered_ranking_video": os.path.basename(rendered_ranking) if rendered_ranking else None,
            "rendered_pump_video": os.path.basename(rendered_pump) if rendered_pump else None,
            "live_urls": live_urls,
            "naver_draft_file": draft_files.get("Naver_Blog"),
            "static_post": self._static_ledger_entry(static_plan, static_package, static_hosting, static_note),
            "publish_results": results,
        }
        if not dry_run:
            ledger = self._load_ledger()
            ledger.append(ledger_entry)
            self._save_ledger(ledger)
            self._save_remote_ledger_entry(ledger_entry)
            _yt_ok = str(results.get("YouTube_Shorts", "")).startswith("SUCCESS")
            _core_ok = sum(
                1 for k in ("YouTube_Shorts", "Instagram_Reels", "TikTok", "Bluesky", "Discord")
                if str(results.get(k, "")).startswith("SUCCESS")
            )
            if _yt_ok and _core_ok >= 3:
                try:
                    with open(os.path.join(DATA_DIR, "last_published_date.txt"), "w", encoding="utf-8") as lf:
                        lf.write(date_str)
                except Exception:
                    pass

        # 5-2. 정적 포스트 이력 기록(21일 중복 방지 가드의 근거) — 실제로 한 채널이라도 나갔을 때만
        if static_plan and static_package and not dry_run:
            published_channels = {
                ch: st for ch, st in results.items()
                if ch in ("Instagram_Reels", "Facebook_Page") and str(st).startswith("SUCCESS")
            }
            if published_channels:
                try:
                    self.static_rotation.record(
                        static_plan,
                        caption=static_package.get("caption", ""),
                        image_hashes=static_package.get("image_hashes") or [],
                        channels=published_channels,
                    )
                    print(f"✓ Static post history recorded: {static_plan['rotation_key']} ({len(published_channels)} channels)")
                except Exception as e:
                    print(f"! Static post history notice: {e}")

        # 6. 실패 알림 — Discord 웹훅 브로드캐스트
        failed = {k: v for k, v in results.items() if v in ("FAILED", "SKIPPED_NO_KEY") or str(v).startswith("ERROR") or str(v).startswith("FAILED")}
        if failed and not dry_run:
            try:
                import requests
                wh = os.getenv("DISCORD_WEBHOOK_URL")
                if wh:
                    fail_lines = "\n".join(f"• {k}: {v}" for k, v in failed.items())
                    requests.post(wh, json={"content": f"⚠️ ParvoGel Factory {date_str} ({active_day}) 일부 실패\n{fail_lines[:1500]}"}, timeout=5)
            except Exception:
                pass

        # 7. 퍼널 대시보드 업데이트
        print("\n[STEP 5/5] Updating Analytics Dashboard...")
        try:
            dash_path = self.dashboard_service.build_html_dashboard()
            print(f"✓ Updated Funnel Dashboard: {os.path.basename(dash_path)}")
        except Exception as e:
            print(f"! Dashboard update warning: {e}")

        duration = (now_kst() - start_time).total_seconds()
        print("\n" + "=" * 68)
        print(f"🎉 [FACTORY RUN COMPLETE] Elapsed: {duration:.2f}s")
        for ch, status in results.items():
            print(f"  • {ch:16}: {status}")
        if live_urls:
            print("🔗 Live URLs:")
            for ch, u in live_urls.items():
                print(f"  • {ch:16}: {u}")
        print(f"📁 Drafts archived in: {DRAFTS_DIR}")
        print("=" * 68)

        # False Green 원천 차단: 라이브 모드에서 핵심 채널(YouTube_Shorts)이 실패하면 비정상 종료 코드 반환
        yt_status = str(results.get("YouTube_Shorts", ""))
        if not dry_run and strict_youtube and (yt_status == "FAILED" or yt_status.startswith("ERROR") or yt_status == "SKIPPED_NO_KEY"):
            print(f"❌ [STRICT FAIL] Primary channel YouTube_Shorts did not succeed: {yt_status}")
            sys.exit(1)

        # 핵심 영상 채널 중 실행 대상(휴식일/비활성 제외)의 최소 2개(대상 < 2이면 전원) 성공해야 녹색 종료.
        # TikTok INBOX_DRAFT(정상 드래프트 업로드)도 성공으로 간주한다.
        if not dry_run and os.getenv("GITHUB_ACTIONS") == "true":
            core_video = ("YouTube_Shorts", "Instagram_Reels", "TikTok", "Facebook_Page")
            skip_prefixes = ("SKIPPED_REST_DAY", "SKIPPED_SCHEDULE", "DISABLED", "SKIPPED_DRAFT_ONLY")
            eligible_core = [k for k in core_video if not str(results.get(k, "")).startswith(skip_prefixes)]
            ok_prefixes = ("SUCCESS", "INBOX_DRAFT")
            core_ok = sum(1 for k in eligible_core if str(results.get(k, "")).startswith(ok_prefixes))
            required_ok = min(2, len(eligible_core))
            if required_ok > 0 and core_ok < required_ok:
                print(
                    f"❌ [STRICT FAIL] Core video channels succeeded: {core_ok}/{len(eligible_core)} "
                    f"(required={required_ok}) { {k: results.get(k) for k in core_video} }"
                )
                sys.exit(1)

        return ledger_entry

    # ── 정적 포스트 트랙 ────────────────────────────────────────────────
    @staticmethod
    def _static_track_disabled() -> bool:
        return os.getenv("MARKETING_STATIC_TRACK", "on").strip().lower() in ("0", "off", "false", "no")

    def _prepare_static_post(
        self,
        active_day: str,
        narrative: Dict[str, Any],
        date_tag: str,
        dry_run: bool,
        post_type: str = POST_TYPE_AUTO,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]], Dict[str, Any], str]:
        """오늘의 정적 포스트(카드뉴스·사진·텍스트)를 만들고 이미지 공개 URL까지 확보한다.

        반환: (plan, package, hosting_report, note)
        - 요일 로테이션이 reel/rest면 plan=None (영상 트랙만 돈다)
        - 21일 중복 가드(조합·캡션 유사도·이미지 해시)에서 떨어진 후보는 다음 후보로 넘어간다
        """
        if self._static_track_disabled():
            return None, None, {}, "DISABLED (MARKETING_STATIC_TRACK=off)"

        decision = self.static_rotation.format_for_day(active_day, post_type)
        self._static_rest_day = str(decision["format"]) == FORMAT_REST
        if decision["format"] not in STATIC_FORMATS:
            return None, None, {}, f"FORMAT_{str(decision['format']).upper()}"

        theme_id = str(narrative.get("theme_id") or "")
        candidates = self.static_rotation.ordered_candidates(active_day, theme_id=theme_id, post_type=post_type)
        if not candidates:
            return None, None, {}, "NO_CANDIDATE"

        out_dir = os.path.join(FACTORY_DIR, "output", "social_cards", date_tag)
        plan: Optional[Dict[str, Any]] = None
        package: Optional[Dict[str, Any]] = None
        rejected: List[str] = []
        for candidate in candidates[:6]:
            try:
                built = self.static_factory.build_package(candidate, narrative, out_dir)
            except Exception as e:
                rejected.append(f"{candidate['rotation_key']} render_failed:{e}")
                continue
            caption_issue = self.static_rotation.caption_conflict(built["caption"], candidate)
            if caption_issue:
                rejected.append(f"{candidate['rotation_key']} {caption_issue}")
                continue
            image_issue = self.static_rotation.image_conflict(built.get("image_hashes") or [], candidate)
            if image_issue:
                rejected.append(f"{candidate['rotation_key']} {image_issue}")
                continue
            plan, package = candidate, built
            break

        if plan is None or package is None:
            return None, None, {}, "NO_CANDIDATE (" + "; ".join(rejected[:2]) + ")"

        hosting: Dict[str, Any] = {"provider": "none", "attempts": [], "urls": {}, "needs": []}
        if dry_run:
            hosting = {
                "provider": "skipped",
                "attempts": [{"provider": "none", "status": "dry_run", "detail": "dry-run에서는 이미지 호스팅 생략"}],
                "urls": {},
                "needs": [],
            }
            package["image_urls"] = []
        else:
            try:
                report = host_images(package.get("images") or [], date_tag=date_tag)
                hosting = report.as_dict()
                package["image_urls"] = [hosting["urls"][p] for p in package.get("images") or [] if hosting["urls"].get(p)]
            except Exception as e:
                hosting = {"provider": "none", "attempts": [{"provider": "none", "status": "failed", "detail": str(e)[:160]}], "urls": {}, "needs": [str(e)[:160]]}
                package["image_urls"] = []

        if not dry_run and not package.get("image_urls"):
            note = "IMAGE_HOSTING_UNAVAILABLE"
        else:
            note = ""
        return plan, package, hosting, note

    def _apply_static_payload(
        self,
        adapter_name: str,
        data: Dict[str, Any],
        package: Optional[Dict[str, Any]],
    ) -> str:
        """인스타·페이스북 payload를 정적 포스트로 바꾼다. 발행 불가면 상태 문자열을 돌려준다."""
        if not package:
            return ""
        fmt = str(package.get("format") or "").lower()
        image_urls = [u for u in (package.get("image_urls") or []) if u]

        if adapter_name == "Instagram_Reels":
            if fmt not in (FORMAT_CAROUSEL, FORMAT_PHOTO):
                return ""
            if fmt == FORMAT_CAROUSEL and len(image_urls) < 2:
                return "FAILED_NO_PUBLIC_IMAGE_URL (carousel은 공개 URL 2장 이상 필요 — 이미지 호스팅 확인)"
            if fmt == FORMAT_PHOTO and not image_urls:
                return "FAILED_NO_PUBLIC_IMAGE_URL (IMAGE는 공개 URL 필수 — 이미지 호스팅 확인)"
            data.pop("video_path", None)
            data.pop("video_url", None)
            data["media_type"] = "CAROUSEL" if len(image_urls) >= 2 else "IMAGE"
            data["image_urls"] = image_urls
            data["caption"] = package.get("caption", "")
            data["first_comment"] = package.get("first_comment", "")
            data["static_format"] = fmt
            return ""

        if adapter_name == "Facebook_Page":
            data.pop("video_path", None)
            if fmt == "text":
                data["media_type"] = "TEXT"
                data["caption"] = package.get("body", "")
            else:
                images = [p for p in (package.get("images") or []) if p]
                data["media_type"] = "PHOTOS" if len(images) > 1 else "PHOTO"
                data["images"] = images
                if image_urls:
                    data["image_urls"] = image_urls
                data["caption"] = package.get("caption", "")
            data["first_comment"] = package.get("first_comment", "")
            data["static_format"] = fmt
            return ""

        return ""

    @staticmethod
    def _static_ledger_entry(
        plan: Optional[Dict[str, Any]],
        package: Optional[Dict[str, Any]],
        hosting: Dict[str, Any],
        note: str = "",
    ) -> Optional[Dict[str, Any]]:
        if not plan or not package:
            return {"skipped": True, "note": note or "no_static_post"}
        return {
            "format": plan.get("format"),
            "theme_id": plan.get("theme_id"),
            "creative_id": plan.get("creative_id"),
            "rotation_key": plan.get("rotation_key"),
            "hero_image": plan.get("hero_image"),
            "cards": len(package.get("images") or []),
            "image_files": [os.path.basename(p) for p in package.get("images") or []],
            "image_urls": package.get("image_urls") or [],
            "hosting_provider": hosting.get("provider"),
            "hosting_needs": hosting.get("needs") or [],
            "note": note or None,
        }

    def generate_viral_shortform_campaign(self, reference_stt: str, source_url: Optional[str] = None) -> Dict[str, Any]:
        """바이럴 숏폼 역설계 및 3종 숏폼 대본/어셈블러 패키지 생성"""
        print("\n" + "=" * 65)
        print("🎯 [VIRAL SHORTFORM ENGINE] Reverse Engineering & Generating 3-Track Scripts")
        print("=" * 65)
        pkg = self.viral_engine.generate_full_package(reference_stt, source_url)
        pkg_file = os.path.join(OUTPUT_DIR, f"viral_campaign_{now_kst().strftime('%Y%m%d_%H%M%S')}.json")
        with open(pkg_file, "w", encoding="utf-8") as f:
            json.dump(pkg, f, indent=2, ensure_ascii=False)
        print(f"✓ Saved campaign package: {pkg_file}")
        return pkg


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="ParvoGel Multi-Channel Marketing Master")
    parser.add_argument("target_day", nargs="?", default=None, help="Optional day name override (e.g. Monday)")
    parser.add_argument("--force", "-f", action="store_true", help="Override duplicate today guard")
    parser.add_argument("--dry-run", action="store_true", help="Run without live external API posts")
    parser.add_argument("--strict-youtube", action="store_true", help="Exit 1 if YouTube Shorts publish fails")
    parser.add_argument("--track", default=None, help="Pipeline track: auto_mix | story_docu | review_hook | standard (auto_mix=매일 리얼 임상 스토리텔링 다큐 주력)")
    parser.add_argument("--reviews-file", default=None, help="Reviews file path (.json/.csv/.txt) for review_hook track")
    parser.add_argument("--hook-pattern", default="auto", help="auto | empathy_question | review_metric | contrast_crisis")
    parser.add_argument("--publish-at", default=None, help="Optional ISO-8601 publishAt schedule for YouTube Shorts")
    parser.add_argument("--post-type", default=os.getenv("MARKETING_POST_TYPE", "auto"),
                        choices=["auto", "reel", "static"],
                        help="Instagram/Facebook 포맷: auto=요일 로테이션 | reel=영상만 | static=정적 포스트 강제")

    cli_args, _ = parser.parse_known_args()
    strict_yt_flag = cli_args.strict_youtube or (os.getenv("GITHUB_ACTIONS") == "true")

    master = ParvogelMarketingMaster()
    master.run_daily_pipeline(
        target_day=cli_args.target_day,
        force=cli_args.force,
        dry_run=cli_args.dry_run,
        strict_youtube=strict_yt_flag,
        track=cli_args.track,
        reviews_file=cli_args.reviews_file,
        hook_pattern=cli_args.hook_pattern,
        publish_at=cli_args.publish_at,
        post_type=cli_args.post_type,
    )
