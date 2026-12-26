"""National estimates from the NEISS sample."""
from math import sqrt


def estimate(con, where, params=(), years=None):
    """Weighted total with an approximate 95% range.

    Hospitals (PSUs) are the sampled units, so the spread comes from differences between
    hospital totals within each stratum. Hospitals with no matching visit still count as zero.
    """
    yr = "year between ? and ?" if years else "true"
    yp = tuple(years) if years else ()
    rows = con.execute(
        f"""select stratum, psu, sum(case when ({where}) then weight else 0 end),
                   sum(case when ({where}) then 1 else 0 end)
            from visits where {yr} and weight is not null group by 1, 2""",
        tuple(params) + tuple(params) + yp,
    ).fetchall()
    total, n = sum(r[2] for r in rows), int(sum(r[3] for r in rows))
    var = 0.0
    for s in {r[0] for r in rows}:
        t = [r[2] for r in rows if r[0] == s]
        if len(t) > 1:
            m = sum(t) / len(t)
            var += len(t) / (len(t) - 1) * sum((x - m) ** 2 for x in t)
    se = sqrt(var)
    cv = se / total if total else None
    return {
        "visits_in_sample": n, "national_estimate": round(total),
        "low": round(max(0, total - 1.96 * se)), "high": round(total + 1.96 * se), "cv": cv,
        # CPSC calls an estimate unstable when any of these is true.
        "unstable": n < 20 or total < 1200 or cv is None or cv > 0.33,
    }
