#!/usr/bin/env python3
"""csv/ 의 CSV 12개로 telco.db 를 처음부터 다시 만든다.

  python tools/build_telco_db.py                       # csv/ -> telco.db
  python tools/build_telco_db.py --csv-dir 새CSV폴더 --out 다른이름.db

- 설계는 tools/telco_schema.sql 에 있다. 설계를 바꾸려면 그 파일을 고친다.
- 임시 파일(telco.db.building)에 먼저 만들고, 끝까지 성공해야 telco.db 를 바꾼다.
  중간에 실패하면 예전 telco.db 는 그대로 남는다.
- 빈 칸은 NULL 을 허용한 컬럼에서만 NULL 로 넣는다. 그 밖의 빈 칸은 오류로 멈춘다.
- true/false 는 INTEGER 컬럼에서 1/0 으로 바꾼다.
- 외래 키는 어긴 행을 세려고 적재 중에는 켜지 않고, 다 넣은 뒤에 검사한다.
- 끝에 «테이블 · CSV 행 수 · DB 행 수 · 외래 키 어긴 행 수» 표를 보여 준다.
  행 수가 다르거나 외래 키를 어긴 행이 있으면 종료 코드 1 이다(DB 는 만들어 둔다).
표준 라이브러리만 쓴다(Python 3.8+).
"""
import argparse
import csv
import glob
import os
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCHEMA = os.path.join(HERE, "telco_schema.sql")
MARKER = "-- ===== INDEXES"
BATCH = 50000


class BuildError(Exception):
    pass


def load_table(con, table, path):
    info = con.execute(f"PRAGMA table_info({table})").fetchall()  # cid,name,type,notnull,dflt,pk
    names = [r[1] for r in info]
    types = {r[1]: r[2] for r in info}
    nullable = {r[1] for r in info if not r[3] and not r[5]}  # NOT NULL 도 PK 도 아니면 NULL 허용
    placeholders = ",".join("?" * len(names))
    insert = f"INSERT INTO {table} VALUES ({placeholders})"

    def convert(row, line):
        out = []
        for name, v in zip(names, row):
            if v == "":
                if name in nullable:
                    out.append(None)
                    continue
                raise BuildError(f"{table}.csv {line}번째 줄: {name} 이(가) 비어 있는데 NULL 을 허용하지 않는 컬럼")
            try:
                if types[name] == "INTEGER":
                    if v.lower() in ("true", "false"):
                        out.append(1 if v.lower() == "true" else 0)
                    else:
                        out.append(int(v))
                elif types[name] == "REAL":
                    out.append(float(v))
                else:
                    out.append(v)
            except ValueError:
                raise BuildError(f"{table}.csv {line}번째 줄: {name}={v!r} 을(를) {types[name]} 로 바꿀 수 없음")
        return out

    def flush(batch):
        con.execute("SAVEPOINT batch")
        try:
            con.executemany(insert, [r for _, r in batch])
            con.execute("RELEASE batch")
        except sqlite3.IntegrityError:
            # 묶음이 실패하면 앞쪽 행이 이미 들어가 있으므로 저장점으로 되돌린 뒤 한 줄씩 넣어 범인을 찾는다
            con.execute("ROLLBACK TO batch")
            con.execute("RELEASE batch")
            for line, r in batch:
                try:
                    con.execute(insert, r)
                except sqlite3.IntegrityError as e:
                    raise BuildError(f"{table}.csv {line}번째 줄: {e} / 값={r}")
            raise BuildError(f"{table}.csv: 묶음 삽입은 실패했는데 원인 줄을 찾지 못함")

    csv_rows = 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        header = next(rd, None)
        if header != names:
            raise BuildError(f"{table}.csv 헤더가 설계와 다름\n  CSV : {header}\n  설계: {names}")
        con.execute("BEGIN")
        batch = []
        for row in rd:
            if row == []:  # 빈 줄은 건너뛴다
                continue
            if len(row) != len(names):
                raise BuildError(f"{table}.csv {rd.line_num}번째 줄: 칸 수 {len(row)} (설계 {len(names)})")
            csv_rows += 1
            batch.append((rd.line_num, convert(row, rd.line_num)))
            if len(batch) >= BATCH:
                flush(batch)
                batch = []
        if batch:
            flush(batch)
        con.execute("COMMIT")
    return csv_rows


def fk_violations(con, table):
    """(어긴 행 수, 어긴 건수 합계). 건수는 FK 하나당 센 것이라 한 행이 둘을 어기면 2."""
    fks = con.execute(f"PRAGMA foreign_key_list({table})").fetchall()  # id,seq,table,from,to,...
    conds, count_total = [], 0
    for _id, seq, parent, frm, to, *_ in fks:
        if seq != 0:
            raise BuildError(f"{table}: 여러 컬럼 외래 키는 지원하지 않음")
        cond = f"(c.{frm} IS NOT NULL AND NOT EXISTS (SELECT 1 FROM {parent} p WHERE p.{to} = c.{frm}))"
        conds.append(cond)
        count_total += con.execute(f"SELECT COUNT(*) FROM {table} c WHERE {cond}").fetchone()[0]
    if not conds:
        return 0, 0
    rows = con.execute(f"SELECT COUNT(*) FROM {table} c WHERE " + " OR ".join(conds)).fetchone()[0]
    return rows, count_total


def build(csv_dir, out):
    schema = open(SCHEMA, encoding="utf-8").read()
    if MARKER not in schema:
        raise BuildError(f"{SCHEMA} 에 '{MARKER}' 줄이 없음")
    tables_sql, index_sql = schema.split(MARKER, 1)
    index_sql = index_sql.split("\n", 1)[1]

    tmp = out + ".building"
    for p in (tmp, tmp + "-journal"):
        if os.path.exists(p):
            os.remove(p)

    con = sqlite3.connect(tmp)
    try:
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute("PRAGMA journal_mode = MEMORY")  # OFF 면 ROLLBACK 이 동작하지 않아 오류 줄을 못 찾는다
        con.execute("PRAGMA synchronous = OFF")
        con.isolation_level = None  # BEGIN/COMMIT 을 직접 한다
        con.executescript(tables_sql)
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]

        missing = [t for t in tables if not os.path.exists(os.path.join(csv_dir, t + ".csv"))]
        if missing:
            raise BuildError(f"{csv_dir} 에 없는 CSV: {', '.join(m + '.csv' for m in missing)}")
        extra = sorted(set(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(csv_dir, "*.csv"))) - set(tables))
        if extra:
            print(f"참고: 설계에 없는 CSV 는 건너뜀 -> {', '.join(e + '.csv' for e in extra)}")

        csv_rows, t0 = {}, time.time()
        for t in tables:
            csv_rows[t] = load_table(con, t, os.path.join(csv_dir, t + ".csv"))
            print(f"  {t:24s} {csv_rows[t]:>9,} 행 넣음 ({time.time() - t0:.0f}s)")

        try:
            con.executescript(index_sql)
        except sqlite3.IntegrityError as e:
            raise BuildError(f"인덱스를 만들다 실패(유일해야 하는 값이 겹침): {e}")

        report, per_fk_total = [], 0
        for t in tables:
            db_rows = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            bad_rows, bad_total = fk_violations(con, t)
            per_fk_total += bad_total
            report.append((t, csv_rows[t], db_rows, bad_rows))
        pragma_total = len(con.execute("PRAGMA foreign_key_check").fetchall())
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    except BaseException:
        con.close()
        for p in (tmp, tmp + "-journal"):
            if os.path.exists(p):
                os.remove(p)
        raise
    con.close()

    try:
        os.replace(tmp, out)
    except PermissionError:
        raise BuildError(f"{out} 을(를) 바꿀 수 없음. 다른 프로그램이 열고 있으면 닫고 다시 실행. (새로 만든 파일은 {tmp})")
    return report, per_fk_total, pragma_total, integrity


def main():
    ap = argparse.ArgumentParser(description="CSV 로 telco.db 를 다시 만든다")
    ap.add_argument("--csv-dir", default=os.path.join(ROOT, "csv"))
    ap.add_argument("--out", default=os.path.join(ROOT, "telco.db"))
    a = ap.parse_args()
    try:
        report, per_fk_total, pragma_total, integrity = build(a.csv_dir, a.out)
    except BuildError as e:
        print(f"\n실패: {e}\n(예전 {os.path.basename(a.out)} 은 그대로 남아 있음)", file=sys.stderr)
        return 2

    print("\n| 테이블 | CSV 행 수 | DB 행 수 | 외래 키를 어긴 행 수 |")
    print("|---|--:|--:|--:|")
    for t, c, d, b in report:
        print(f"| {t} | {c:,} | {d:,} | {b:,} |")
    print(f"| **합계** | {sum(r[1] for r in report):,} | {sum(r[2] for r in report):,} | {sum(r[3] for r in report):,} |")
    print(f"\nPRAGMA integrity_check: {integrity}")
    print(f"PRAGMA foreign_key_check 위반 건수: {pragma_total} (직접 센 건수 {per_fk_total} — {'일치' if pragma_total == per_fk_total else '불일치!'})")
    print(f"파일: {a.out}  ({os.path.getsize(a.out) / 1024 / 1024:.1f} MB)")

    ok = (all(c == d for _, c, d, _ in report) and all(b == 0 for *_, b in report)
          and integrity == "ok" and pragma_total == per_fk_total)
    if not ok:
        print("\n주의: 행 수가 다르거나 외래 키를 어긴 행이 있음 (DB 는 만들어 둠)", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
