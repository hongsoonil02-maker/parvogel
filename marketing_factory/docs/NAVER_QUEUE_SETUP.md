# 네이버 블로그 Firestore 대기열(`naver_queue`) + 로컬 워커 운영 가이드

> **2026-12-27 운영 변경 안내:** 네이버 블로그 임시저장·발행은 **버드(Bird)** 전담으로 이관되었습니다.
> `marketing_factory/config/channels_config.json`의 `Naver_Blog.publish_mode`는 `"draft_only"`로 전환되었으며,
> 기존 파이프라인은 **원고 생성·규정 검증 후 `marketing_factory/drafts/Naver_Blog_YYYY-MM-DD.md` 아티팩트 생성**만 담당합니다.
> 로컬 자동발행 워커(`run_local_naver_worker.py`)는 기본 비활성 상태(`ENABLE_LOCAL_NAVER_WORKER=1`일 때만 수동 실행)입니다.

P0-1 작업으로 네이버 블로그 발행 대기열이 **로컬 파일 + Firestore** 두 곳에 유지됩니다.
클라우드(GitHub Actions)가 원고를 만들고, 로컬 Windows PC의 로그인된 네이버 세션이 실제 발행을 담당하는
하이브리드 구조를 안정적으로 굴리기 위한 문서입니다.

```
GitHub Actions (marketing_master)
   └─ push_post_to_queue()  ─┬─ data/marketing_queue.json (기존 동작·폴백)
                             └─ Firestore naver_queue (문서 ID = {날짜}_{슬러그}, 중복 없음)
                                        │
로컬 PC (run_local_naver_worker.py) ────┘
   ├─ PENDING 원고를 Firestore + 로컬 큐에서 합쳐 최대 MAX_PER_RUN건 발행
   ├─ 성공 → PUBLISHED + postUrl / 발행 실패 → FAILED + 오류 사유
   └─ 네이버 세션 만료 → PENDING 유지 + Discord 경고 후 종료 코드 2
```

## 1. 환경 변수

| 변수 | 기본값 | 설명 |
|---|---|---|
| `PARVOGEL_FIREBASE_SA_BASE64` | (없음) | 서비스 계정 JSON의 base64. GitHub Actions 시크릿과 동일한 값 |
| `PARVOGEL_FIREBASE_SA_PATH` | `config/secrets/parvogel-firebase-sa.json` | 서비스 계정 JSON 파일 경로 |
| `PARVOGEL_FIREBASE_PROJECT_ID` | `parvogel-petcare-vip` | Firestore 프로젝트 |
| `PARVOGEL_FIRESTORE_DISABLED` | (없음) | `1`이면 Firestore를 전혀 쓰지 않고 로컬 큐만 사용(오프라인 테스트) |
| `NAVER_WORKER_MAX_PER_RUN` | `2` | 1회 실행당 최대 발행 건수 (`--max-per-run`) |
| `NAVER_WORKER_SPACING_SECONDS` | `45` | 건 사이 대기 초 (`--spacing`) |
| `NAVER_WORKER_MAX_ATTEMPTS` | `3` | FAILED 원고 최대 재시도 횟수 (`--max-attempts`) |
| `DISCORD_WEBHOOK_URL` | (없음) | 설정 시 발행 실패·세션 만료를 디스코드로 알림 |

`firebase-admin`이 없거나 자격 증명이 없으면 워커는 **조용히 로컬 큐만** 사용합니다(발행 자체는 계속 동작).

## 2. Firestore 문서 스키마 — `naver_queue`

| 필드 | 설명 |
|---|---|
| `id` | 원고 ID (`marketing_queue.json`의 8자리) |
| `title`, `body`, `links`, `tags` | 발행 본문. 일시중지된 스마트스토어 링크는 push 시 제거 |
| `target_brand`, `product_id`, `day`, `channel` | 브랜드/제품/요일/채널(네이버 블로그만 동기화) |
| `status` | `PENDING` / `PUBLISHED` / `FAILED` |
| `attempts` | 발행 시도 횟수 |
| `lastError`, `errorKind` | `SESSION_EXPIRED`(재로그인 필요, 재시도 가능) / `PUBLISH_FAILED` |
| `postUrl`, `publishedAt` | 발행 성공 시 게시물 URL·시각 |
| `createdAt`, `updatedAt` | UTC 시각 |

문서 ID는 `{YYYY-MM-DD}_{테마슬러그}`(예: `2026-11-23_cat-stress-free-2040`)로 결정적이라
같은 원고를 몇 번 push해도 문서가 늘어나지 않습니다. `PUBLISHED` 문서는 다시 push해도 덮어쓰지 않습니다.

## 3. 실행

```bash
# 실제 발행 (기본: Firestore + 로컬 큐, 최대 2건)
python marketing_factory/run_local_naver_worker.py

# 발행 없이 대상만 확인
python marketing_factory/run_local_naver_worker.py --dry-run

# Firestore 없이 로컬 큐만
python marketing_factory/run_local_naver_worker.py --local-only

# 건수/간격 조정
python marketing_factory/run_local_naver_worker.py --max-per-run 1 --spacing 90

# 로컬 대기열 전체를 Firestore로 백필
python -m core.naver_queue_sync   # marketing_factory 디렉터리에서 실행
```

스케줄러(`scheduler/run_marketing_factory.bat`)는 각 단계의 종료 코드를 확인하고
**더 이상 `exit /b 0`으로 숨기지 않고** 최종 코드를 그대로 반환합니다.

## 4. 종료 코드

| 코드 | 의미 | 조치 |
|---|---|---|
| `0` | 정상 (대기 없음 또는 전부 발행 성공) | 없음 |
| `1` | 발행 실패 1건 이상 | `output/factory_daily.log`, `output/naver_debug_fail_*.png` 확인 |
| `2` | 네이버 세션 만료/없음 | `python marketing_factory/setup_naver_session.py`로 재로그인 |

세션 만료는 원고 문제가 아니므로 큐 상태를 `PENDING`으로 되돌려 다음 실행에서 재시도하고,
발행 실패는 `FAILED` + 사유를 남겨 `attempts`가 `NAVER_WORKER_MAX_ATTEMPTS`에 도달하면 더 시도하지 않습니다.

## 5. 스마트스토어 일시중지(2026-12-14 00:00 KST ~)

`core/store_links.py`의 `is_naver_store_paused()`가 단일 판단 기준입니다.

- `content_formatter.py`는 일시중지 기간에 스마트스토어 링크를 링크 맵·본문·CTA에서 자동 제외하고
  남은 판매처(카카오 쇼핑하기 · 쿠팡 · G마켓 · 옥션 · 11번가 · 토스쇼핑 + 공식 홈페이지)만 노출합니다.
- `strip_paused_store_references()`는 **이미 큐에 쌓인 원고**를 발행 직전에 정화합니다.
- 발행기(adapter)의 CTA 카드도 같은 기준으로 스마트스토어 카드를 숨깁니다.

## 6. 검증 명령

```bash
python -m py_compile marketing_factory/core/firestore_client.py marketing_factory/core/naver_queue_sync.py \
  marketing_factory/run_local_naver_worker.py marketing_factory/core/content_formatter.py
python -m unittest marketing_factory.tests.test_naver_queue marketing_factory.tests.test_marketing_pipeline
python scripts/check_brand_isolation.py
```
