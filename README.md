# 지표 사전 — EAP 운영 데이터

지표마다 **정의서 한 장**이 있고, 카드는 정의서대로만 값을 계산합니다.
정의서(`metrics/` 폴더의 JSON)를 고치거나 새로 넣으면 코드를 고치지 않아도 카드가 바뀝니다.

데이터는 기업에 임직원 심리상담 · 심리검사 · 특강을 제공하는 EAP 운영사의 **합성 데이터**입니다(수업용, 실제 회사와 무관). 기간은 2024-07-01 ~ 2025-12-31이고, 화면의 기준월은 2025-01 ~ 2025-12입니다.

## 돌려보기 · 올리기

```
python -m http.server 8001 --bind 127.0.0.1
```

브라우저에서 http://127.0.0.1:8001/ 을 엽니다.
처음 열 때 데이터 엔진(DuckDB-WASM)을 jsdelivr 에서 받습니다. 테이블은 SQL에 나올 때 그 테이블만 받습니다.
올릴 때는 이 폴더를 GitHub 저장소로 만들고 Vercel → Import → Application Preset: Other → Deploy. 서버 함수도 API 키도 없습니다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `metrics/*.json` | ★ **정의서** — 여섯 요소(분자 · 분모 · 기간 · 거르기 · 제외 · 최소 표본), 계산 SQL, 출처(계보), 버린 정의와 이유. **사람이 정한다** |
| `metrics/index.json` | 카드로 보여 줄 정의서 파일 이름 목록. 정의서를 새로 만들면 여기에도 한 줄 더한다 |
| `dashboard.json` | 대시보드 탭에 어떤 지표를 어디에 둘지 — `top`(위 큰 숫자) · `trend`(월별 추이)에 지표 id만 적는다. 숫자는 카드와 같은 계산을 쓴다 |
| `app.js` · `index.html` · `style.css` | 화면. 지표 이름도 «무엇을 셀지»도 들어 있지 않다 |
| `data/*.parquet` · `schema.json` | EAP 가상 데이터 6개 테이블(아래 표)과 테이블 설명(한 행이 무엇인지 · 컬럼 · 값 목록) |
| `docs/데이터_사전.md` | 원 데이터 사전. 실제 데이터와 다른 곳이 있다(`.claude/skills/my-eap-data/SKILL.md` 의 «데이터 사전과 다른 점») |
| `erd.html` | 테이블 관계도(Mermaid). 값으로 확인한 관계만 그렸다 |
| `tools/duckdb_mcp.py` · `.mcp.json` | Claude Code가 이 폴더의 데이터에 직접 SQL을 돌리는 연결 (읽기 전용) |
| `tools/check_metrics.py` | 정의서를 파이썬으로 다시 계산해 화면의 숫자와 맞춰 본다 (배포 제외) |
| `.claude/skills/my-eap-data/` | 이 데이터와 이용률 결정 내용을 담은 분석 스킬 |
<!-- 다른 프로젝트(통신사 데이터)에서 딸려온 파일 — 이 폴더의 데이터와 무관
| `tools/build_telco_db.py` · `tools/telco_schema.sql` | csv/ 의 CSV 12개로 telco.db 를 만든다 |
-->

### 테이블

| 테이블 | 한 행 = | 행 수 |
|---|---|---:|
| `clients` | 고객사 1곳 (임직원 수 · 계약기간 · 플랜) | 90 |
| `counselors` | 상담사 1명 (지역 · 전문 분야) | 35 |
| `requests` | 임직원의 서비스 신청 1건 (심리상담 · 심리검사 · 특강) | 7,420 |
| `appointments` | 신청에 딸린 상담 회차 1번 (완료 · 노쇼 · 취소) | 18,596 |
| `satisfaction` | 완료 회차 1번의 만족도 응답 (응답한 것만) | 9,281 |
| `inquiries` | 고객사 담당자의 고객센터 문의 1건 | 8,587 |

parquet 의 날짜 컬럼은 DATE 타입입니다. 정의서 SQL은 DuckDB 문법(`DATE '…'`, `CAST(… AS DATE)`)으로 씁니다.

### SQLite 사본 `my_data.db`

`python tools/build_my_db.py` 로 data/*.parquet 에서 SQLite DB를 만듭니다(기본 키 · 외래 키 · CHECK 포함, 끝에 원본 행 수 · DB 행 수 · 외래 키 어긴 행 수 표). 앱은 이 DB를 쓰지 않고 계속 parquet 를 읽으며, DB 파일은 git · Vercel 에 올리지 않습니다.
SQLite 에서는 날짜가 `'YYYY-MM-DD'` 텍스트라서 `DATE '…'` 와 `CAST(… AS DATE)` 를 빼고 돌려야 합니다. 카드의 «SQL 보기»가 [DuckDB]용과 [SQLite]용을 나란히 보여 줍니다.

## 정의서 한 장의 모양

```json
{
  "id": "utilization",
  "name": "이용률",
  "purpose": "무엇을 재려는지 한 문장",
  "kind": "base",
  "unit": "건/100명",
  "decimals": 3,
  "scale": 100,
  "elements": {
    "numerator": "…", "denominator": "…", "period": "…", "filter": "…", "exclusion": "…",
    "min_sample": { "value": 1, "applies_to": "denominator", "reason": "…" }
  },
  "sql": "WITH active AS (SELECT … FROM clients WHERE …) SELECT … AS numerator, … AS denominator",
  "sources": ["requests.request_date", "clients.employee_count"],
  "rejected": [ { "name": "버린 정의", "sql": "…", "reason": "버린 이유" } ],
  "unanswerable": "이 지표로 답할 수 없는 것",
  "decision": "누가 언제 무엇을 정했는지"
}
```

<!-- 다른 프로젝트(통신사 데이터)에서 딸려온 예시 — 이 폴더에는 customers 테이블도 new_customers 정의서도 없다
```json
{
  "id": "new_customers",
  "name": "신규 가입 고객 수",
  "unit": "명",
  "sql": "SELECT COUNT(*) AS numerator FROM … WHERE … BETWEEN DATE '{month_start}' AND DATE '{month_end}'",
  "sources": ["customers.signup_date"]
}
```
-->

- SQL은 `numerator` 열(비율이면 `denominator` 열도)을 돌려줍니다. `{month}` · `{month_start}` · `{month_end}`는 화면의 기준월로 바뀝니다.
- 비율 지표는 `numerator ÷ denominator × scale`(기본 100)로 계산하고, 분모가 `min_sample` 미만이면 값을 표시하지 않습니다.
- `"kind": "derived"`는 다른 지표를 가져다 씁니다: `"inputs": {"a": "<지표 id>", "b": "<지표 id>"}`, `"formula": "a / b"`. (지금은 derived 정의서가 없습니다)
<!-- 다른 프로젝트에서 딸려온 예시 — 이 폴더에는 monthly_revenue · retained_customers 지표가 없다
  예: `"inputs": {"a": "monthly_revenue", "b": "retained_customers"}`
-->
- 요소가 비어 있으면 카드에 **정의 미완성**이 뜨고, 어느 요소가 비었는지 알려 줍니다.

## 지금 들어 있는 지표

| id | 이름 | 정의 | 2025-12 |
|---|---|---|---:|
| `utilization` | 이용률 | 계약이 유효한 고객사의 직원 100명당 한 달 신청 건수. 심리상담 · 심리검사 · 특강 모두, 계약기간 밖 신청 제외. 분모는 기준월과 계약기간이 하루라도 겹치는 고객사의 `employee_count` 합 | 0.551 (237 ÷ 42,991 × 100) |

| `wait_days` | 대기일 | 신청일부터 첫 **완료** 회차 날짜까지 일수의 평균. 신청한 달 기준, 완료 회차가 없는 신청 제외. 마지막 달은 아직 완료되지 않은 신청이 빠져 낮게 나온다 | 7.96일 (1,138 ÷ 143) |
| `satisfaction` | 만족도 | 만족도 응답 점수의 평균(2~5점). 회차 날짜의 달 기준 | 4.411점 (1,544 ÷ 350) |
| `satisfaction_response_rate` | 만족도 응답률 | 기준월 완료 회차 중 만족도 응답이 있는 회차의 비율. 회차 날짜의 달 기준 (만족도와 함께 본다) | 58.5% (350 ÷ 598) |
| `no_show_rate` | 노쇼율 | 신청 단위(총 신청 건에서 확인이 목적). 기준월에 회차가 있는 신청 중 노쇼가 한 번이라도 있는 신청의 비율. 회차 날짜의 달 기준 | 15.9% (59 ÷ 372) |

다섯 지표 모두 특강을 포함하고 계약기간 밖 신청은 뺍니다. 대기일 · 만족도 · 만족도 응답률 · 노쇼율은 분모가 1 이하이면 값을 숨깁니다.
대시보드(`dashboard.json`)의 `top` · `trend` 에 다섯 지표가 모두 들어 있습니다.

## 지키는 것

- **읽기만 합니다.** SELECT · WITH로 시작하는 한 문장만 실행합니다. 정의서에 바꾸는 명령이 들어 있으면 그 카드만 «계산 오류»가 됩니다.
- 모든 숫자 옆에 SQL이 있습니다(카드의 «SQL 보기»).
- 계산은 브라우저 안에서만 합니다. 데이터는 밖으로 나가지 않습니다.

## 확인한 것

- 파이썬 DuckDB(`tools/check_metrics.py`)로 `utilization` 정의서를 다시 계산했고 «정의서 완성», 2025-12 = 0.551 입니다.

<!-- 다른 프로젝트(통신사 데이터)에서 딸려온 내용 — 이 폴더에서 확인하지 않았거나 해당 지표가 없다
- 미완성 정의서 · SQL 오류 정의서 · 파생 지표 · 최소 표본 감춤 · 계보 화면이 모두 열립니다.

시작할 때 들어 있는 카드는 «신규 가입 고객 수» 하나입니다. 1월에 «버린 정의»가 43,845로 크게 튀는 것은 usage_monthly가 2025-01부터 시작해서 기존 고객 전원이 첫 사용으로 잡히기 때문입니다.
-->
