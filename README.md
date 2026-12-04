# Loan Income Qualification Tool

The Tier 1 and Tier 2 calculator converts reported income to monthly values, averages variable income where history is provided, calculates debt-to-income ratio, and compares annual base pay with BLS OEWS wage percentiles.

## Benchmark state matching

`data/benchmarks.csv` stores one row per `(area, soc_code)`. `area` contains the full geographic area name and `state_abbr` contains the source postal abbreviation. The benchmark lookup accepts a U.S. state as either its full name or two-letter postal abbreviation, ignoring surrounding whitespace and case. Abbreviations are mapped to full names before matching the benchmark `area`. National fallback is then checked if no state-level row exists.

Rebuild the benchmark data from the local BLS workbook with:

```powershell
python scripts/build_benchmarks.py
```
