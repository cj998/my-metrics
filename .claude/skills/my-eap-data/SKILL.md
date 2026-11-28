---
name: my-eap-data
description: "EAP(임직원 심리상담 지원) 운영 데이터 분석 컨텍스트. data/*.parquet 6개 테이블(clients · counselors · requests · appointments · satisfaction · inquiries)을 DuckDB로 조회할 때의 테이블 구조, 관계, 함정, 그리고 확정된 이용률(utilization) 정의와 그 결정 Q&A를 담는다. 이 폴더 데이터로 (1) 이용률을 세거나 설명할 때, (2) 고객사 · 신청 · 회차를 조인하는 SQL을 쓸 때, (3) 새 지표를 정의하며 이미 정한 규칙(계약기간 · 특강 · 분모)을 맞춰야 할 때 쓴다."
---

# EAP 운영 데이터 분석

기업에 임직원 심리상담 · 심리검사 · 특강을 제공하는 EAP 운영사의 **합성 데이터**다 (수업용, 실제 회사와 무관).
기간은 2024-07-01 ~ 2025-12-31. 데이터는 고정되어 있고 갱신되지 않는다.

## 먼저 지킬 것

- 지표를 세 달라는 요청을 받으면 **먼저 `metrics/` 의 정의서를 찾아 읽고 그대로 센다.** 답의 첫 줄에 따른 정의서 id 를 적는다. (`CLAUDE.md` 규칙)
- 정의서가 없는 지표는 세지 말고, 정해야 할 가정(분모 · 기간 · 제외)을 먼저 묻는다.
- 정의서는 다섯 개다 (`metrics/index.json`):
  - `utilization`(이용률) · `wait_days`(대기일) · `satisfaction`(만족도) · `satisfaction_response_rate`(만족도 응답률) · `no_show_rate`(노쇼율) — 모두 완성
  - 대기일은 평균을 쓴다. 중앙값은 이상치 확인용이다.
  - 최소 표본: 새 지표들은 분모 1 이하는 버림(`min_sample.value = 2`), 이용률은 분모 0 이하 숨김(`value = 1`).
  - 만족도는 평균 점수를 유지한다. 사용자는 «4~5점이 아니면 다 불만족»이라고 보지만, 그 비율 지표는 버린 정의로 두었다.
- 노쇼율은 같은 날 오전에 «만들지 않는다»고 했다가 만들기로 바꿨고, 신청 단위 → 회차 단위 · 완료 + 노쇼 → 다시 **신청 단위**로 정했다 (이유: 총 신청 건에서 확인이 목적). 대기일은 처음 1회차(상태 무관)를 골랐다가 «완료 회차가 기준»으로 바꿨다.

| id | 정한 것 | 2025-12 |
|---|---|---:|
| `wait_days` | 신청일 → 첫 **완료** 회차(`status = '완료'` 중 가장 이른 날짜) 일수의 **평균**, **신청한 달** 기준, 완료 회차 없는 신청 제외 | 7.96일 (1,138 ÷ 143) |
| `satisfaction` | 응답 점수의 **평균**(2~5점), **회차 날짜의 달** 기준 | 4.411점 (1,544 ÷ 350) |
| `satisfaction_response_rate` | 기준월 **완료** 회차 중 만족도 응답이 있는 회차 비율, 회차 날짜의 달 기준. 만족도 평균과 함께 본다 | 58.5% (350 ÷ 598) |
| `no_show_rate` | **신청 단위** — 기준월 회차 중 노쇼가 한 번이라도 있는 신청 ÷ 기준월 회차가 있는 신청, 회차 날짜의 달 기준 | 15.9% (59 ÷ 372) |

다섯 지표 모두 대시보드(`dashboard.json` top · trend)에 있다. 새 지표들은 모두 이용률과 같게 특강 포함 · 계약기간 밖 신청 제외. 대기일은 마지막 달(12월)이 아직 완료 회차가 없는 신청이 빠져 낮게 나온다.
DuckDB 의 `DATE_DIFF('day', a, b)` 는 SQLite 에서 `CAST(julianday(b) - julianday(a) AS INTEGER)` 로 바꾼다 (날짜 텍스트끼리 빼면 0).

---

## SQL 방언: DuckDB (parquet 위의 view)

- 조회 경로: MCP 서버 `edata9-data` 의 `query` 도구(읽기 전용 SELECT/WITH 한 문장, 앞 20행), 또는 `tools/check_metrics.py` (정의서 재계산).
- 테이블 이름 = 파일 이름 (`requests`, `clients` …). 각 parquet 이 같은 이름의 view 로 걸린다.
- **parquet 의 날짜 컬럼은 DATE 타입이다** (문자열 아님). 정의서 SQL 의 `CAST(col AS DATE)` 는 해가 없지만 필요하지도 않다.
- SQLite 사본 `my_data.db`(`python tools/build_my_db.py` 로 생성)에서는 날짜가 `'YYYY-MM-DD'` TEXT 다. 거기서는 `DATE '…'` 리터럴이 문법 오류이고, `CAST(x AS DATE)` 는 정수 연도(2025)가 되어 조용히 틀린다 → 둘 다 빼고 문자열로 비교한다. 앱 «SQL 보기»의 [SQLite]용 칸이 이 변환을 보여 준다.
- 정의서 SQL 은 `{month}` · `{month_start}` · `{month_end}` 자리표시자를 쓰고, `numerator`(와 `denominator`) 열을 돌려줘야 한다. `scale` 기본 100.
- 쓰기 명령(insert · update · create · set · load 등)은 검사에서 막힌다 — 문자열 밖에 이 단어가 들어가지 않게 한다.

```sql
-- 월 필터 기본형
WHERE CAST(request_date AS DATE) BETWEEN DATE '2025-12-01' AND DATE '2025-12-31'
```

---

## 테이블과 관계

| 테이블 | 한 행 = | 행 수 | 키 |
|---|---|---:|---|
| `clients` | 고객사 1곳 (임직원 수 · 계약기간 · 플랜) | 90 | client_id |
| `counselors` | 상담사 1명 (지역 · 전문 분야) | 35 | counselor_id |
| `requests` | 임직원의 서비스 신청 1건 (심리상담 · 심리검사 · 특강) | 7,420 | request_id |
| `appointments` | 신청에 딸린 상담 회차 1번 (완료 · 노쇼 · 취소) | 18,596 | appt_id |
| `satisfaction` | 완료 회차 1번의 만족도 응답 (응답한 것만) | 9,281 | appt_id |
| `inquiries` | 고객사 담당자의 고객센터 문의 1건 | 8,587 | inquiry_id |

값으로 확인된 관계 (자식 값 100% 가 유일한 부모 키에 존재):

- `clients` 1 : N `requests` (client_id) — 모든 고객사에 신청 있음
- `clients` 1 : N `inquiries` (client_id)
- `requests` 1 : 0~N `appointments` (request_id) — 신청당 1~6회차, 110건은 회차 없음(모두 2025-12 신청)
- `counselors` 1 : N `appointments` (counselor_id)
- `appointments` 1 : 0~1 `satisfaction` (appt_id)

`region` 은 clients · counselors · requests 에 있지만 어느 쪽도 키가 아니다. 조인 키로 쓰지 않는다.
ERD 그림: `erd.html`.

---

## 용어

| 용어 | 뜻 | 주의 |
|---|---|---|
| 유효 고객사 (계약 유효) | 기준월과 계약기간(`contract_start` ~ `contract_end`)이 **하루라도 겹치는** 고객사 | `contract_start ≤ 월말 AND contract_end ≥ 월초` |
| 계약기간 밖 신청 | 신청일이 그 고객사의 계약기간 밖인 신청 | 2025-12 기준 382건 중 145건. 지표에서 뺀다 |
| 서비스 | 심리상담 · 심리검사 · 특강 | **특강도 서비스에 포함한다** (이 시스템의 규칙) |
| 신청 월 | `requests.request_date` 의 월 | 다른 날짜 컬럼이 없다 |
| 임직원 수 | `clients.employee_count` | 월별 이력이 없는 값 하나. 모든 달에 같은 값 |

---

## 표준 필터

신청을 세는 지표에는 기본으로:

```sql
-- 계약기간 안의 신청만 (양 끝 포함)
JOIN clients c ON c.client_id = r.client_id
WHERE CAST(r.request_date AS DATE) BETWEEN CAST(c.contract_start AS DATE) AND CAST(c.contract_end AS DATE)
-- 서비스 종류로는 거르지 않는다 (특강 포함)
```

고객사를 분모로 쓰는 지표에는:

```sql
-- 기준월에 계약이 유효한 고객사, 고객사당 한 행
SELECT client_id, employee_count FROM clients
WHERE CAST(contract_start AS DATE) <= DATE '{month_end}'
  AND CAST(contract_end   AS DATE) >= DATE '{month_start}'
```

---

## 확정 지표: 이용률 (`utilization`)

- **정의**: 계약이 유효한 고객사의 직원 100명당 한 달 신청 건수
- **분자**: 기준월(`request_date`)에 들어온 신청 수. 심리상담 · 심리검사 · 특강 모두. 계약기간 밖 신청 제외
- **분모**: 기준월과 계약기간이 하루라도 겹치는 고객사의 `employee_count` 합. 고객사마다 한 번만
- **계산**: 분자 ÷ 분모 × 100, 전체 합으로. 연환산하지 않은 월 값. 단위 `건/100명`, 소수 3자리
- **최소 표본**: 분모가 0 이하이면 값을 숨긴다 (`min_sample.value = 1`, 분모 기준)
- **답할 수 없는 것**: 이용자 수(신청에 임직원 식별자 없음), 그달 실제 재직 인원 기준 이용률

```sql
WITH active AS (
  SELECT client_id, employee_count
  FROM clients
  WHERE CAST(contract_start AS DATE) <= DATE '{month_end}'
    AND CAST(contract_end AS DATE) >= DATE '{month_start}'
),
req AS (
  SELECT r.request_id
  FROM requests r
  JOIN clients c ON c.client_id = r.client_id
  WHERE CAST(r.request_date AS DATE) BETWEEN DATE '{month_start}' AND DATE '{month_end}'
    AND CAST(r.request_date AS DATE) BETWEEN CAST(c.contract_start AS DATE) AND CAST(c.contract_end AS DATE)
)
SELECT
  (SELECT COUNT(*) FROM req) AS numerator,
  (SELECT COALESCE(SUM(employee_count), 0) FROM active) AS denominator
```

검산값: **2025-12 = 0.551** (237 ÷ 42,991 × 100, 유효 고객사 56곳).
월별(2025): 1월 0.529 · 2월 0.515 · 3월 0.747 · 4월 0.689 · 5월 0.558 · 6월 0.560 · 7월 0.542 · 8월 0.578 · 9월 0.596 · 10월 0.589 · 11월 0.688 · 12월 0.551

정의를 바꿀 때는 `metrics/utilization.json` 을 고치고 `python tools/check_metrics.py` 로 재계산한다. 문장과 SQL 이 같은지는 사용자가 `/정의점검` 으로 확인한다.

### 결정 Q&A (2026-11-28 사용자 결정)

새 질문이 들어오면 이미 답이 정해진 것은 다시 묻지 말고 이 답을 따른다.

| 질문 | 답 | 이유 |
|---|---|---|
| 분모에 어느 고객사의 임직원을 넣나? | 기준월에 계약이 유효한 고객사만 (2025-12: 56곳). 전체 90곳이 아님 | 계약 없는 고객사의 임직원은 이용 대상이 아님 |
| "계약 유효"는 어떻게 판단하나? | 기준월과 계약기간이 **하루라도 겹치면** 유효 | 사용자 결정. 한 달 내내 유효 · 말일 기준 · 일할 계산은 택하지 않음 |
| 계약기간 밖 신청은? | **제외** | 계약기간이 없으면 성과가 아니다 |
| 어떤 서비스를 세나? | 심리상담 · 심리검사 · **특강 모두** | 이 시스템은 특강도 포함해야 한다. (처음엔 "심리 업무와 거리가 멀다"며 뺐다가 같은 날 포함으로 바꿈) |
| 고객사별 이용률 평균인가, 전체 합인가? | **전체 합**으로 나눈다 | 임직원 수가 적은 고객사의 신청이 지표를 왜곡한다 |
| 월 값인가, 연환산인가? | **월 값 그대로** | 사용자 결정 |
| 신청은 어느 날짜로 월을 정하나? | `request_date` | 사용자 결정 |
| 임직원 수는 무엇을 쓰나? | `clients.employee_count` (이력 없는 단일 값) | 사용자 결정. 한계로 받아들임 |
| 분모가 0이면? | 값을 숨긴다 (분모 0 이하) | 0으로 나누면 수학적으로 오류 |

### 버린 정의 (정의서 `rejected` 에 SQL 과 함께 있음)

- 데이터 사전 그대로 (전체 신청 ÷ 전체 90곳 임직원)
- 계약기간 밖 신청 포함
- 특강 제외 (심리상담 · 심리검사만)
- 고객사별 이용률의 단순평균
- clients 를 신청에 바로 조인해 임직원 수를 더함 — 2025-12 에 분모가 42,991 → 215,139 로 부풀어 값 0.110

---

## 흔한 실수

- **clients 를 requests 에 바로 조인해 `SUM(employee_count)`** → 임직원 수가 신청 건수만큼 반복 합산된다. 분모는 반드시 `clients` 에서 따로(고객사당 한 행) 구한다.
- **DuckDB SQL 을 SQLite(`my_data.db`)에 그대로 붙여 넣기** → `CAST(x AS DATE)` 가 정수 연도가 되어 값이 틀어진다. `DATE '…'` 와 `CAST … AS DATE` 를 뺀다.
- **2025-12 의 회차 기반 값** → 12월 신청 110건은 아직 회차가 없다(데이터가 12/31 에서 끊김). 대기일 같은 지표는 마지막 달이 낮게 나온다.
- **데이터 사전과 다른 점**:
  - "기타 지역 신청은 서울 상담사가 맡는다"고 적혀 있지만, 실제로는 기타 지역 상담사(6명)가 맡았다.
  - 사전이 말하는 `다음달/` 폴더는 없다.
  - 만족도 점수는 2~5점뿐이다. 1점이 없다.
  - `minutes` 는 서비스별 고정값(상담 50, 검사 · 특강 90)이고 노쇼 · 취소 회차에도 채워져 있다. 실제 상담 시간이 아니다.
- **계약기간 밖 활동이 많다**: 34개 고객사가 계약 종료 후에도 신청 · 문의가 있고, 5개 고객사는 계약 시작 전 신청이 있다. 고객사 단위 지표에는 계약기간 필터를 먼저 생각한다.

## 그 밖의 참고

- `docs/데이터_사전.md` — 원 데이터 사전 (위의 다른 점 주의)
- `metrics/index.json` — 화면(`index.html` · `app.js`)이 읽는 정의서 목록
- `dashboard.json` — 대시보드에 둘 지표 id
