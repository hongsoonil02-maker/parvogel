# 브랜드 격리 (파보겔 ↔ 퀀트랩) 운영 규칙

파보겔(한국아그로)과 퀀트랩(100-Bagger)은 같은 소유자의 자산이지만 **공개 채널은 절대 섞지 않는다.**
특히 블루스카이는 퀀트랩의 개인 계정(`hongsoonil02.bsky.social`, 표시명 "Quant Lab")이
이미 매일 퀀트 글을 올리고 있어, 파보겔 광고가 여기로 나가면 곧바로 교차오염이 된다.

## 단일 기준(source of truth)

`marketing_factory/config/brand_isolation_registry.json`

- `policy.bluesky_handle_denylist` — 파보겔 트랙이 쓰면 안 되는 블루스카이 핸들/토큰
- `two_track_channels.TRACK_1_QUANT_LAB` — 퀀트랩 계정(블루스카이 포함)
- `two_track_channels.TRACK_2_PARVOGEL_AGRO` — 파보겔 계정. `channels.bluesky.handle` 이 파보겔 전용 핸들

## 코드에서의 차단 (하드 가드)

`marketing_factory/adapters/bluesky_adapter.py`

- `BLUESKY_HANDLE` 이 `hongsoonil02.bsky.social` 이거나 `100bagger` / `quantlab` 토큰을 포함하면
  (대소문자·`-`/`_`/`.`/공백 무시) **AT Protocol 로그인 전에** 차단하고 `False`를 돌려준다.
  `last_result = {"blocked": true, "reason": ...}` 로 남고, 로그에 `[BLOCKED]` 가 찍힌다.
- `validate_config()` 도 같은 가드를 먼저 통과해야 `True` 를 돌려주므로, 발행 루프에서
  `NOT CONFIGURED` 로 건너뛴다.
- 코드 상수(`FORBIDDEN_HANDLES`, `FORBIDDEN_HANDLE_TOKENS`)는 최소선이고, 레지스트리의
  금지 목록은 **추가**만 된다(레지스트리로 코드 상수를 풀 수 없다).

## 파보겔 블루스카이 계정 준비

1. 블루스카이에서 파보겔 전용 계정을 만든다(현재 핸들 미개설 → 레지스트리 `handle_status: NOT_CREATED`).
2. App Password 발급 후 GitHub Secrets `BLUESKY_HANDLE` / `BLUESKY_PASSWORD` 를 교체한다.
   - 기존 시크릿이 퀀트랩 핸들이면 어댑터가 `[BLOCKED]` 로 막고 발행하지 않는다.
3. 핸들이 레지스트리의 `@parvogel.official` 과 다르면 `[WARN]` 만 찍고 진행한다(파보겔 전용 계정이면 허용).

## 검사 실행

```bash
python3 scripts/check_brand_isolation.py          # 사이트 토큰 + 블루스카이 채널/ .env 프리플라이트
python3 -m pytest marketing_factory/tests/test_bluesky_brand_isolation.py -q
```

`.github/workflows/marketing-factory.yml` 이 매일 실행 전에 위 두 가지를 먼저 돌린다.
`.env` 는 시크릿으로 그 단계 이후에 만들어지므로, CI 프리플라이트는 저장소(레지스트리·사이트)만 검사하고
시크릿 값 검사는 어댑터의 런타임 가드가 담당한다.
