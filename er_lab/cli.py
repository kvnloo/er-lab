import argparse
import json
from pathlib import Path

import duckdb

from .stats import estimate

DATA = Path("data")


def build(a):
    from .clean import clean, load_codes
    from .fetch import fetch

    raw = a.data / "raw"
    fetch(raw)
    con = duckdb.connect()
    report = clean(con, raw / "neiss_all.parquet")
    load_codes(con, raw / "NEISS-formats.xlsx")
    if report["rows_in"] - report["junk_rows_dropped"] != report["visits"]:
        raise SystemExit(f"row counts do not add up: {report}")
    out = str(a.data).replace("'", "''")
    con.execute(f"copy (select * from visits order by visit_id) to '{out}/visits.parquet' (format parquet, compression zstd)")
    con.execute(f"copy codes to '{out}/codes.csv' (header)")
    (a.data / "build-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


def connect(data):
    if not (data / "visits.parquet").exists():
        raise SystemExit(f"No data in {data}. Run: er --data {data} build")
    con = duckdb.connect()
    d = str(data).replace("'", "''")
    con.execute(f"create view visits as select * from read_parquet('{d}/visits.parquet')")
    con.execute(f"create view codes as select * from read_csv('{d}/codes.csv')")
    return con


def search(a):
    con = connect(a.data)
    where, params = "regexp_matches(narrative, ?, 'i')", [a.pattern]
    if a.min_age is not None:
        where += " and age_years >= ?"; params.append(a.min_age)
    if a.max_age is not None:
        where += " and age_years <= ?"; params.append(a.max_age)
    if a.product is not None:
        where += " and ? in (product_1, product_2, product_3)"; params.append(a.product)
    lo, hi = a.years
    r = estimate(con, where, params, (lo, hi))
    print(f"{r['visits_in_sample']:,} visits in the sample, {lo}-{hi}")
    print(f"about {r['national_estimate']:,} nationally (95% range {r['low']:,} to {r['high']:,})")
    if r["unstable"]:
        print("UNSTABLE by CPSC's rule: too few visits or too much spread to quote.")
    scope, sp = f"{where} and year between ? and ?", params + [lo, hi]
    print("\nby year")
    for y, n, w in con.execute(f"select year, count(*), sum(weight) from visits where {scope} group by 1 order by 1", sp).fetchall():
        print(f"  {y}  {n:>7,}  ~{w or 0:>10,.0f}")
    for title, col, kind in (("top diagnoses", "diagnosis_code", "DIAG"), ("top body parts", "body_part_code", "BDYPT")):
        print(f"\n{title}")
        q = f"""select coalesce(any_value(c.label), 'code ' || {col}), count(*), sum(weight) from visits
                left join codes c on c.code = {col} and c.kind = '{kind}'
                where {scope} group by {col} order by 3 desc nulls last limit 6"""
        for l, n, w in con.execute(q, sp).fetchall():
            print(f"  {l:<32}{n:>7,}  ~{w or 0:>10,.0f}")
    if a.show:
        print("\nexamples")
        for d, t in con.execute(f"select date, narrative from visits where {scope} order by hash(visit_id) limit ?", sp + [a.show]).fetchall():
            print(f"  {d}  {t}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="er", description="Search US emergency room injury visits (NEISS)")
    p.add_argument("--data", type=Path, default=DATA)
    s = p.add_subparsers(required=True)
    b = s.add_parser("build", help="download, clean and check the data"); b.set_defaults(f=build)
    q = s.add_parser("search", help="search the visit notes"); q.set_defaults(f=search)
    q.add_argument("pattern", help="word or regular expression")
    q.add_argument("--years", type=int, nargs=2, default=(2005, 2024), metavar=("FROM", "TO"))
    q.add_argument("--min-age", type=float); q.add_argument("--max-age", type=float)
    q.add_argument("--product", type=int, help="NEISS product code, listed in data/codes.csv")
    q.add_argument("--show", type=int, default=0, help="print this many example notes")
    a = p.parse_args(argv)
    a.f(a)
