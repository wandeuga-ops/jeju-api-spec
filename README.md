# 제주 관광 대시보드 추가 API 스펙 3개

1차 프로젝트 [jeju-weather-tourism](https://github.com/hmk789753-dev/jeju-weather-tourism)에 있으면 좋을 API를 상상해서 만든 스펙입니다. 수업 연습용이며 실제 기관의 서비스가 아닙니다.

## 왜 이 3개인가

주 사용자는 제주 관광 정책과 홍보를 맡는 **기관 담당자**입니다. 1차 프로젝트의 API는 모두 조회(`GET`)라서, 담당자가 직접 등록하는 기능을 더했습니다.

1. **담당자 가입**: 기관 직원을 구분한다.
2. **붐빔 알림 등록**: 붐빌 달을 미리 알고 교통, 안내 인력, 분산 홍보를 준비한다.
3. **데이터 이상 신고**: 정책 판단에 쓰는 숫자가 이상하면 알린다.

## 스펙 표

### 1. 담당자 가입

| 항목 | 내용 |
|---|---|
| 메서드·URI | `POST /api/users` |
| 요청 규칙 | `email`: 이메일 형식<br>`password`: 8~64자<br>`name`: 2~20자<br>`organization`: 2~50자 |
| 인증 | 필요 없음 |
| 권한 | 누구나. 가입하면 항상 `staff`(일반 담당자)가 된다 |
| 성공 응답 | `201` + `id`, `email`, `name`, `organization`, `role`, `created_at` |
| 에러 | `409` 이미 가입한 이메일<br>`422` 요청 규칙 위반, 모르는 필드 |

```json
// 요청
{ "email": "staff@example.com", "password": "jeju-pass-2026", "name": "김담당", "organization": "제주 관광 기관" }

// 응답 201
{ "id": 1, "email": "staff@example.com", "name": "김담당", "organization": "제주 관광 기관", "role": "staff", "created_at": "2026-12-30T15:20:34+09:00" }
```

### 2. 붐빔 알림 등록

| 항목 | 내용 |
|---|---|
| 메서드·URI | `POST /api/alerts` |
| 요청 규칙 | `target_month`: `YYYY-MM`, 다음 달부터 3개월 안<br>`threshold_pct`: 정수, 5~50. 안 보내면 5 |
| 인증 | 필요 (`Authorization: Bearer <토큰>`) |
| 권한 | 로그인한 담당자 모두. 본인 알림으로만 등록된다 |
| 성공 응답 | `201` + `id`, `target_month`, `threshold_pct`, `created_at` |
| 에러 | `401` 로그인 안 함<br>`409` 같은 달, 같은 기준의 알림이 이미 있음<br>`422` 요청 규칙 위반, 3개월 밖의 달 |

```json
// 요청
{ "target_month": "2027-02", "threshold_pct": 10 }

// 응답 201
{ "id": 1, "target_month": "2027-02", "threshold_pct": 10, "created_at": "2026-12-30T15:20:34+09:00" }
```

**붐빔 기준은 1차 프로젝트의 기관 브리핑(`GET /api/briefing`)과 같습니다.** 화면과 알림이 서로 다른 말을 하지 않게 하려는 것입니다.

- `threshold_pct`는 예측한 달의 하루 평균 입도객이 평소(최근 3년 하루 평균)보다 몇 % 이상 많으면 알릴지입니다.
- 브리핑이 5% 이상을 "붐빔"으로 표시해서 최솟값과 기본값을 5로 정했습니다.
- 최댓값은 50입니다. 1차 프로젝트 자료에서 2025년의 가장 붐빈 달이 가장 한산한 달의 1.47배라서, 그보다 큰 값은 울릴 일이 거의 없습니다.
- 3개월은 입도객 예측 범위(`GET /api/forecast/visitors`)와 맞췄습니다.

### 3. 데이터 이상 신고

| 항목 | 내용 |
|---|---|
| 메서드·URI | `POST /api/data-issues` |
| 요청 규칙 | `category`: `입도객`, `소비`, `날씨`, `지역`, `관광지` 중 하나<br>`year_month`: `YYYY-MM`, 2020-01~2026-10<br>`title`: 5~50자<br>`description`: 10~500자 |
| 인증 | 필요 (`Authorization: Bearer <토큰>`) |
| 권한 | 로그인한 담당자 모두. 신고자는 서버가 토큰을 보고 기록한다 |
| 성공 응답 | `201` + `id`, 요청한 4개 값, `status`(`접수`), `reporter_id`, `created_at` |
| 에러 | `401` 로그인 안 함<br>`409` 같은 분야, 달, 제목으로 이미 신고함<br>`422` 요청 규칙 위반, 모르는 필드 |

```json
// 요청
{ "category": "소비", "year_month": "2026-03", "title": "외국인 소비 급증 확인 요청", "description": "2026년 3월부터 외국인 관광 소비가 약 1.8배로 늘었습니다." }

// 응답 201
{ "id": 1, "category": "소비", "year_month": "2026-03", "title": "외국인 소비 급증 확인 요청", "description": "2026년 3월부터 외국인 관광 소비가 약 1.8배로 늘었습니다.", "status": "접수", "reporter_id": 1, "created_at": "2026-12-30T15:20:34+09:00" }
```

예시는 1차 프로젝트의 [이슈 14번](https://github.com/hmk789753-dev/jeju-weather-tourism/issues/14)에서 가져왔습니다. 자료 기간은 1차 프로젝트 화면의 기간과 같습니다.

**화면 표시 규칙:** `title`과 `description`은 사용자가 쓴 글이라 HTML 태그가 들어올 수 있습니다. API는 받은 그대로 저장하고, 화면은 `innerHTML`이 아니라 `textContent`로 글자만 보여 줍니다(XSS 방지). 가입의 `name`과 `organization`도 같습니다.

### 공통 에러 모양

```json
{ "code": "VALIDATION_ERROR", "message": "입력값이 올바르지 않습니다", "trace_id": "3b7f92f4" }
```

`trace_id`로 서버 로그에서 그 요청을 찾을 수 있습니다.

## 스키마

| API | 요청용 | 응답용 |
|---|---|---|
| 담당자 가입 | `UserCreate` | `UserOut` |
| 붐빔 알림 등록 | `AlertCreate` | `AlertOut` |
| 데이터 이상 신고 | `DataIssueCreate` | `DataIssueOut` |

- 요청용 3개에는 모두 `extra="forbid"`가 적용됩니다. 가입할 때 `"role": "admin"`을 넣으면 422로 거절합니다.
- 응답용 `UserOut`에는 `password`와 `password_hash`가 없습니다.
- FastAPI의 기본 422 응답에는 입력값이 그대로 들어가 비밀번호가 보일 수 있습니다. 그래서 에러 응답과 로그에 입력값을 넣지 않게 바꿨습니다.

## 테스트 10개

과제 기준 9개에 중복 신고 1개를 더했습니다.

| API | 정상 | 틀린 요청 1 | 틀린 요청 2 |
|---|---|---|---|
| 담당자 가입 | 201, 비밀 값 없음 | `role`을 직접 보냄 → 422 | 짧은 비밀번호 → 422, 응답에 비밀번호 없음 |
| 붐빔 알림 등록 | 201 | 로그인 안 함 → 401 | 기준 3% → 422 |
| 데이터 이상 신고 | 201, 상태는 `접수` | 없는 분야 `맛집` → 422 | 자료에 없는 달 `2019-12` → 422 |

추가: 같은 신고를 두 번 보냄 → 409, 한 건만 저장

## 실행 방법

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest -v
```

서버를 켜서 직접 해 보려면 시험용 토큰을 정한 뒤 실행합니다. http://127.0.0.1:8000/docs 의 **Authorize**에 같은 토큰을 넣습니다.

```powershell
$env:DEMO_TOKEN = "원하는-시험용-글자"
.venv\Scripts\python -m uvicorn main:app --reload
```

## 이번에 하지 않은 것

- **로그인 API**: 토큰 발급은 범위에서 뺐습니다. 지금은 시험용 토큰만 씁니다.
- **실제 기관 직원인지 확인**: 지금은 누구나 가입할 수 있습니다.
- **알림 발송**: 등록까지만 합니다.
- **DB 저장**: 메모리에만 저장해서 서버를 끄면 사라집니다.
- **`403`**: 세 API에는 관리자만 쓰는 기능이 없어 넣지 않았습니다.

## 팀 검증 체크리스트

- [ ] 표의 6칸이 다 채워졌나?
- [ ] 메서드가 기능과 맞나?
- [ ] 요청 규칙의 범위, 길이, 형식이 알맞나?
- [ ] 인증과 권한 설명이 맞나?
- [ ] 빠진 에러가 없나?
- [ ] 응답에 비밀 값이 없나?
