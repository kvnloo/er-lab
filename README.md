# er-lab

Search and count 20 years of US emergency room injury visits: 7,315,732 visits from 2005 to 2024, each with a short note on what happened.

The data is NEISS, collected by the US Consumer Product Safety Commission (CPSC) from about 100 hospitals chosen to represent the country. It is public and needs no application.

## Start

```sh
uv run er build                                # download, clean and check (about 1 GB of disk)
uv run er search pickleball --show 5
uv run er search tennis --product 3284         # tennis the sport, not tennis shoes
uv run er search "dumbbell|barbell" --years 2015 2024 --min-age 18
```

For anything else, query `data/visits.parquet` with DuckDB or pandas.

## Read before quoting a number

- **Sum `weight`; don't count rows.** Each visit stands for many others.
- **Read example notes first.** A search for "tennis" also finds people who stepped on a nail in tennis shoes.
- **It covers injuries linked to consumer products and sports.** Most illness, and injuries with no product involved, are missing.
- **It can't show whether a treatment works.** There are no treatments, vitals, labs or follow-up. That needs something like MIMIC-IV-ED, which has its own access rules and must never be put in this repo or its bucket.
- **The 95% ranges are approximate.** They use differences between hospitals and haven't been checked against CPSC's own calculator. Check there before publishing.
- **Codes change over time.** Product labels come from a 2017-era list, so newer products may have no label. Check CPSC's comparability table before comparing years.

## What the cleaning fixes

CPSC blocks automated downloads, so this starts from [Layered Labs' public copy](https://huggingface.co/datasets/Layered-Labs/neiss-injury-data), pinned by hash. That copy has problems:

| Problem | Fix |
|---|---|
| Line breaks in 2024 notes split visits in two, losing the hospital and weight | Weight restored for 10,441 of 10,476 affected visits (a few are from other years); 35 have none. The rest of the note is lost: see `narrative_cut` |
| 10,697 junk rows | Dropped |
| Ages under two stored as 200 + months | Converted to years in `age_years` |
| Case numbers missing for eight years | Added `visit_id`. It is ours, not CPSC's |
| Written-in "other" diagnoses are lost | Not fixable from this copy |

A weight is restored only when an undamaged visit from the same hospital and month has the same whole-number weight, and only one weight fits.

`python -m er_lab.crosscheck data` compares the result with [Hadley Wickham's copy](https://github.com/hadley/neiss) of 2013-2017. Yearly counts match to within one visit. For 2014-2016, where visits can be matched one to one, every weight, date, age and product agrees. 2018-2024 has not been compared with a second copy.

## Layout

- `er_lab/`: download, cleaning, estimates and the `er` command
- `studies/`: one folder per question; copy `TEMPLATE.md`
- `data/`: built locally, never committed

## Credit

Data: US Consumer Product Safety Commission, NEISS (US public domain). Combined copy: Layered Labs, also mirrored in [our bucket](https://huggingface.co/buckets/kvnloo/er-lab-bucket). Code labels and comparison copy: Hadley Wickham's `neiss` package (CC0).

The code here is MIT licensed. This project is not affiliated with or endorsed by CPSC.
