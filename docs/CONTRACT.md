# CONTRACT.md — API 계약 (단일 진실)

**소유: BE** · 프론트는 읽기만, 변경은 GitHub 이슈로 요청.

- Base URL: `EXPO_PUBLIC_API_URL` (예: `https://<api-domain>`). Mock과 실 API는 같은 외부 HTTPS 주소를 사용한다.
- 모든 필드 `snake_case`. 시각은 ISO8601 UTC (`2026-08-13T09:00:00Z`).
- 인증: `Authorization: Bearer <jwt>` (`/auth/device` 제외)
- 에러: `{"detail": {"code": "...", "message": "..."}}`

| 코드 | HTTP |
| --- | --- |
| `UNAUTHORIZED` | 401 |
| `NOT_FOUND` | 404 |
| `VALIDATION_ERROR` | 422 |
| `CONFLICT` | 409 |

## 엔드포인트 요약
| Method | Path | 설명 |
| --- | --- | --- |
| GET | `/health` | API 프로세스 liveness (`{ "status": "ok" }`, 인증·DB 검사 없음) |
| POST | `/auth/device` | 기기 UUID 로그인/가입 → JWT |
| GET | `/users/me` | 프로필 조회 |
| PATCH | `/users/me` | 프로필·baseline 수정 |
| POST | `/runs` | 러닝 업로드 (멱등) |
| GET | `/runs` | 목록 (페이지네이션) |
| GET | `/runs/{run_id}` | 상세 (samples/events 포함) |
| DELETE | `/runs/{run_id}` | 삭제 (hard delete, reports CASCADE) |
| POST | `/runs/{run_id}/report` | 분석 결과 리포트 생성 |
| GET | `/runs/{run_id}/report` | 리포트 조회 |
| GET | `/plans` | 기간별 계획 |
| POST | `/plans` | 계획 생성 |
| PATCH | `/plans/{plan_id}` | 수정·완료 처리 |
| DELETE | `/plans/{plan_id}` | 삭제 |
| GET | `/calendar` | 월별 계획+기록 통합 |
| GET | `/stats` | 누적 러닝 데이 · 요약 |

`/health`와 `/auth/device`만 공개 endpoint다. 나머지 endpoint는 OpenAPI에
`HTTPBearer` security requirement가 표시되어야 한다. 오류 응답은 상태 코드와
관계없이 공통 `detail.code`·`detail.message` 스키마를 사용하며, 요청·path·query
검증 실패 422도 같은 형태다.

---

## POST /auth/device
```json
// req
{ "device_uuid": "A1B2-C3D4" }
// res 200
{ "access_token": "eyJ...", "token_type": "bearer", "is_new_user": true }
```

- `device_uuid`는 trim 후 1~128자의 불투명 문자열로 취급한다. 플랫폼별 UUID 형식을 서버가 추측해 제한하지 않는다.
- 같은 `device_uuid`를 다시 보내면 기존 사용자를 사용하되 JWT는 매 요청 새로 발급한다.
- JWT는 `HS256`, `sub=<user.id>`, `iat`, `exp`를 사용하며 유효기간은 30일이다. refresh token은 없다.

## GET /users/me
```json
{
  "id": "uuid",
  "onboarded": true,
  "running_purpose": "COMPLETE",
  "experience_level": 0,
  "max_continuous_min": 10,
  "weekly_goal_count": 3,
  "baseline_cadence": 157,
  "name": "홍길동",
  "height_cm": 165, "weight_kg": 54.0,
  "birth_year": 2004, "birth_month": 5, "birth_day": 12,
  "gender": "F"
}
```
`PATCH /users/me` — `onboarded`를 제외한 위 필드 부분 수정. `baseline_cadence`는 초기 설정·수동 변경 외에, `POST /runs` 처리 중 `source=APP`이고 `is_analyzable=true`인 러닝의 `next_target_min/max` 중심값을 서버가 `round((min + max) / 2)`로 계산해 130~185 범위로 저장한다. 분석 불가·MANUAL 러닝은 갱신하지 않는다. POST 응답 필드는 변경하지 않는다.

`running_purpose`: `COMPLETE | HABIT | WEIGHT | FITNESS | PERFORMANCE`.

`name`, `birth_year`, `birth_month`, `birth_day`, `height_cm`, `weight_kg`, `gender`는
선택 프로필 필드이며 저장·응답에서 `null`을 허용한다. `birth_month`는 1~12,
`birth_day`는 1~31이다. `PATCH /users/me`는 이 필드들을 부분 수정할 수 있다.

확정 타입 규칙:

- `experience_level`의 non-null 값은 `0 | 1 | 2`다. 프로필 응답과 PATCH의 명시적 null은 허용한다.
- `weight_kg`는 JSON `number | null`이다. JSON 문자열은 허용하지 않으며 소수 첫째 자리까지다.

`onboarded`는 저장 컬럼이 아닌 서버 계산값이다. 다음 필드가 모두 `null`이 아니면 `true`다.
`running_purpose`, `experience_level`, `max_continuous_min`, `weekly_goal_count`, `baseline_cadence`.
선택 입력인 신체 정보는 계산에서 제외한다.

## POST /runs
사용자별 `(user_id, client_run_id)` 기준 멱등. 동일 사용자가 같은 값을 재요청하면 바디를 다시 적용하지 않고 기존 run을 200으로 반환한다. 최초 생성은 201이다.

```json
// req
{
  "client_run_id": "uuid-v4-from-device",
  "source": "APP",                       // APP | MANUAL
  "plan_id": null,
  "started_at": "2026-08-13T09:00:00Z",
  "ended_at":   "2026-08-13T09:20:30Z",
  "goal_type": "TIME",                   // TIME | DISTANCE
  "goal_value": 1200,                    // sec | meter
  "condition": 3,                        // 피곤함 1 / 보통 3 / 가벼움 5 (2·4 미사용)
  "target_cadence_min": 154, "target_cadence_max": 162,
  "final_target_min": 148,  "final_target_max": 156,
  "duration_sec": 1230,
  "distance_m": 2840,                    // GPS 미수신 시 null
  "avg_cadence": 156,
  "avg_pace_sec_per_km": 433,            // GPS 미수신 시 null
  "completed": true,
  "intervention_count": 2, "downshift_count": 1,
  "memo": null,
  "samples": [ { "t": 0, "c": 158, "p": 380, "d": 0 } ],
  "events":  [ { "t": 0, "type": "RUN_START", "payload": { "min": 154, "max": 162 } } ]
}
```
```json
// res 201 — rhythm_score/late_drop_rate/fatigue_index는 서버 계산
{
  "id": "uuid", "client_run_id": "...", "created_at": "...",
  "active_duration_sec": 1230,
  "is_analyzable": true, "analysis_limitation": null,
  "rhythm_score": 0.72, "late_drop_rate": 0.11, "fatigue_index": 0.34
}
```

`source: "MANUAL"` (수기 기록)은 `started_at`·`duration_sec`만 필수.
**`goal_type`/`goal_value`는 보내지 않는다** — 사후 기록에는 목표라는 개념이 없다 (`ERD.md` §5).
`completed`는 `true` 고정, `samples`/`events`·`target_*`·지표는 전부 `null`. 분석 결과 리포트도 생성하지 않는다.

### 유효 러닝·센서 품질

`source=APP`만 분석 대상 후보이다. 아래를 모두 만족하면 `is_analyzable=true`다.

1. pause를 제외한 활동 시간 `active_duration_sec >= 180`
2. 센서 샘플 커버리지 `valid_sample_count / expected_sample_count >= 0.70`

계산 규칙:

- `active_duration_sec = duration_sec - PAUSE~RESUME 구간 합`. 종료까지 RESUME이 없으면 RUN_END까지 pause로 본다.
- 러닝 저장 시 `active_duration_sec`를 정수로 저장하며, `POST /runs` 응답과 러닝 조회·통계 응답에서 반환한다.
- `source: "MANUAL"`은 이벤트가 없으므로 `active_duration_sec = duration_sec`이다.
- 항상 `active_duration_sec <= duration_sec`이다.
- `expected_sample_count = max(1, floor(active_duration_sec / 5))` (`ENGINE.md`의 5초 저장 주기 기준).
- 유효 샘플은 pause 구간 밖에 있고 `t`와 `c`가 유한한 수이며 `0 <= t <= duration_sec`, `c >= 0`인 샘플이다.
- 동일한 `t`가 여러 번 오면 하나만 센다. 커버리지는 최대 1로 clamp한다.
- `source=MANUAL`은 항상 `is_analyzable=false`이며 분석 제한 사유는 `MANUAL_RUN`이다.
- 3분·70% 미달이어도 러닝 저장은 성공한다. 지표와 리포트를 꾸며내지 않고 제한 사유를 반환한다.

`analysis_limitation` enum: `null | MANUAL_RUN | TOO_SHORT | INSUFFICIENT_SENSOR_DATA`.
두 조건이 함께 실패하면 `TOO_SHORT`를 우선한다.

`condition`은 APP 러닝에서 필수이며 `1 | 3 | 5`만 허용한다(피곤함 1 / 보통 3 / 가벼움 5).
MANUAL 러닝에서는 생략하거나 `null`이다. `samples`의 `t`, `c`, `p`는 정수이고 `d`는
GPS 누락 시 `null`을 허용하는 숫자다.

유효 러닝이어도 LDR은 `ENGINE.md` §12에 따라 6분 미만 또는 유효 샘플 30개 미만이면 `null`이다.
이 경우 RS는 계산할 수 있지만 FI는 `null`이며 리포트 `limitation`에 사유를 표시한다.

## GET /runs?limit=20&cursor=
```json
{
  "items": [ { "id": "uuid", "started_at": "...", "duration_sec": 1230, "active_duration_sec": 1230, "distance_m": 2840,
               "avg_cadence": 156, "completed": true, "source": "APP",
               "rhythm_score": 0.72, "has_report": true } ],
  "next_cursor": null
}
```

## GET /runs/{run_id}
`POST /runs` 요청 바디 + 서버 계산 지표 전체 + `report`(있으면).

## POST /runs/{run_id}/report
리포트는 **서버의 규칙 기반 로직으로만** 만든다(`server/app/services/fallback.py`). 외부 AI 모델은 호출하지 않는다.
새로 만들 때와 기존 리포트를 재조회할 때 모두 200을 반환한다. 이미 리포트가 있으면 다시 만들지 않는다.
`source=MANUAL`은 422 `VALIDATION_ERROR`, 분석 불가 APP 러닝은 수치를 꾸미지 않은 리포트를 200으로 반환한다.

- `is_fallback`은 새로 만드는 리포트에서 **항상 `true`**, `model`은 **항상 `null`**이다.
  필드는 앱 호환을 위해 남겨 둔다. 해커톤 기간에 LLM으로 만든 리포트가 DB에 남아 있으면 그 행만 `false`/모델명을 그대로 돌려준다.
- 규칙 기반 리포트는 `hypothesis`·`recovery_note`를 채우지 않는다(`null`). 필드는 nullable로 유지한다.

```json
{
  "id": "uuid", "run_id": "uuid",
  "verdict": "초반 과속 없이 안정적으로 완주한 러닝이에요",
  "evidence": [
    "안정 구간 72% (886초)",
    "후반 리듬 하락 11%",
    "개입 2회, 목표 하향 없음"
  ],
  "hypothesis": null,
  "prescription": "다음 러닝에서는 시작 5분 동안 현재보다 낮은 리듬을 유지해 보세요",
  "next_goal_text": "다음 목표: 18분 완주, 리듬 157",
  "next_target_min": 153, "next_target_max": 161,
  "recovery_note": null,
  "limitation": null,
  "metrics": { "rhythm_score": 0.72, "late_drop_rate": 0.11,
               "fatigue_index": 0.34, "in_range_sec": 886 },
  "is_fallback": true, "model": null, "created_at": "..."
}
```

### 출력 필드 7개 (리포트 본문은 이 표가 전부)
| 필드 | 타입 | 내용 | 필수 |
| --- | --- | --- | --- |
| `verdict` | `string` | 한 줄 판정 — 가장 중요한 **관찰** | **필수** |
| `evidence` | `string[]` | 근거로 쓴 **핵심 수치 1~3개** | **필수** (1~3개) |
| `hypothesis` | `string \| null` | 가능한 원인 — **관찰과 구분된 가설** | nullable |
| `prescription` | `string \| null` | 다음 러닝에서 실천할 한 가지 | nullable |
| `next_goal_text` | `string` | 다음 목표 문장 | **필수** |
| `next_target_min` / `max` | `int` | 다음 목표 케이던스 범위 | **필수** |
| `recovery_note` | `string \| null` | 일반적·**비의료성** 회복 안내 | nullable |
| `limitation` | `string \| null` | 데이터 누락·품질 저하 고지 | nullable |

> 다른 문서에서 *"6요소"*로 부르던 것과 같은 대상이다. **실제 필드는 위 7개(+`next_target_*`)**이고,
> `신뢰도`라는 이름은 쓰지 않는다 — 필드명은 `limitation` 하나뿐이다.
> 리포트 로직을 바꿀 때 이 표 외의 필드를 추가하지 않는다. 저장 전 검증은 `server/app/services/report_validation.py`가 한다.

- **표현 원칙**: *"~때문이다"* 금지, *"~의 영향일 수 있어요"*로 가설임을 명시.
  의료 진단·통증 원인·치료 처방은 생성하지 않는다. 사용자를 비난하거나 성과를 과장하지 않는다.
- `limitation`은 GPS 미수신, 6분 미만 러닝, 센서 샘플 70% 미달 시 **반드시 채운다.**
  수치가 부족하면 분석을 꾸며내지 않고 여기에 사유를 적는다.
- 폴백(`is_fallback: true`)일 때는 `verdict` `evidence` `next_*`만 채우고
  `hypothesis` `recovery_note`는 `null`로 둔다. 룰베이스로 가설을 지어내지 않는다.

**다음 목표 추천 전용 API는 없습니다.** 이 응답에 포함.

## /plans
```json
// POST req
{ "planned_date": "2026-08-15", "goal_type": "DISTANCE", "goal_value": 5000,
  "target_cadence": 157, "title": "저녁 5km", "memo": "천천히 이어가기" }
// res / GET item
{ "id": "uuid", "planned_date": "2026-08-15", "goal_type": "DISTANCE", "goal_value": 5000,
  "target_cadence": 157, "title": "저녁 5km", "memo": "천천히 이어가기",
  "status": "PLANNED", "run_id": null }
```
`POST /plans`는 201, `PATCH /plans/{plan_id}`는 수정된 item을 200으로 반환한다.
`GET /plans?from=2026-08-01&to=2026-08-31`는 `{ "items": [ ... ] }`를 반환한다.
`PATCH`로 `status`(`PLANNED|DONE|SKIPPED`)·목표·`target_cadence`·`title`을 수정한다.
`target_cadence`는 `null` 또는 130~185의 정수이고, `title`은 `null`을 허용한다.

`status` 컬럼은 유지하지만 `GET /plans`와 `GET /calendar`의 응답 status는 조회 시
파생 계산한다. `PATCH`로 사용자가 직접 지정한 `DONE`·`SKIPPED`는 저장값을 우선한다.
그 외에는 다음 순서를 적용한다.

1. 연결된 러닝이 있으면 `DONE`
2. 연결된 러닝이 없고 `planned_date`가 KST 오늘보다 이르면 `SKIPPED`
3. 그 외에는 `PLANNED`

계획 상태를 자정에 갱신하는 배치·cron은 두지 않는다. `POST /plans`와
`PATCH /plans/{plan_id}`의 응답은 저장된 status를 반환하며, 파생 status는 위 GET
응답에만 적용한다.

- 사용자별 하루 계획은 최대 1개다. 같은 날짜에 생성하면 409 `CONFLICT`를 반환한다.
- 계획 하나에는 최대 1개의 러닝만 연결할 수 있다. 이미 연결된 계획을 다른 러닝에 지정하면 409 `CONFLICT`다.
- 연결된 러닝이 생성되면 계획 상태를 같은 트랜잭션에서 `DONE`으로 변경한다.
- 계획 삭제 시 연결된 러닝은 유지되고 `run.plan_id`만 `null`이 된다.

## GET /calendar?year=2026&month=8
```json
{
  "days": [
    { "date": "2026-08-11", "plan": null,
      "runs": [ { "id": "uuid", "source": "APP", "duration_sec": 1230, "completed": true } ] },
    { "date": "2026-08-15",
      "plan": { "id": "uuid", "status": "PLANNED", "goal_type": "DISTANCE", "goal_value": 5000,
                "target_cadence": 157, "title": "저녁 5km" },
      "runs": [] }
  ]
}
```

- 캘린더 날짜 경계는 `Asia/Seoul`을 사용한다. `started_at`은 UTC로 저장하되 KST 날짜로 묶는다.
- 계획과 러닝이 모두 없는 날짜는 응답에서 생략하고, 날짜와 러닝은 오래된 순으로 정렬한다.

## GET /stats
```json
{
  "total_run_days": 10,        // 앱+수기, 하루 1회만 카운트
  "dalli_days": 5,             // 앱 측정만
  "this_month_days": 8,
  "this_week_count": 1,
  "next_milestone": 20,
  "recent_run": { "id": "uuid", "date": "2026-08-11", "duration_sec": 1200, "active_duration_sec": 1200, "completed": true }
}
```

- 통계 날짜 경계는 `Asia/Seoul`이다.
- 주간은 월요일 00:00부터 다음 월요일 00:00 전까지이며, `this_week_count`는 고유 러닝 날짜 수다.
- 저장된 APP/MANUAL 러닝은 `completed`와 관계없이 포함한다.
- `next_milestone`은 현재 누적 러닝일보다 큰 다음 10일 단위 값이다. 최대 단계는 두지 않는다.

---

## 변경 절차
1. 프론트가 GitHub 이슈로 요청 (필요한 필드 + 이유)
2. BE가 이 문서 수정 → FastAPI 스키마 반영 → push + 팀 알림
3. 프론트가 `npx openapi-typescript ... -o app/src/types/api.ts` 재생성

**필드 삭제·이름 변경은 팀 알림 필수.** 추가는 자유.

---

## 확정 결정 기록 (2026-08-14)

| 항목 | 확정 |
| --- | --- |
| 온보딩 여부 | 저장하지 않고 필수 프로필 5개로 서버 계산 |
| 러닝 목적 | `users.running_purpose`에 enum으로 저장 |
| 계획 개수 | 사용자별 날짜당 최대 1개 |
| 계획 연결 | 계획당 러닝 최대 1개, 연결 시 `DONE` |
| 러닝 멱등 | `(user_id, client_run_id)` unique, 재전송 200 |
| 리포트 멱등 | run당 1개, 재호출 시 기존 응답 200 |
| 유효 러닝 | APP + 활동 3분 이상 + 5초 기대 샘플의 70% 이상 |
| 중복 오류 | 정상 멱등 재전송은 오류 아님. 자원 충돌만 409 `CONFLICT` |
| JWT | HS256, `sub/iat/exp`, 30일, refresh 없음 |
| 캘린더·통계 날짜 | `Asia/Seoul` 날짜 경계 |
| 주간 집계 | 월요일 시작, 고유 러닝 날짜 수 |
| 통계 포함 러닝 | 저장된 APP/MANUAL 전체(미완료 포함) |
| 다음 마일스톤 | 누적보다 큰 다음 10일 단위, 최대 없음 |
