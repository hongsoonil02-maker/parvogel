# 정적 포스트 트랙 (카드뉴스 · 사진 · 텍스트)

파보겔 데일리 파이프라인은 원래 하루 1개 내러티브를 **9:16 영상 하나**로만 만들어
YouTube·Instagram·Facebook·TikTok에 같은 클립을 올렸다(인스타 게시물 24개 전부 릴스).
이 문서는 그 위에 얹은 **정적 포스트 트랙**의 동작과 설정을 설명한다.

## 1. 요일 로테이션

`marketing_factory/config/static_post_rotation.json`

| 요일 | 포맷 | 인스타/페이스북 발행물 |
|---|---|---|
| 월 | `carousel` | 카드뉴스 5장 |
| 화 | `reel` | 릴스(기존 영상 경로) |
| 수 | `photo` | 사진 1장 + 짧은 글 |
| 목 | `carousel` | 카드뉴스 5장(오해 편) |
| 금 | `reel` | 릴스 |
| 토 | `photo` | 사진 1장 + 짧은 글(주말 선택 운영) |
| 일 | `rest` | 정적 포스트 없음 |

* YouTube·TikTok은 기존 영상 파이프라인을 그대로 쓴다(이 트랙은 인스타·페북만 바꾼다).
* `--post-type reel` → 인스타·페북도 영상만, `--post-type static` → 정적 포스트 강제,
  `--post-type auto`(기본) → 위 표.
* `MARKETING_STATIC_TRACK=off` 로 트랙 전체를 끌 수 있다.

## 2. 카드뉴스 5장 구성

1. **후킹** — 오늘 내러티브 헤드라인 + 서브 + 대표 컷
2. **오해/체크리스트** — 크리에이티브 각도에 따라 문구가 바뀐다(4종)
3. **원리** — 나노 몬모릴로나이트 물리 코팅 · 체내 흡수 0% · DNJ/특허균주 · 1초 펌프
4. **체중별 급여표** — `marketing_factory/data/feeding_table.json`
   (블로그 원고 `content_formatter` 표와 같은 수치. 어긋나면 테스트가 실패한다)
5. **CTA + 보조사료 고지** — 판매처 이름 + parvogel.kr + 사료관리법 고지문

렌더 규격: 1080×1350 PNG, Noto Sans CJK(없으면 대체 폰트 자동 탐색),
출력 경로 `marketing_factory/output/social_cards/{YYYYMMDD}/`(git 미포함, 워크플로 아티팩트 업로드).

## 3. 링크 · 준법 가드

* **본문 캡션에는 구매 링크를 넣지 않는다.** 링크는 발행 후 **첫 댓글**에만 단다.
  - 인스타: `POST /{ig-media-id}/comments`
  - 페이스북: `POST /{post-id}/comments`
  - 둘 다 실패해도 발행 자체는 성공으로 두고 사유만 로그·리드에 남긴다.
* 첫 댓글 링크는 `core/store_links.py` 단일 소스 → 공식 홈페이지 + 카카오 쇼핑하기 + 쿠팡 + G마켓.
  **네이버 스마트스토어는 일시중지 윈도우에서 자동 제외**(2027-01-14까지 발행물에서 빠진다).
* 준법: `compliance_rules.json` 금지어·패턴(치료·완치·처방·특효·기적 …)을 최종 문자열에서 다시
  검사하고, 보조사료 고지문(`mandatory_disclaimers.b2c_dog`)을 카드·캡션·첫 댓글·피드 글에 넣는다.
* 브랜드 격리: 몬스멕타·에스앤제이·로타갈·베타콜·송아지·자돈·무료샘플 토큰이 한 글자라도 있으면
  발행 전에 예외로 중단한다(`assert_package_safe`).

## 4. 21일 중복 방지 가드

`core/static_post_rotation.py` + `marketing_factory/data/static_post_history.json`

* (테마 × 포맷 × 크리에이티브) 조합은 **최근 21일 안에 다시 쓰지 않는다.**
  같은 요일이 3주에 3번 돌아오므로 크리에이티브를 최소 4종 두어 매번 다른 각도가 나간다.
* 캡션 유사도(`SequenceMatcher`) 0.8 초과 → 다음 후보로 넘어간다.
* 카드 PNG 해시(sha256) 중복 → 다음 후보로 넘어간다.
* 이력은 워크플로 `actions/cache`로 보존된다(`marketing-ledger-` 복원 키).
  이력이 없으면(캐시 만료) 가드는 약해지지만 파이프라인은 그대로 돈다.

## 5. 이미지 공개 URL — 인스타 발행의 필수 조건

Meta Graph API는 이미지 바이너리를 받지 않고 **공개 HTTPS URL**만 받는다.
`core/image_hosting.py`가 아래 순서로 시도하고, 각 URL을 HEAD로 검증한 뒤에만 발행한다.

| 순위 | 경로 | 필요한 것 |
|---|---|---|
| 1 | `firebase_storage` | 기존 `PARVOGEL_FIREBASE_SA_BASE64` 서비스 계정 + Storage 버킷(공개 읽기). 버킷명은 `PARVOGEL_FIREBASE_STORAGE_BUCKET` 또는 `{project}.firebasestorage.app`/`.appspot.com` 자동 시도 |
| 2 | `github_branch` | `GITHUB_TOKEN`(contents: write) + `social-assets` 브랜치에 커밋 → `raw.githubusercontent.com` |
| 3 | `static_site` | `public/assets/social/...` 가 이미 parvogel.kr에 배포된 경우(수동 자산) |
| — | 실패 | 인스타는 `FAILED_NO_PUBLIC_IMAGE_URL`로 건너뛰고, 페이스북은 로컬 파일 업로드로 계속 발행 |

* `PARVOGEL_IMAGE_HOST=auto|firebase|github|static|off` 로 경로를 고정할 수 있다.
* 발행 실행에서 `IMAGE_HOSTING_UNAVAILABLE`이 뜨면 위 표의 1번 버킷을 만들거나
  `social-assets` 브랜치 push 권한을 주면 된다. 그때까지 인스타 정적 포스트만 빠지고
  릴스·유튜브·틱톡·페이스북은 정상 발행된다.

## 6. 워크플로 적용 (Pillow · 입력 · 아티팩트)

이 트랙은 `.github/workflows/marketing-factory.yml`에 3가지가 필요하다.

1. **Pillow 설치** — `pip install ... Pillow` (없으면 정적 트랙만 조용히 비활성되고 영상 파이프라인은 계속 돈다)
2. `workflow_dispatch` 입력 `post_type`(auto/reel/static) + `--post-type` 전달
3. 카드 아티팩트 업로드(`marketing_factory/output/social_cards/`), 정적 이력 캐시
   (`marketing_factory/data/static_post_history.json`), `SOCIAL_ASSET_REPO`/`GITHUB_TOKEN` 환경변수

GitHub App 권한(`workflows`) 때문에 이 PR은 워크플로 파일을 직접 수정하지 못했다.
아래 패치를 적용하면 된다.

```
git apply marketing_factory/docs/patches/2026-12-15-marketing-factory-static-post.patch
```

## 7. 테스트

```
python3 -m pytest marketing_factory/tests -q
python3 scripts/check_brand_isolation.py
```

`marketing_factory/tests/test_static_social_posts.py`가 로테이션·가드·카드 렌더·준법/링크 가드·
인스타 IMAGE/CAROUSEL·페이스북 사진/다중사진/텍스트/첫 댓글·이미지 호스팅 폴백을 검증한다.
