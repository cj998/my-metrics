#!/usr/bin/env python3
"""data/ 의 parquet 6개로 SQLite 데이터베이스 my_data.db 를 처음부터 다시 만든다.

  python tools/build_my_db.py                    # data/ -> my_data.db
  python tools/build_my_db.py --data-dir 다른폴더 --out 다른이름.db

- 앱(app.js)은 이 DB 를 쓰지 않는다. 앱은 계속 data/*.parquet 를 읽는다.
- data/ 폴더는 읽기만 한다.
- 임시 파일(<out>.building)에 먼저 만들고, 끝까지 성공해야 <out> 을 바꾼다.
  중간에 실패하면 예전 DB 는 그대로 남는다.
- 날짜는 SQLite 에 날짜 타입이 없으므로 'YYYY-MM-DD' TEXT 로 넣는다 (CHECK 로 형식 확인).
- 외래 키는 어긴 행을 세려고 적재 중에는 켜지 않고, 다 넣은 뒤에 검사한다.
- 끝에 «테이블 · 원본 행 수 · DB 행 수 · 외래 키 어긴 행 수» 표를 보여 준다.
  행 수가 다르거나 외래 키를 어긴 행이 있으면 종료 코드 1 이다(DB 는 만들어 둔다).
필요한 것: Python 3.8+, pyarrow.
"""
import argparse
import datetime as dt
import os
import sqlite3
import sys
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent

DATE_CHECK = "CHECK ({c} GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]')"

# 부모 테이블이 먼저 오도록 순서를 지킨다.
SCHEMA = {
    "clients": f"""
CREATE TABLE clients (
  client_id       TEXT    NOT NULL PRIMARY KEY,
  industry        TEXT    NOT NULL,
  employee_count  INTEGER NOT NULL CHECK (employee_count > 0),
  region          TEXT    NOT NULL,
  contract_start  TEXT    NOT NULL {DATE_CHECK.format(c='contract_start')},
  plan            TEXT    NOT NULL,
  contract_end    TEXT    NOT NULL {DATE_CHECK.format(c='contract_end')},
  CHECK (contract_end >= contract_start)
)""",
    "counselors": """
CREATE TABLE counselors (
  counselor_id  TEXT NOT NULL PRIMARY KEY,
  region        TEXT NOT NULL,
  specialty     TEXT NOT NULL
)""",
    "requests": f"""
CREATE TABLE requests (
  request_id    TEXT NOT NULL PRIMARY KEY,
  client_id     TEXT NOT NULL REFERENCES clients(client_id),
  request_date  TEXT NOT NULL {DATE_CHECK.format(c='request_date')},
  service_type  TEXT NOT NULL CHECK (service_type IN ('심리상담', '심리검사', '특강')),
  channel       TEXT NOT NULL,
  region        TEXT NOT NULL
)""",
    "appointments": f"""
CREATE TABLE appointments (
  appt_id       TEXT    NOT NULL PRIMARY KEY,
  request_id    TEXT    NOT NULL REFERENCES requests(request_id),
  counselor_id  TEXT    NOT NULL REFERENCES counselors(counselor_id),
  appt_date     TEXT    NOT NULL {DATE_CHECK.format(c='appt_date')},
  session_no    INTEGER NOT NULL CHECK (session_no >= 1),
  status        TEXT    NOT NULL CHECK (status IN ('완료', '노쇼', '취소')),
  minutes       INTEGER NOT NULL,
  UNIQUE (request_id, session_no)
)""",
    "satisfaction": """
CREATE TABLE satisfaction (
  appt_id           TEXT    NOT NULL PRIMARY KEY REFERENCES appointments(appt_id),
  score             INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
  comment_category  TEXT    NOT NULL
)""",
    "inquiries": f"""
CREATE TABLE inquiries (
  inquiry_id              TEXT    NOT NULL PRIMARY KEY,
  client_id               TEXT    NOT NULL REFERENCES clients(client_id),
  inquiry_date            TEXT    NOT NULL {DATE_CHECK.format(c='inquiry_date')},
  channel                 TEXT    NOT NULL,
  category                TEXT    NOT NULL,
  handle_minutes          INTEGER NOT NULL CHECK (handle_minutes >= 0),
  resolved_first_contact  INTEGER NOT NULL CHECK (resolved_first_contact IN (0, 1))
)""",
}

INDEXES = [
    "CREATE INDEX ix_requests_client      ON requests(client_id)",
    "CREATE INDEX ix_requests_date        ON requests(request_date)",
    "CREATE INDEX ix_appointments_counsel ON appointments(counselor_id)",
    "CREATE INDEX ix_appointments_date    ON appointments(appt_date)",
    "CREATE INDEX ix_inquiries_client     ON inquiries(client_id)",
]


def to_sqlite(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()[:10]
    return v


def load(con, data_dir, table):
    pt = pq.read_table(data_dir / f"{table}.parquet")
    db_cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
    if sorted(db_cols) != sorted(pt.column_names):
        raise SystemExit(f"{table}: 컬럼이 설계와 다르다 — parquet {pt.column_names} / 설계 {db_cols}")
    cols = pt.column_names
    rows = zip(*(map(to_sqlite, pt.column(c).to_pylist()) for c in cols))
    con.executemany(
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", rows
    )
    return pt.num_rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default=ROOT / "data", type=Path)
    ap.add_argument("--out", default=ROOT / "my_data.db", type=Path)
    a = ap.parse_args()

    tmp = a.out.with_name(a.out.name + ".building")
    if tmp.exists():
        tmp.unlink()

    con = sqlite3.connect(tmp)
    src = {}
    try:
        con.execute("PRAGMA foreign_keys = OFF")
        for t, ddl in SCHEMA.items():
            con.execute(ddl)
        for t in SCHEMA:
            src[t] = load(con, a.data_dir, t)
        for ix in INDEXES:
            con.execute(ix)
        con.commit()

        bad = {t: 0 for t in SCHEMA}
        for t, _rowid, _parent, _fkid in con.execute("PRAGMA foreign_key_check"):
            bad[t] += 1
        db = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in SCHEMA}
    finally:
        con.close()

    os.replace(tmp, a.out)

    print(f"{'테이블':<14}{'원본 행 수':>10}{'DB 행 수':>10}{'외래 키 어긴 행':>16}")
    for t in SCHEMA:
        print(f"{t:<14}{src[t]:>10,}{db[t]:>10,}{bad[t]:>16,}")
    ok = all(src[t] == db[t] and bad[t] == 0 for t in SCHEMA)
    print(f"\n{a.out} — {'정상' if ok else '문제 있음'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
