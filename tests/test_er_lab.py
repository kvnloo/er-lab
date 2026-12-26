import duckdb
import pytest

from er_lab.clean import clean
from er_lab.stats import estimate

COLS = ("CPSC_Case_Number,Treatment_Date,Age,Sex,Race,Hispanic,Body_Part,Diagnosis,Body_Part_2,Diagnosis_2,"
        "Disposition,Location,Product_1,Product_2,Product_3,Alcohol,Drug,Narrative_1,Stratum,PSU,Weight,year").split(",")


def row(**k):
    d = dict(CPSC_Case_Number=1, Treatment_Date="2024-03-05", Age=30, Sex=1, Race=1, Hispanic=0, Body_Part=30,
             Diagnosis=57, Body_Part_2=None, Diagnosis_2=None, Disposition=1, Location=1, Product_1=1205, Product_2=0,
             Product_3=0, Alcohol=0, Drug=0, Narrative_1="FELL", Stratum="V", PSU=18, Weight=6.52, year=2024)
    return {**d, **k}


def junk(age, sex):
    return {**{c: None for c in COLS}, "Age": age, "Sex": sex, "year": 2024}


def cut(**k):
    return row(Stratum=None, PSU=None, Weight=None, **k)


def build(tmp_path, rows):
    con = duckdb.connect()
    con.execute("""create table t(CPSC_Case_Number bigint, Treatment_Date timestamp, Age smallint, Sex tinyint, Race tinyint,
      Hispanic float, Body_Part smallint, Diagnosis smallint, Body_Part_2 float, Diagnosis_2 float, Disposition tinyint,
      Location tinyint, Product_1 integer, Product_2 integer, Product_3 integer, Alcohol float, Drug float,
      Narrative_1 varchar, Stratum varchar, PSU smallint, Weight float, year smallint)""")
    con.executemany(f"insert into t values ({','.join('?' * len(COLS))})", [[r[c] for c in COLS] for r in rows])
    con.execute(f"copy t to '{tmp_path}/t.parquet' (format parquet)")
    out = duckdb.connect()
    return out, clean(out, tmp_path / "t.parquet")


def test_split_visit_gets_its_weight_back(tmp_path):
    con, rep = build(tmp_path, [row(), cut(Narrative_1="HALF"), junk(18, 6)])
    assert rep["visits"] == 2 and rep["junk_rows_dropped"] == 1 and rep["weights_repaired"] == 1
    assert con.execute("select psu, stratum, weight::decimal(9,2)::varchar, weight_repaired from visits where narrative='HALF'").fetchone() == (18, "V", "6.52", True)


def test_blank_line_between_halves(tmp_path):
    _, rep = build(tmp_path, [row(), cut(), junk(None, None), junk(18, 6)])
    assert rep["weights_repaired"] == 1 and rep["junk_rows_dropped"] == 2


@pytest.mark.parametrize("extra", [
    [cut(Treatment_Date="2024-04-05"), junk(18, 6)],  # no intact visit that month
    [cut(), junk(18, 9)],                             # weight does not agree
    [cut(), junk(77, 6)],                             # unknown hospital
    [cut(), row()],                                   # no fragment follows
])
def test_never_guesses_a_weight(tmp_path, extra):
    _, rep = build(tmp_path, [row()] + extra)
    assert rep["weights_repaired"] == 0 and rep["weights_still_missing"] == 1


def test_two_weights_with_same_whole_number_are_not_used(tmp_path):
    _, rep = build(tmp_path, [row(), row(Weight=6.91), cut(), junk(18, 6)])
    assert rep["weights_repaired"] == 0


def test_baby_ages_and_unknown_sex(tmp_path):
    con, _ = build(tmp_path, [row(Age=212), row(Age=90, Sex=0)])
    assert con.execute("select age_years, sex from visits order by 1").fetchall() == [(1.0, "male"), (90.0, None)]


def test_estimate_counts_hospitals_with_no_match():
    con = duckdb.connect()
    con.execute("create table visits(stratum varchar, psu int, weight double, year int, hit boolean)")
    con.executemany("insert into visits values (?,?,?,?,?)", [("V", 1, 10, 2024, True), ("V", 2, 10, 2024, False)])
    r = estimate(con, "hit")
    assert r["national_estimate"] == 10 and r["visits_in_sample"] == 1
    assert r["cv"] == pytest.approx(1.0)  # 2/(2-1) * (5^2 + 5^2) = 100
    assert r["unstable"]
