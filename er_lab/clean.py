"""Turn the raw NEISS mirror into one checked table.

Problems in the mirror that this fixes:
  1. 2024 notes containing a line break were split into two rows. The first row lost its
     stratum, hospital (PSU) and weight. In the leftover row those values slid left:
     PSU landed in Age and the weight, cut to a whole number, landed in Sex.
  2. A few years end with an empty junk row.
  3. Ages under two are coded 200 + months (212 = 12 months).
  4. Case numbers are missing for whole years, so rows get their own `visit_id`.
"""

LOAD = """
create table src as
select row_number() over () rn, * from read_parquet('{path}')
"""

# A head is a real visit with no weight; its fragment is the next junk row before another real visit.
PAIR = """
create table paired as
with o as (
  select *, Diagnosis is null as junk,
         lead(Diagnosis is null) over (order by rn) next_junk,
         lead(Age) over (order by rn) a1, lead(Sex) over (order by rn) s1,
         lead(Diagnosis is null, 2) over (order by rn) next2_junk,
         lead(Age, 2) over (order by rn) a2, lead(Sex, 2) over (order by rn) s2
  from src
)
select * exclude (junk, next_junk, a1, s1, next2_junk, a2, s2), junk,
       case when Weight is null and not junk and next_junk then
         case when a1 is not null then a1 when next2_junk then a2 end end frag_psu,
       case when Weight is null and not junk and next_junk then
         case when a1 is not null then s1 when next2_junk then s2 end end frag_weight
from o
"""

# Weights are shared by all visits at one hospital in one month, so an intact row supplies the exact value.
LOOKUP = """
create table lookup as
select year, month(Treatment_Date) m, PSU, floor(Weight) fw,
       min(Weight) weight, max(Weight) wmax, min(Stratum) stratum, count(distinct Stratum) ns
from src where Weight is not null and Diagnosis is not null
group by all
"""

CLEAN = """
create table visits as
select p.year * 1000000 + row_number() over (partition by p.year order by p.rn) visit_id,
       p.CPSC_Case_Number case_number,
       cast(p.Treatment_Date as date) date, p.year,
       case when p.Age >= 200 then (p.Age - 200) / 12.0 when p.Age between 0 and 125 then p.Age end age_years,
       case p.Sex when 1 then 'male' when 2 then 'female' end sex,
       p.Race race_code, p.Hispanic hispanic_code,
       p.Body_Part body_part_code, p.Diagnosis diagnosis_code,
       try_cast(p.Body_Part_2 as smallint) body_part_2_code, try_cast(p.Diagnosis_2 as smallint) diagnosis_2_code,
       p.Disposition disposition_code, p.Location location_code,
       p.Product_1 product_1, nullif(p.Product_2, 0) product_2, nullif(p.Product_3, 0) product_3,
       case when p.year >= 2019 then p.Alcohol end alcohol, case when p.year >= 2019 then p.Drug end drug,
       p.Narrative_1 narrative,
       coalesce(p.Stratum, l.stratum) stratum, coalesce(p.PSU, l.PSU) psu, coalesce(p.Weight, l.weight) weight,
       p.Weight is null and l.weight is not null as weight_repaired,
       p.Weight is null as narrative_cut
from paired p
left join lookup l on p.Weight is null and l.year = p.year and l.m = month(p.Treatment_Date)
  and l.PSU = p.frag_psu and l.fw = p.frag_weight and l.ns = 1 and l.wmax - l.weight < 0.001
where not p.junk
"""


def clean(con, path):
    con.execute(LOAD.format(path=str(path).replace("'", "''")))
    con.execute("update src set Weight = null where isnan(Weight)")
    for sql in (PAIR, LOOKUP, CLEAN):
        con.execute(sql)
    one = lambda q: con.execute(q).fetchone()[0]
    return {
        "rows_in": one("select count(*) from src"),
        "junk_rows_dropped": one("select count(*) from paired where junk"),
        "visits": one("select count(*) from visits"),
        "weights_repaired": one("select count(*) from visits where weight_repaired"),
        "weights_still_missing": one("select count(*) from visits where weight is null"),
        "narratives_cut": one("select count(*) from visits where narrative_cut"),
        "under_two": one("select count(*) from visits where age_years < 2"),
        "age_missing": one("select count(*) from visits where age_years is null"),
        "no_case_number": one("select count(*) from visits where case_number is null"),
    }


def load_codes(con, xlsx):
    import openpyxl

    rows = []
    for r in openpyxl.load_workbook(xlsx)["NEISS"].iter_rows(min_row=2, max_col=3, values_only=True):
        try:
            rows.append((str(r[0]).strip(), int(str(r[1]).strip()), str(r[2]).strip().lower()))
        except (TypeError, ValueError):
            continue
    # Added by CPSC after that workbook was made (2025 coding manual).
    have = {(k, c) for k, c, _ in rows}
    rows += [r for r in [("DIAG", 41, "ingested foreign object"), ("DIAG", 42, "aspirated foreign object")] if r[:2] not in have]
    con.execute("create table codes(kind varchar, code integer, label varchar)")
    con.executemany("insert into codes values (?,?,?)", rows)
