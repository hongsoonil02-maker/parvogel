# 리얼 임상 스토리텔링 다큐 (real_clinical_docu) 주력 포맷

채널 내 조회수 1등 쇼츠("밤 11시, 갑자기 쓰러져 실려온 아기 푸들의 2일...")의
구조를 매일의 YouTube Shorts·Instagram Reels 기본 포맷으로 확장한다.

## 1. 훅 구조 (요일별 비중복 7종)

`data/daily_calendar.json` 의 `schedule.<요일>.docu_hook` 이 단일 소스다.

- 형식: **구체적 시간 + 위기 상황 + 반전 회복 결과**
- 제품명 나열형("상비템 파보겔", "파보겔 응급 상비겔") 제목 금지
- 각 요일 필드
  - `docu_hook` — 채널 제목·상단 훅 (7일 서로 다름)
  - `docu_badge` — 상단 긴급 시간/상황 배지
  - `docu_captions.crisis / standing / eating / endcard` — 4비트 자막
  - `youtube_format = reels_format = "real_clinical_docu"`

## 2. 4비트 회복 아크 (`core/video_maker.py`)

`ParvogelVideoMaker.build_story_docu_plan(iso_week, day_name, ...)` 가
요일·ISO 주차별로 중복 없는 플랜을 결정한다.

1. `crisis` — `parvogel_case_01_seizure.mp4` / `parvogel_case_02_lethargy.mp4`
2. `standing` — `parvogel_case_03_standing.mp4` / `parvogel_case_04_alertness.mp4` / `김동준원장_동영상 4-1.mp4`
3. `eating` — `parvogel_case_05_eating.mp4` / `김동준원장_동영상 6-1.mp4`
4. `endcard` — 마지막 3~4초 `public/images/bottle_front.png` + 고정댓글 CTA

수요일은 `gomi_parrot_proof`(꼬미 전·후 사진 3비트)로 대체된다.
클립 조합·시작 오프셋·클립 길이·엔드카드 길이가 요일/주차마다 달라져 같은 해시가 나오지 않는다.

## 3. 라우팅 (`core/marketing_master.py`)

워크플로 기본값 `MARKETING_TRACK=auto_mix` 는 수정 없이도
`ParvogelMarketingMaster.resolve_active_track("auto_mix", <요일>, ...)` →
`story_docu` 로 해석된다. `review_hook` 은 `--track review_hook` 또는
`REVIEW_HOOK_DAYS` 환경변수를 명시할 때만 보조로 돈다.

## 4. 준법·브랜드 가드

- 금지어(`치료·완치·처방·특효·기적` 등)와 타 브랜드 토큰(`몬스멕타`, `로타갈`, `에스앤제이`,
  `박선생`, `온라인동물병원` 등)은 `content_compliance.json` + `assert_payload_safe` + 단위 테스트로 차단한다.
- 검증: `python3 -m pytest marketing_factory/tests -q`
  및 `python3 scripts/check_brand_isolation.py --root .`
