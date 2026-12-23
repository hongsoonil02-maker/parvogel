#!/usr/bin/env python3
"""
Content Enricher — 파보겔(Parvogel) 순수 B2C 반려동물 마케팅 내러티브 AI 엔진
- KST(Asia/Seoul) 기준 요일별 7대 반려동물 B2C 테마 자동 회전 + ISO 주차별 훅 변주
- OpenAI / Gemini API 및 주차별 변주 템플릿 3단 폴백 탑재
- 엄격한 브랜드 분리(타 브랜드/축산/B2B 무료샘플 원천 차단) 및 '응급 상비겔' 용어 통일
"""

import os
import sys
import json
import datetime
from typing import Dict, Any, Optional

# UTF-8 출력 보장
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

KST = datetime.timezone(datetime.timedelta(hours=9))

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
FACTORY_DIR = os.path.dirname(CURRENT_DIR)
DATA_DIR = os.path.join(FACTORY_DIR, "data")
CONFIG_DIR = os.path.join(FACTORY_DIR, "config")

if FACTORY_DIR not in sys.path:
    sys.path.insert(0, FACTORY_DIR)

try:
    from .content_compliance import (
        assert_rules_compliant,
        load_compliance_rules,
        sanitize_with_rules,
    )
except (ImportError, ValueError):  # `core.*` 경로로 임포트되는 경우
    from content_compliance import (
        assert_rules_compliant,
        load_compliance_rules,
        sanitize_with_rules,
    )


def now_kst() -> datetime.datetime:
    return datetime.datetime.now(KST)


def load_all_envs():
    from dotenv import load_dotenv
    local_env = os.path.join(FACTORY_DIR, ".env")
    if os.path.exists(local_env):
        load_dotenv(local_env)


load_all_envs()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
OPENAI_MAX_DAILY_COST_USD = float(os.getenv("OPENAI_MAX_DAILY_COST", "2.0"))
DAILY_COST_TRACK = os.path.join(DATA_DIR, "daily_cost.json")


class ParvogelContentEnricher:
    """파보겔 순수 B2C 반려동물 마케팅 내러티브 지능형 생성기"""

    # 준법 규칙 파일에 없는 생성기 전용 추가 치환 (규칙 파일이 단일 소스이며, 여기는 보조분만)
    ENRICHER_REPLACEMENTS = {
        "완치 보장": "회복에 도움을 줄 수 있음",
        "100% 치료": "증상 완화에 도움",
    }
    FORBIDDEN_BRAND_TOKENS = [
        "몬스멕타", "monsmecta", "에스앤제이", "031-321-6562", "0313216562",
        "080-881-1289", "0808811289", "로타갈", "베타콜", "송아지", "자돈",
        "엠오바이오", "무료 샘플", "무료샘플", "펫샵", "브리더",
    ]
    # 리얼 임상 스토리텔링 다큐(real_clinical_docu) 주력 포맷
    DOCU_FORMAT = "real_clinical_docu"
    DOCU_ARC = ["crisis", "standing", "eating", "endcard"]

    WEEKLY_ANGLES = [
        "구체적 시간 + 위기 상황에서 회복 결과까지 이어지는 시간 경과 관찰 관점",
        "쓰러진 순간부터 다시 서고 밥을 먹기까지 4비트 회복 아크 관점",
        "진료실 현장의 시간별 변화를 그대로 따라가는 사건·경과 중심 관점",
        "보호자가 겪은 그 밤과 다음 날 아침의 변화를 담은 관찰 기록 관점",
    ]
    WEEKLY_HOOK_PREFIXES = [
        "[새벽 응급 기록]",
        "[48시간 관찰일지]",
        "[진료실 회복 기록]",
        "[보호자 관찰 노트]",
    ]

    # daily_calendar.json에 docu 필드가 비어 있어도 요일별 사건·경과 훅이 비지 않게 하는 폴백
    DOCU_FALLBACKS = {
        "dog_emergency_2040": {
            "hook": "밤 11시, 갑자기 쓰러져 실려온 아기 푸들의 2일 변화",
            "badge": "밤 11시 · 갑자기 쓰러져 실려온 아기 푸들",
            "captions": {
                "crisis": "밤 11시, 온몸이 축 늘어져 실려왔습니다",
                "standing": "Day 1, 네 발로 다시 서서 걸었습니다",
                "eating": "Day 2, 밥그릇을 스스로 비웠습니다",
                "endcard": "고정댓글에서 공식 구매처 확인",
            },
        },
        "cat_stress_free_2040": {
            "hook": "새벽 2시, 물도 못 마시고 토하던 고양이의 48시간",
            "badge": "새벽 2시 · 물도 못 마시고 토하던 고양이",
            "captions": {
                "crisis": "새벽 2시, 물도 못 마시고 토해냈습니다",
                "standing": "Day 1, 구토가 멎고 고개를 들었습니다",
                "eating": "Day 2, 사료를 스스로 먹기 시작했습니다",
                "endcard": "고정댓글에서 공식 구매처 확인",
            },
        },
        "bird_parrot_special": {
            "hook": "새벽 5시, 바닥이 흥건하던 앵무새 꼬미의 24시간",
            "badge": "새벽 5시 · 바닥이 흥건하던 앵무새 꼬미",
            "captions": {
                "crisis": "새벽 5시, 바닥이 흥건한 물변이었습니다",
                "standing": "12시간 뒤, 변 형태가 잡히기 시작했습니다",
                "eating": "24시간 뒤, 정상 변과 요산이 분리됐습니다",
                "endcard": "고정댓글에서 공식 구매처 확인",
            },
        },
        "poodle_7day_miracle": {
            "hook": "저녁 6시 50분, 안락사를 권고받던 55일령 아기 푸들의 7일",
            "badge": "저녁 6시 50분 · 안락사를 권고받던 55일령 아기 푸들",
            "captions": {
                "crisis": "저녁 6시 50분, 0.6kg 아기가 발작으로 실려왔습니다",
                "standing": "Day 3, 네 발로 꼿꼿이 일어섰습니다",
                "eating": "Day 4, 밥그릇을 폭풍처럼 비웠습니다",
                "endcard": "고정댓글에서 공식 구매처 확인",
            },
        },
        "pump_zero_stress_2040": {
            "hook": "밤 12시, 쓴 약에 거품 물던 아이가 입가에 1초 톡 뒤 3일",
            "badge": "밤 12시 · 쓴 약에 거품 물던 아이",
            "captions": {
                "crisis": "밤 12시, 약을 물고 토해내던 아이",
                "standing": "Day 1, 입가에 1초 톡으로 스스로 핥았습니다",
                "eating": "Day 3, 밥그릇 앞에 먼저 달려왔습니다",
                "endcard": "고정댓글에서 공식 구매처 확인",
            },
        },
        "mukbang_recovery": {
            "hook": "토요일 저녁 7시, 밥 냄새도 피하던 아이가 그릇을 비운 날",
            "badge": "토요일 저녁 7시 · 밥 냄새도 피하던 아이",
            "captions": {
                "crisis": "토요일 저녁, 밥 냄새만 맡아도 고개를 돌렸습니다",
                "standing": "Day 2, 스스로 일어나 걸어 나왔습니다",
                "eating": "Day 3, 밥그릇 바닥까지 싹 비웠습니다",
                "endcard": "고정댓글에서 공식 구매처 확인",
            },
        },
        "home_first_aid_kit": {
            "hook": "일요일 밤 10시, 병원 문 닫은 뒤 갑자기 설사가 시작됐다면",
            "badge": "일요일 밤 10시 · 병원 문 닫은 뒤 갑자기 설사",
            "captions": {
                "crisis": "일요일 밤 10시, 병원은 이미 문을 닫았습니다",
                "standing": "밤 11시, 서랍에서 꺼내 1초 톡으로 급여",
                "eating": "다음 날 아침, 물설사가 멎고 밥을 찾았습니다",
                "endcard": "고정댓글에서 공식 구매처 확인",
            },
        },
    }

    def __init__(self):
        self.clinical_data = self._load_json(os.path.join(DATA_DIR, "clinical_case_store.json"))
        self.keywords_data = self._load_json(os.path.join(DATA_DIR, "keywords_seo.json"))
        self.calendar_data = self._load_json(os.path.join(DATA_DIR, "daily_calendar.json"))
        # 준법 규칙(금지어·패턴·필수 고지)은 compliance_rules.json 단일 소스에서만 온다.
        self.compliance_rules = load_compliance_rules()

        self.openai_client = None
        if OPENAI_API_KEY:
            try:
                from openai import OpenAI
                self.openai_client = OpenAI(api_key=OPENAI_API_KEY)
            except Exception as e:
                print(f"[WARN] OpenAI client init warning: {e}")

    def _load_json(self, path: str) -> Dict[str, Any]:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def get_daily_theme(self, day_name: Optional[str] = None) -> Dict[str, Any]:
        """KST 기준 오늘 요일에 맞는 순수 B2C 마케팅 테마 추출"""
        now = now_kst()
        if not day_name:
            day_name = now.strftime("%A")

        schedule = self.calendar_data.get("schedule", {})
        if day_name in ["bird", "parrot", "biweekly_bird"]:
            return schedule.get("Wednesday", schedule.get("biweekly_bird", schedule.get("Monday", {})))
        return schedule.get(day_name, schedule.get("Monday", {}))

    def _check_cost_guard(self) -> bool:
        """일일 비용 가드 — 초과 시 AI 호출 차단 후 템플릿 강제"""
        try:
            if os.path.exists(DAILY_COST_TRACK):
                with open(DAILY_COST_TRACK, "r", encoding="utf-8") as f:
                    data = json.load(f)
                today = now_kst().strftime("%Y-%m-%d")
                if data.get("date") == today and data.get("usd", 0) >= OPENAI_MAX_DAILY_COST_USD:
                    print(f"[COST_GUARD] Daily limit ${OPENAI_MAX_DAILY_COST_USD} reached, forcing template.")
                    return False
        except Exception:
            pass
        return True

    def _add_cost(self, usd: float):
        try:
            today = now_kst().strftime("%Y-%m-%d")
            data = {"date": today, "usd": usd}
            if os.path.exists(DAILY_COST_TRACK):
                with open(DAILY_COST_TRACK, "r", encoding="utf-8") as f:
                    prev = json.load(f)
                if prev.get("date") == today:
                    data["usd"] = prev.get("usd", 0) + usd
            with open(DAILY_COST_TRACK, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass

    def _docu_fields(self, theme: Dict[str, Any]) -> Dict[str, Any]:
        """요일 테마에서 리얼 임상 스토리텔링 다큐(4비트 회복 아크) 필드를 뽑는다."""
        theme_id = str(theme.get("theme_id") or "dog_emergency_2040")
        fallback = self.DOCU_FALLBACKS.get(theme_id, self.DOCU_FALLBACKS["dog_emergency_2040"])
        captions_raw = theme.get("docu_captions") if isinstance(theme.get("docu_captions"), dict) else {}
        captions = {
            role: str(captions_raw.get(role) or fallback["captions"][role])
            for role in self.DOCU_ARC
        }
        hook = str(theme.get("docu_hook") or fallback["hook"]).strip()
        badge = str(theme.get("docu_badge") or fallback["badge"]).strip()
        docu = {
            "youtube_format": self.DOCU_FORMAT,
            "reels_format": self.DOCU_FORMAT,
            "docu_style": "real_clinical_story",
            "docu_hook": hook,
            "docu_badge": badge,
            "docu_captions": captions,
            "story_arc": list(self.DOCU_ARC),
        }
        if theme.get("docu_extra_clip"):
            docu["docu_extra_clip"] = theme.get("docu_extra_clip")
        return docu

    def _sanitize_narrative(self, d: Dict[str, Any]) -> Dict[str, Any]:
        txt = json.dumps(d, ensure_ascii=False)

        # 1) 준법 규칙 파일 기반 순화 (금지어 + 패턴, 고지문은 보호)
        txt, _replaced = sanitize_with_rules(txt, self.compliance_rules)
        # 2) 생성기 전용 보조 치환
        for banned, repl in self.ENRICHER_REPLACEMENTS.items():
            txt = txt.replace(banned, repl)
        # 중복 표현 정리 ("응급 응급 상비겔" -> "응급 상비겔")
        txt = txt.replace("응급 응급 상비겔", "응급 상비겔")

        # 3) 타 브랜드 혼입 차단
        lowered = txt.lower()
        for token in self.FORBIDDEN_BRAND_TOKENS:
            if token.lower() in lowered:
                raise ValueError(f"[BRAND GUARD] Forbidden token '{token}' detected in narrative!")

        # 4) 순화 후에도 남은 금지어·패턴이 있으면 발행하지 않고 즉시 중단
        sanitized = json.loads(txt)
        flat = json.dumps(sanitized, ensure_ascii=False)
        assert_rules_compliant(flat, context="enricher:narrative", rules=self.compliance_rules)
        return sanitized

    def generate_narrative(self, day_name: Optional[str] = None) -> Dict[str, Any]:
        """AI 또는 주차별 변주 템플릿을 통해 당일 마케팅 패키지 생성 — OpenAI→Gemini→템플릿 3단 폴백"""
        now = now_kst()
        theme = self.get_daily_theme(day_name)
        today_date = now.strftime("%Y-%m-%d")
        iso_week = now.isocalendar()[1]
        weekly_angle = self.WEEKLY_ANGLES[iso_week % len(self.WEEKLY_ANGLES)]

        # 1. OpenAI (비용 가드 통과 시)
        narrative_out = None
        if self.openai_client and self._check_cost_guard():
            try:
                ai_result = self._generate_with_openai(theme, today_date, iso_week, weekly_angle)
                if ai_result:
                    candidate = {
                        **theme,
                        "line1": theme.get("headline_line1", ""),
                        "line2": theme.get("headline_line2", ""),
                        "line3": theme.get("headline_line3", ""),
                        **ai_result,
                        "date": today_date,
                        "iso_week": iso_week,
                        "source": "OpenAI-GPT4o-mini"
                    }
                    narrative_out = self._sanitize_narrative(candidate)
                    self._add_cost(0.02)
            except Exception as e:
                print(f"[INFO] OpenAI failed/rejected, trying Gemini: {e}")

        # 1b. Gemini 2차 폴백
        if not narrative_out and GEMINI_API_KEY:
            try:
                g_result = self._generate_with_gemini(theme, today_date, iso_week, weekly_angle)
                if g_result:
                    candidate = {
                        **theme,
                        "line1": theme.get("headline_line1", ""),
                        "line2": theme.get("headline_line2", ""),
                        "line3": theme.get("headline_line3", ""),
                        **g_result,
                        "date": today_date,
                        "iso_week": iso_week,
                        "source": "Gemini-2.0-Flash"
                    }
                    narrative_out = self._sanitize_narrative(candidate)
            except Exception as e:
                print(f"[INFO] Gemini failed/rejected, falling back to template: {e}")

        # 2. 주차별 변주 룰베이스 템플릿 (100% 무오류 & 브랜드 안전 보장)
        if not narrative_out:
            narrative_out = {
                **theme,
                "iso_week": iso_week,
                **self._generate_template_narrative(theme, today_date, iso_week)
            }

        # 요일별 GEO 검색 키워드 및 토픽 자동 바인딩 보장
        narrative_out["geo_keyword"] = theme.get("geo_keyword", "강아지 급성 설사 응급처치")
        narrative_out["geo_topic"] = theme.get("geo_topic", "반려동물 급성 설사 대처 및 파보겔을 활용한 장 점막 보호 관리")
        narrative_out["sub_keywords"] = theme.get("sub_keywords", ["강아지 설사", "파보겔", "몬모릴로나이트"])
        narrative_out["search_intent"] = theme.get("search_intent", "급성 설사 대처 및 장 점막 보호")

        # 리얼 임상 스토리텔링 다큐 주력 라우팅 — 요일별 사건·경과 훅으로 제목을 고정한다
        docu = self._docu_fields(theme)
        narrative_out.update(docu)
        if docu.get("docu_hook"):
            narrative_out["headline"] = docu["docu_hook"]

        return self._sanitize_narrative(narrative_out)

    def _load_realtime_insights_feedback(self) -> str:
        import os
        import json
        insights_path = os.path.join("data", "daily_insights.json")
        if not os.path.exists(insights_path):
            return ""
        try:
            with open(insights_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            ga4 = data.get("ga4", {})
            traffic = ga4.get("traffic", [])
            conversions = ga4.get("conversions", [])
            clarity = data.get("clarity", {})

            lines = []
            for row in traffic:
                dur = float(row.get("avg_duration_sec", 0))
                if dur >= 30.0:
                    lines.append(
                        f"- Channel `{row.get('source_medium')}` (utm_content: `{row.get('utm_content')}`): "
                        f"avg_duration {dur}s, sessions {row.get('sessions')}"
                    )
            for conv in conversions:
                clicks = int(conv.get("outbound_clicks", 0))
                if clicks > 0:
                    lines.append(
                        f"- Conversion `{conv.get('source_medium')}` (utm_content: `{conv.get('utm_content')}`): "
                        f"outbound_market_clicks {clicks}"
                    )

            clarity_note = ""
            if isinstance(clarity, list) and clarity:
                clarity_note = f"Clarity behavioral metrics ({len(clarity)} indicators) active."
            elif isinstance(clarity, dict) and "error" not in clarity:
                clarity_note = "Clarity behavioral metrics active."

            if not lines and not clarity_note:
                return ""

            block = "\n[REALTIME_MARKETING_DATA_FEEDBACK]\n"
            if lines:
                block += "Top performing traffic & conversion channels:\n" + "\n".join(lines[:5]) + "\n"
            if clarity_note:
                block += f"UX/Scroll insight: {clarity_note}\n"
            block += "Use these real traffic/conversion signals to reinforce high-retention hooks and address drop-off objections in Korean B2C copy.\n"
            return block
        except Exception as e:
            print(f"[WARN] Failed to load daily_insights.json: {e}")
            return ""

    def _generate_with_openai(self, theme: Dict[str, Any], today_date: str, iso_week: int, weekly_angle: str) -> Optional[Dict[str, Any]]:
        prompt = f"""
{self._load_realtime_insights_feedback()}
당신은 (주)한국아그로 반려동물 전용 브랜드 '파보겔(ParvoGel)'의 수의학 카피라이터입니다.
오늘 날짜({today_date}, {iso_week}주차)와 오늘의 테마, 이번 주 포커스 관점을 반영해 매주 중복되지 않는 신선한 B2C 보호자용 마케팅 내러티브를 JSON으로 작성하세요.

[제품 팩트 — 순수 B2C 반려동물(강아지·고양이·반려조) 전용]:
- 공식 상호: (주)한국아그로 | 대표전화: 02-6949-5708 | 공식 도메인: https://parvogel.kr
- 제품명: 파보겔 (ParvoGel) — 우리 집 펫 구급함 1순위 응급 상비겔 (100ml 주력)
- 등록: 정식등록 보조사료 (절대 금지: "정식허가", "치료제", "상비약", "상비제")
- 핵심성분: 1-deoxinojirimycin (DNJ) + Bacillus subtilis MORI (특허 제 2011B0042620.8호) + 고순도 초미세 몬모릴로나이트
- 주요특징: 1초 원터치 펌프 급여(주사기 거부 아이도 스트레스 제로), 체내 흡수 0% 장 점막 물리적 코팅 및 유해 독소 배출, 실온 18개월 보관
- 실화 관찰: 하남 사랑동물병원 김동준 원장 55일령 0.6kg 토이푸들 3일 식욕 회복 & 7일 보행 퇴원 기록
- 판매처: 카카오톡 쇼핑하기, 쿠팡, G마켓

[스토리텔링 다큐 원칙 — 제목·후킹·자막]:
- 제품명을 앞세운 나열형 제목("상비템 파보겔", "파보겔 응급 상비겔") 금지
- 반드시 구체적 시간 + 위기 상황 + 반전 회복 결과가 드러나는 사건·경과 중심 훅으로 쓴다
- 자막은 4비트 회복 아크(위기 → 기립 → 식사 → 고정댓글 CTA)의 시간 경과 문장으로 쓴다

[절대 금지 규칙]:
- 금지어: "정식허가", "치료제", "상비약", "상비제", "몽모릴로나이트", "몬스멕타", "에스앤제이", "송아지", "자돈", "로타갈", "베타콜", "엠오바이오", "펫샵", "브리더", "무료 샘플"
- 금지 패턴: "완치", "치료", "처방", "특효", "기적", "수액 없이", "단독 급여만으로" — 어떤 변형도 쓰지 말 것
- 임상 사례는 반드시 '관찰 사례'로만 서술하고, 질병을 고쳤다는 단정적 효능 표현을 쓰지 말 것
- 반드시 "몬모릴로나이트"와 "응급 상비겔" 표현 사용.
- clinical_solution에는 반드시 "1-deoxinojirimycin"과 "2011B0042620.8"을 포함할 것.

[오늘의 테마 & 이번 주 변주 관점]:
- 날짜/주차: {today_date} ({iso_week}주차 — 이전 주와 다른 사건·경과 중심 헤드라인 표현 필수)
- 이번 주 강조 각도: {weekly_angle}
- 테마: {theme.get('headline_core')}
- 오늘의 사건·경과 훅(이 문장을 기준으로 변주): {theme.get('docu_hook') or theme.get('headline_core')}
- 포커스 씬: {theme.get('focus_scene')}

반드시 아래 JSON 6개 키를 갖추어 응답하세요:
{{
  "headline": "구체적 시간 + 위기 상황 + 반전 회복 결과가 담긴 사건·경과 중심 한국어 훅 제목 (제품명 나열형·어색한 의태어·번역투 금지, 매주 신선하게 변주)",
  "subheadline": "보호자의 공감을 이끄는 서브카피",
  "pain_point": "보호자가 겪는 위급한 상황과 고민 묘사",
  "clinical_solution": "1-deoxinojirimycin(DNJ), 특허 제 2011B0042620.8호, 초미세 몬모릴로나이트 장 점막 코팅 원리 (*보조사료는 질병 치료를 대체하지 않습니다.)",
  "video_highlight": "실제 진료실 회복 기록 또는 반려조 꼬미 회복 장면 묘사",
  "cta_text": "카카오톡 쇼핑하기·쿠팡·G마켓 공식 안내 유도 문구 (무료샘플 언급 금지)"
}}
"""
        response = self.openai_client.chat.completions.create(
            model="gpt-4o-mini",
            temperature=0.65,
            messages=[
                {"role": "system", "content": "You are a Korean B2C companion-pet veterinary copywriter for ParvoGel. Respond in valid JSON only."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"}
        )
        content = response.choices[0].message.content
        return json.loads(content)

    def _generate_with_gemini(self, theme: Dict[str, Any], today_date: str, iso_week: int, weekly_angle: str) -> Optional[Dict[str, Any]]:
        import requests
        prompt = (
            f"당신은 (주)한국아그로 파보겔(정식등록 보조사료, 반려동물 응급 상비겔) 카피라이터입니다. "
            f"날짜 {today_date}({iso_week}주차), 강조 각도 '{weekly_angle}', 오늘 테마 '{theme.get('headline_core')}', "
            f"오늘의 사건·경과 훅 '{theme.get('docu_hook') or theme.get('headline_core')}'에 대해 "
            f"JSON 6키(headline, subheadline, pain_point, clinical_solution, video_highlight, cta_text)를 작성하세요. "
            f"headline은 제품명 나열형('상비템 파보겔')이 아닌 구체적 시간 + 위기 상황 + 반전 회복 결과의 사건·경과 중심으로 쓰세요. "
            f"clinical_solution에 1-deoxinojirimycin 및 특허 2011B0042620.8을 반드시 포함하고, "
            f"상비약/정식허가/몬스멕타/송아지/무료샘플/펫샵/브리더 단어는 절대 금지하며 응급 상비겔을 사용하세요. "
            f"완치·치료·처방·특효·기적·수액 없이·단독 급여만으로 표현도 금지하고 임상 사례는 '관찰 사례'로만 서술하세요."
        )
        url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
        body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8}}
        r = requests.post(url, json=body, headers={"x-goog-api-key": GEMINI_API_KEY}, timeout=12)
        if r.status_code == 200:
            try:
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(txt)
            except Exception:
                return None
        return None

    def _generate_template_narrative(self, theme: Dict[str, Any], date_str: str, iso_week: int) -> Dict[str, Any]:
        """주차별 훅 접두사를 자동 변주하는 순수 B2C 결정론적 템플릿"""
        theme_id = theme.get("theme_id", "dog_emergency_2040")
        scene = theme.get("focus_scene", "Day 1")
        video_file = theme.get("video_file", "parvogel_real_clinical_28s_landing.mp4")
        badge = theme.get("badge", "✨ 7일간의 기적 임상 실화")
        l1 = theme.get("headline_line1", "설사·혈변으로 밥 못 먹고 쓰러졌던 아이")
        l2 = theme.get("headline_line2", "단 3일 만에 밥그릇 싹싹 비워내고")
        l3 = theme.get("headline_line3", "다시 건강하게 네 발로 서서 꼬리 칩니다")
        base_core = theme.get("headline_core", f"{l1}, {l2} {l3}")
        docu_hook = theme.get("docu_hook") or base_core
        varied_headline = docu_hook[:85]

        if theme_id == "bird_parrot_special":
            return self._sanitize_narrative({
                "date": date_str,
                "theme_id": theme_id,
                "badge": badge,
                "line1": l1,
                "line2": l2,
                "line3": l3,
                "headline": varied_headline,
                "subheadline": f"{badge} — 체구가 여린 새·앵무새를 위한 부리 끝 1방울 응급 상비겔!",
                "pain_point": "새는 신진대사가 극도로 빠르고 장이 짧아, 급성 물설사가 시작되면 단 24~48시간 만에 탈수로 '낙조(폐사)' 위험에 처합니다. 가루약이나 알약을 억지로 먹이다 기도로 넘어가 질식할 위험에 밤새 애가 타는 조류 집사의 마음을 깊이 공감합니다.",
                "clinical_solution": "반려조 '꼬미' 실제 24시간 회복 기록: 1-deoxinojirimycin(DNJ)과 특허균주(Patent No. 2011B0042620.8), 순수 천연 나노 몬모릴로나이트의 비흡수성 물리적 메커니즘으로 간·신장 부담 없이 여린 조류 장 점막을 실크 코팅하고 유해 독소를 흡착 배출합니다. *보조사료는 질병 치료를 대체하지 않습니다.",
                "video_highlight": "앵무새 꼬미 24시간 배변 정상화 전·후 실제 사진 실증: 부리 끝 1방울 급여 후 물기만 번지던 수양성 변에서 단단한 알맹이와 정상 요산이 선명하게 분리된 리얼 기록.",
                "cta_text": "소중한 반려조를 위한 24시간 응급 상비겔! 카카오 쇼핑하기·쿠팡·G마켓에서 공식 파보겔을 준비해 두세요.",
                "video_file": video_file,
                "source": "Bird-Parrot-Clinical-Template"
            })

        if theme_id == "cat_stress_free_2040":
            return self._sanitize_narrative({
                "date": date_str,
                "theme_id": theme_id,
                "badge": badge,
                "line1": l1,
                "line2": l2,
                "line3": l3,
                "headline": varied_headline,
                "subheadline": f"{badge} — 가루약 거품 물고 숨는 고양이도 입가에 1초 톡 짜주면 스스로 핥아먹어요!",
                "pain_point": "예민한 고양이가 사료 교체나 스트레스로 무른 변·설사를 하거나 헤어볼 구토를 반복할 때, 피딩 주사기로 억지로 약을 먹이려다 할퀴고 침 흘리며 온 집안이 전쟁터가 된 경험 있으신가요?",
                "clinical_solution": "1-deoxinojirimycin(DNJ), 특허균주(Patent No. 2011B0042620.8), 체내 흡수 0% 고순도 나노 몬모릴로나이트가 쓰라린 위산(pH 2.0)을 pH 4.5~5.5로 부드럽게 완충해 구토 후 속쓰림을 달래주고, 장내 독소만 자석처럼 포획해 변으로 안전하게 배출합니다. *보조사료는 질병 치료를 대체하지 않습니다.",
                "video_highlight": "주사기나 바늘 없이 오일펌프 노즐을 입가에 살짝 대고 1초 톡 짜주면 고양이와 소형견이 간식처럼 핥아먹는 스트레스 제로 급여 직캠.",
                "cta_text": "다묘 가정·초보 집사 우리 집 펫 구급함 1순위 응급 상비겔 파보겔! 카카오 쇼핑하기·쿠팡·G마켓에서 바로 준비하세요.",
                "video_file": video_file,
                "source": "Cat-2040-D2C-Template"
            })

        if theme_id == "pump_zero_stress_2040":
            return self._sanitize_narrative({
                "date": date_str,
                "theme_id": theme_id,
                "badge": badge,
                "line1": l1,
                "line2": l2,
                "line3": l3,
                "headline": varied_headline,
                "subheadline": f"{badge} — 쓴 가루약에 거품 물던 아이도 입가에 1초 톡! 스스로 핥아먹는 응급 상비겔",
                "pain_point": "아이가 아파서 예민한 상태에서 쓴 가루약을 물에 타 주사기로 억지 투약하면 구토 반사와 기도 흡인 위험까지 커져 보호자도 아이도 큰 트라우마를 겪게 됩니다.",
                "clinical_solution": "파보겔은 1-deoxinojirimycin(DNJ)과 특허균주(Patent No. 2011B0042620.8), 초미세 나노 몬모릴로나이트 복합 포뮬러를 고기호성 겔 제형과 원터치 1초 에어리스 펌프에 담아 스트레스 없이 장 점막을 코팅합니다. *보조사료는 질병 치료를 대체하지 않습니다.",
                "video_highlight": "하남 사랑동물병원 김동준 원장님의 진료실 원터치 1초 펌프 급여 실사 & 55일령 아기 푸들 회복 다큐.",
                "cta_text": "약 먹이기 전쟁 끝내는 우리 집 펫 구급함 1순위 응급 상비겔 파보겔! 카카오 쇼핑하기·쿠팡·G마켓 공식몰에서 만나보세요.",
                "video_file": video_file,
                "source": "Pump-ZeroStress-B2C-Template"
            })

        if theme_id == "home_first_aid_kit":
            return self._sanitize_narrative({
                "date": date_str,
                "theme_id": theme_id,
                "badge": badge,
                "line1": l1,
                "line2": l2,
                "line3": l3,
                "headline": varied_headline,
                "subheadline": f"{badge} — 새벽 응급실 달려가기 전, 서랍에서 꺼내 1초 만에 급여하는 우리 집 첫 응급 상비겔!",
                "pain_point": "동물병원이 모두 문을 닫은 일요일 밤이나 새벽 2시, 아이가 갑자기 노란 위산 토를 하고 물설사를 쏟아낼 때 24시 야간 응급실 이동 스트레스 앞에서 보호자는 발만 동동 구르게 됩니다.",
                "clinical_solution": "냉장 보관 필요 없이 거실 서랍 속에 실온 18개월 보관 가능한 파보겔(100ml 18,000원)을 구비해 두세요. 1-deoxinojirimycin(DNJ), 특허균주(Patent No. 2011B0042620.8), 초미세 나노 몬모릴로나이트가 pH 4.5~5.5 위산 완충과 장 점막 코팅으로 병원 진료 전후 골든타임을 지켜줍니다. *보조사료는 질병 치료를 대체하지 않습니다.",
                "video_highlight": f"하남 사랑동물병원 김동준 원장님의 실제 진료실 7일 회복 기록 ({scene}): 급성 장 트러블로 쓰러졌던 아기 강아지가 파보겔 급여 후 활력을 되찾고 네 발로 퇴원하는 과정.",
                "cta_text": "아프기 전에 미리 구비하는 우리 집 펫 구급함 1순위 응급 상비겔! 카카오 쇼핑하기·쿠팡·G마켓에서 바로 만나보세요.",
                "video_file": video_file,
                "source": "Home-FirstAid-2040-Template"
            })

        return self._sanitize_narrative({
            "date": date_str,
            "theme_id": theme_id,
            "badge": badge,
            "line1": l1,
            "line2": l2,
            "line3": l3,
            "headline": varied_headline,
            "subheadline": f"{badge} — 주사기 스트레스 없이 입에 대고 1초 톡! 간식처럼 냠냠 핥아먹어요",
            "pain_point": "갑작스러운 구토와 설사로 기력이 빠진 아이에게 쓴 가루약을 물에 타서 주사기로 억지로 먹이다 거품을 물고 토해낼 때 집사님의 마음은 무너져 내립니다.",
            "clinical_solution": "하남 사랑동물병원 김동준 원장 관찰 케이스: 1-deoxinojirimycin(DNJ) 및 특허균주(Patent No. 2011B0042620.8), 체내 흡수 0% 고순도 나노 몬모릴로나이트가 여린 장 점막을 물리적으로 코팅하고 유해 독소만 자석처럼 흡착 배출합니다. *보조사료는 질병 치료를 대체하지 않습니다.",
            "video_highlight": f"하남 사랑동물병원 김동준 원장님의 실제 진료실 직캠 ({scene}): 주사기 없이 한 손으로 펌핑하여 입가에 대주자 스트레스 없이 핥아먹고 3일 만에 밥그릇을 비운 감동의 순간.",
            "cta_text": "우리 집 펫 구급함 1순위 응급 상비겔 파보겔! 카카오 쇼핑하기·G마켓·쿠팡 로켓배송으로 바로 준비해 두세요.",
            "video_file": video_file,
            "source": "Clinical-Verified-2040-Template"
        })


if __name__ == "__main__":
    enricher = ParvogelContentEnricher()
    narrative = enricher.generate_narrative()
    print("[NARRATIVE GENERATED]:")
    print(json.dumps(narrative, indent=2, ensure_ascii=False))
