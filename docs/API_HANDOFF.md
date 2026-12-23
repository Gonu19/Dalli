# API_HANDOFF.md — 프론트 전달용 API 명세

> 사람이 읽는 단일 진실은 [`CONTRACT.md`](CONTRACT.md), DB 단일 진실은 [`ERD.md`](ERD.md)다.
> 이 문서는 프론트 연동을 위한 요약본이며 충돌 시 `CONTRACT.md`가 우선한다.

## 1. 공통 규칙

- Base URL: `EXPO_PUBLIC_API_URL`. EC2 Mock과 실 API는 같은 외부 HTTPS 주소를 사용한다.
- JSON: `snake_case`
- 시각: ISO8601 UTC
- 인증: `/auth/device`를 제외하고 `Authorization: Bearer <access_token>` 필수
- 오류 바디: `{ "detail": { "code": "...", "message": "..." } }`
- `null`은 계산 불가 또는 선택 입력 없음이다. 프론트에서 0으로 바꾸지 않는다.
- 목 데이터: [`mock-data/api-fixtures.json`](mock-data/api-fixtures.json)

## 2. 프론트가 알아야 할 확정 사항

| 주제 | 계약 |
| --- | --- |
| 온보딩 | `GET /users/me`의 서버 계산값 `onboarded`로 분기 |
| 러닝 목적 | `COMPLETE \| HABIT \| WEIGHT \| FITNESS \| PERFORMANCE` |
| 컨디션 | 피곤함 `1`, 보통 `3`, 가벼움 `5` |
| 러닝 업로드 | 같은 `client_run_id` 재전송 가능. 최초 201, 기존 데이터 200 |
| 리포트 생성 | 정상·fallback·기존 리포트 재요청 모두 200 |
| 분석 불가 | 러닝은 저장된다. 지표는 `null`, 사유는 `analysis_limitation`/리포트 `limitation` |
| 계획 | 사용자별 날짜당 1개, 계획당 연결 러닝 1개 |
| 수기 기록 | 목표·케이던스·samples/events·AI 리포트 없음 |
| 삭제 | 러닝 hard delete, 연결 report cascade 삭제 |

### 기존 앱 enum 마이그레이션

- 기존 `FINISH`는 `COMPLETE`로 변경한다.
- 기존 `RECORD`는 `PERFORMANCE`로 변경한다.
- 서버와 fixture는 이전 enum을 호환 값으로 받지 않는다. 프론트 상수·로컬 저장값·요청 바디를 함께 변경한다.

### 앱 시작·온보딩 순서

1. 저장된 JWT가 없으면 `POST /auth/device`
2. JWT 저장 후 `GET /users/me`
3. `onboarded=false`면 온보딩으로 이동
4. 온보딩 완료 시 `running_purpose`를 포함해 `PATCH /users/me`
5. PATCH 응답의 `onboarded=true` 확인 후 홈으로 이동

로컬 온보딩 완료 플래그는 화면 작성 중 임시 상태로만 사용할 수 있으며 최종 분기의 단일 진실은 서버 응답이다.

## 3. 엔드포인트

| Method | Path | 인증 | 성공 | 프론트 사용처 |
| --- | --- | --- | --- | --- |
| POST | `/auth/device` | X | 200 | 앱 시작 |
| GET | `/users/me` | O | 200 | 온보딩 분기·설정 |
| PATCH | `/users/me` | O | 200 | 온보딩 완료·설정·baseline 확정 |
| POST | `/runs` | O | 201/200 | 앱 러닝·수기 기록 저장 |
| GET | `/runs?limit=&cursor=` | O | 200 | 분석 목록·최근 러닝 |
| GET | `/runs/{run_id}` | O | 200 | 러닝 상세 |
| DELETE | `/runs/{run_id}` | O | 204 | 기록 삭제 |
| POST | `/runs/{run_id}/report` | O | 200 | 리포트 생성·기존 조회 |
| GET | `/runs/{run_id}/report` | O | 200 | 저장된 리포트 조회 |
| GET | `/plans?from=&to=` | O | 200 | 홈·기록 |
| POST | `/plans` | O | 201 | 계획 생성 |
| PATCH | `/plans/{plan_id}` | O | 200 | 수정·완료·건너뜀 |
| DELETE | `/plans/{plan_id}` | O | 204 | 계획 삭제 |
| GET | `/calendar?year=&month=` | O | 200 | 기록 캘린더 |
| GET | `/stats` | O | 200 | 홈·기록 요약 |

요청·응답의 전체 필드와 enum은 `CONTRACT.md`를 따른다.

## 4. 상태 코드 처리

| HTTP | code | 프론트 처리 |
| --- | --- | --- |
| 401 | `UNAUTHORIZED` | 토큰 삭제 후 `/auth/device` 한 번 재시도 |
| 404 | `NOT_FOUND` | 해당 리소스가 삭제됐음을 표시하고 목록 갱신 |
| 409 | `CONFLICT` | 같은 날짜 계획 또는 이미 연결된 계획 안내 |
| 422 | `VALIDATION_ERROR` | `detail.message` 표시, 입력값 보존 |
| 200 + `is_fallback=true` | 오류 아님 | 폴백 리포트를 그대로 표시 |

## 5. 목 데이터 키

`api-fixtures.json`은 아래 시나리오를 한 파일에 제공한다.

- `requests.auth_device`, `requests.patch_user_onboarding`, `requests.create_app_run_minimum_analyzable`, `requests.create_manual_run`, `requests.create_plan`
- `auth.new_user`, `auth.existing_user`
- `users.not_onboarded`, `users.onboarded`
- `runs.created`, `runs.idempotent`, `runs.list`, `runs.detail`, `runs.too_short`, `runs.manual`
- `reports.normal`, `reports.fallback`, `reports.insufficient_data`
- `plans.list`, `plans.created`
- `calendar.month`
- `stats.with_history`, `stats.empty`
- `errors.unauthorized`, `errors.not_found`, `errors.conflict`, `errors.validation`

목 응답에는 `status`와 `body`가 들어 있다. `204` 응답은 body가 없다.
실제 API가 구현되면 FastAPI `/openapi.json`으로 타입을 재생성하고 이 fixture와 계약 테스트를 맞춘다.

## 6. 프론트 체크리스트

- [ ] 토큰을 저장하고 모든 보호 API에 Bearer 헤더를 붙인다.
- [ ] `onboarded=false`면 온보딩으로 이동한다.
- [ ] `rhythm_score`, `late_drop_rate`, `fatigue_index`, GPS 값의 `null`을 처리한다.
- [ ] `is_fallback=true`를 네트워크 오류 화면으로 취급하지 않는다.
- [ ] 수기 기록 요청에 목표나 센서 필드를 보내지 않는다.
- [ ] 업로드 실패 시 같은 `client_run_id`로 재시도한다.
- [ ] 409 계획 충돌을 중복 생성 성공으로 오인하지 않는다.
- [ ] OpenAPI 타입은 자동 생성하고 수동 수정하지 않는다.

## 7. 화요일 전후 연결 방식

화요일 전에는 PostgreSQL·OpenAI에 연결하지 않고 EC2에서 `server/app/mock_main.py`를
Nginx 뒤에 실행한다. FE에는 외부에서 응답하는 HTTPS Base URL 하나만 전달하며,
`EXPO_PUBLIC_API_URL`은 Mock에서 실 API로 전환할 때 변경하지 않는다.

EC2 접근 권한이 제공되기 전 로컬 확인에만
`EXPO_PUBLIC_API_URL=http://<PC-LAN-IP>:8001`을 임시로 사용할 수 있다. 이 주소는
프론트 통합용 확정 Base URL이 아니다.

화요일부터는 다음 순서로 전환한다.

1. 실제 FastAPI의 인증·사용자·러닝 API와 PostgreSQL 연결
2. fixture와 실서버 응답 계약 비교
3. Nginx의 외부 HTTPS 주소는 유지하고 내부 업스트림을 실 API로 전환
4. 폴백 리포트 검증
5. 마지막으로 OpenAI를 연결하고 timeout 시 폴백 200 재검증

Mock 전용 `X-Mock-Scenario: normal | fallback | insufficient_data` 헤더는 실서버에 보내지 않는다.

## 8. OpenAPI 타입 생성

타입 생성의 입력은 실행 중인 실제 FastAPI의 `/openapi.json`이다. 먼저 서버가
`http://localhost:8000`에서 실행 중이고 `GET /openapi.json`이 200인지 확인한다.

저장소 루트(`Dalli/`)에서 프론트 담당자가 다음 명령을 실행한다.

```bash
npx openapi-typescript http://localhost:8000/openapi.json -o app/src/types/api.ts
```

예상 결과는 `app/src/types/api.ts`가 현재 OpenAPI의 `paths`와 `components` 타입으로
재생성되는 것이다. 이 파일은 자동 생성물이므로 직접 편집하지 않는다. 생성 후에는
`git diff -- app/src/types/api.ts`로 변경 내용을 확인하고 프론트 담당자가 소유권
범위에서 반영한다.

백엔드 계약 검증에서는 실제 파일을 덮어쓰지 않는다. 임시 디렉터리에 출력해 명령의
종료 코드가 0인지, 생성물에 `/auth/device`, `/runs`, `/plans`, `/calendar`, `/stats`와
핵심 schema가 포함되는지만 확인한 뒤 임시 파일을 폐기한다. 프로젝트에 도구가
설치되어 있으면 해당 버전을 우선 사용하고, 없으면 `npx`가 임시로 내려받은 버전을
사용한다. 이를 위해 최초 실행 시 npm registry 네트워크 접근이 필요할 수 있다.

## 9. 현재 백엔드·fixture·Mock 상태

### 상태 코드·OpenAPI 확인

- 실제 FastAPI `POST /runs/{run_id}/report`는 규칙 기반 리포트 생성과
  기존 리포트 재요청 모두 `200`이다(외부 AI 호출 없음, `is_fallback: true`). `GET /runs/{run_id}/report`도 성공 시 `200`이다.
- 실제 FastAPI `POST /runs`만 최초 생성 `201`, 동일 사용자·`client_run_id` 재요청
  `200`이다. report POST의 규칙과 섞지 않는다.
- report 라우터의 POST 성공 코드는 `200` 하나이며, 관련 테스트가 `200`·인증·not
  found·validation 응답을 확인한다. run 테스트는 최초 `201`·재요청 `200`을 확인한다.
- 전체 계약·응답 필드·enum·nullable 규칙은 [`CONTRACT.md`](CONTRACT.md)가 우선한다.

### Alembic·Seed

- `server/`에서 확인한 `alembic history`는
  `0001_initial_schema -> 5675c9406342`이며, `alembic heads`의 단일 head는
  `5675c9406342`다.
- 로컬 실행 절차는 `server/README.md`를 따른다. migration은 `alembic upgrade head`로
  별도 실행하고, 이번 문서 정리에서는 migration 파일을 수정하거나 DB에 적용하지
  않았다.
- Seed 실행 위치는 `server/`이며 명령은 `python -m app.seed`다. `.env`의
  `APP_ENV=development` 또는 `APP_ENV=test`에서만 실행할 수 있고, 실행 전 현재
  Alembic head를 요구한다. 운영·공유 DB에서는 실행하지 않는다.

### fixture·Mock 지원 범위와 차이

- [`api-fixtures.json`](mock-data/api-fixtures.json)의 report `normal`, `fallback`,
  `insufficient_data`는 모두 `200`이며, 각각 `is_fallback`과 `limitation` 규칙을
  반영한다. run `created`는 `201`, `idempotent`는 `200`이다.
- `server/app/mock_main.py`는 보호 endpoint의 Bearer 인증, run의 메모리 기반
  `client_run_id` 멱등성, report의 정상/fallback/insufficient_data 시나리오와
  저장 후 재조회 동작을 지원한다. `X-Mock-Scenario`는 Mock 전용이며 production
  요청에는 사용하지 않는다.
- 다음은 현재 Mock의 제한이며 이번 범위에서는 코드를 수정하지 않았다
  (`fixture/Mock 결함`): 저장되지 않은 report의 GET을 실제 API의 `404` 대신 normal
  fixture `200`으로 반환하고, 요청의 전체 필드·enum·nullable 검증과 404/409 등 모든
  backend 오류 경로를 완전히 재현하지 않는다. 실 API 검증 결과로 오인하지 않는다.
