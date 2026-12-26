"""Compare the cleaned table with Hadley Wickham's separate copy of 2013-2017.

Run: python -m er_lab.crosscheck data
"""
import sys

import duckdb
import pyreadr

d = sys.argv[1]
con = duckdb.connect()
h = pyreadr.read_r(f"{d}/raw/injuries.rda")["injuries"]
h["case_num"], h["day"] = h["case_num"].astype(str), h["trmt_date"].astype(str)
for c in h.select_dtypes("category"):
    h[c] = h[c].astype(str)
con.register("h", h)
con.execute(f"create view v as select * from read_parquet('{d}/visits.parquet')")
print("year, visits here, visits there, weight here, weight there")
for r in con.execute("""select a.*, b.n, b.w from (select year, count(*) n, round(sum(weight)) w from v where year between 2013 and 2017 group by 1) a
  join (select year(cast(day as date)) y, count(*) n, round(sum(weight)) w from h group by 1) b on a.year=b.y order by 1""").fetchall():
    print(r[0], r[1], r[3], r[2], r[4])
print("years with case numbers: joined, same weight, date, age, product, note (ignoring spacing)")
norm = lambda c: f"regexp_replace(upper({c}), '[^A-Z0-9]', '', 'g')"
for r in con.execute(f"""select v.year, count(*), sum((abs(v.weight-h.weight)<0.01)::int), sum((v.date=cast(h.day as date))::int),
  sum((abs(v.age_years-h.age)<0.01)::int), sum((v.product_1=h.prod1)::int), sum(({norm('v.narrative')}={norm('h.narrative')})::int)
  from v join h on cast(v.case_number as varchar)=h.case_num where v.year between 2013 and 2017 group by 1 order by 1""").fetchall():
    print(*r)
