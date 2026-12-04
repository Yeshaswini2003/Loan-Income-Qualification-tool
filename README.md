# Loan Income Qualification Tool

A Python calculator for converting applicant income to one qualifying monthly figure, reviewing variable income and monthly debt obligations, and comparing annual base pay with public wage benchmarks. The current implementation includes Tiers 1-3.

## Install (Windows PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Run the calculator

Run an example and create a self-contained HTML report and audit-trail JSON:

```powershell
python -m income_tool.cli --input examples\normal.json --html out\report.html --json out\audit.json
```

The public Python API accepts the same input structure:

```python
from income_tool import qualify

result = qualify({
    "applicant": {
        "name": "Jane Sample",
        "job_title": "Software Developer",
        "soc_code": "15-1252",
        "state": "California",
    },
    "income_items": [
        {"type": "base", "amount": "80000", "frequency": "annual"},
    ],
    "debts": [{"name": "Car loan", "monthly_payment": "450"}],
})
print(result.to_text())
```

The audit trail is written when `--json` is supplied. It includes the original calculator input, normalized config, item formulas, structured flags, YTD/W-2 cross-check results, benchmark source/year, and a UTC `generated_at` timestamp. It is not written to a file by default.

## PDF examples

Generate the obviously fictional sample documents, including a paystub designed to trigger a YTD mismatch:

```powershell
python scripts\make_sample_pdfs.py
```

The sample paystub and W-2 use Jane Q. Sample, Fictional Example Employer LLC, and placeholder SSN `000-00-0000`. They are synthetic demonstration documents, not real tax or employment records. All three PDFs explicitly print `Job Title: Data Scientist`, `SOC Code: 15-2051`, and `State: Texas`. The extractor maps those labeled values directly to the applicant fields; it does not infer or default them. Missing values cause extraction to fail with a manual-entry prompt.

Extract a single PDF, or pair a paystub and W-2 by repeating `--pdf`:

```powershell
python -m income_tool.cli --pdf examples\pdfs\paystub_jane_sample.pdf
python -m income_tool.cli --pdf examples\pdfs\paystub_jane_sample.pdf --pdf examples\pdfs\w2_jane_sample.pdf --json out\pdf_audit.json
python -m income_tool.cli --pdf examples\pdfs\paystub_mismatch.pdf
```

If extraction fails, the CLI prints a manual-entry prompt. Supply `--input path\to\manual.json` with `--pdf` to use that JSON as a fallback. Paystub extraction requires labeled gross pay, pay frequency, pay period number, YTD gross, employee name, job title, SOC code, and state. A pay date alone is not enough to compute expected YTD gross. Only readable, text-based PDFs are supported; scanned/image-only PDFs and unrecognized layouts need manual entry.

## Benchmarks

The benchmark is BLS OEWS May 2025, state-level. The provided raw workbook is `data/raw/oesm25st/state_M2025_dl.xlsx`; the public source archive is [BLS OEWS state data](https://www.bls.gov/oes/special-requests/oesm25st.zip). Rebuild the CSV locally with `python scripts\build_benchmarks.py`; `scripts/verify_benchmarks.py` checks the generated values against the raw workbook.

`data/benchmarks.csv` stores one row per `(area, soc_code)`. `area` contains the full geographic area name and `state_abbr` contains its postal abbreviation. Lookup accepts either state name or two-letter abbreviation, ignoring case and surrounding whitespace; abbreviations are mapped to full names before matching. If no state row is found, the same SOC's national row is used when available. This workbook has state-level data only, not metro-area data.

BLS OEWS covers wage and salary workers. Its wage estimates do not measure self-employment income and are not benchmarks for rental, bonus, commission, or other non-base income. Only annual base pay is checked against the percentiles. The optional HUD MFI or ACS B19013 fallback is not implemented; absent optional files are not used.

## Formulas and assumptions

### Income conversion

- Hourly: `amount x hours_per_week x 52 / 12`
- Weekly: `amount x 52 / 12`
- Bi-weekly: `amount x 26 / 12`
- Semi-monthly: `amount x 2`
- Monthly: `amount x 1`
- Annual: `amount / 12`
- Currency uses `Decimal`; calculations stay unrounded and displayed money is rounded to cents using ROUND_HALF_UP.
- 52 weeks are used per year. Bi-weekly means 26 pay periods per year; semi-monthly means 24 payments per year.
- Income type `base` is the only type included in annual base pay for wage-benchmark checks.
- Overtime, bonus, and commission history values are annual totals, with `year_1` representing the most recent year. Two years use `(year_1 + year_2) / 24`; a single year uses `year_1 / 12`. If the most recent year is lower than the prior year, only the most recent year divided by 12 is used. Without history, the stated amount/frequency is used and marked unverified.
- Rental income uses the `rental_haircut` config (default `1.00`, valid range 0-1); for example, `0.75` qualifies 75% of converted rent.
- DTI is total monthly debt divided by qualifying monthly income. The default warning threshold is strictly above 45%; zero qualifying income has no numeric DTI.
- Document YTD expected gross is gross pay per period multiplied by periods elapsed. `YTD_MISMATCH` is raised when the relative difference exceeds `ytd_tolerance` (default 5%). W-2 Box 1 is compared with annualized pay when both values are present; `W2_ANNUAL_MISMATCH` uses `w2_tolerance` (default 10%) relative to annualized pay. Both tolerances are configurable in the JSON `config` object, for example `"config": {"ytd_tolerance": "0.05", "w2_tolerance": "0.10"}`.
- Reports and JSON include separate YTD and W-2 cross-checks with status (`passed`, `mismatch`, or `skipped`), expected and actual amounts, percent difference, and tolerance. A skipped check means required comparison data was unavailable and is not reported as passed.
- A `VARIABLE_INCOME_SHARE` warning is raised only when overtime, bonus, and commission together exceed 25% of total qualifying income. Hourly base pay with overtime lacking history gets `HOURLY_OT_NO_HISTORY`.
- Status is `REVIEW` when any WARN or HIGH flag exists; INFO flags alone do not change status.

## Validation and flags

Input validation rejects missing or invalid required income fields, negative income/debt/history, unknown types/frequencies, hourly pay without positive hours, non-numeric and boolean money values, and invalid config ranges. It collects input errors before returning a result. Hours above 80 per week are warned; hours on non-hourly items are ignored with a warning.

Flags are structured as `{code, severity, message}`:

- INFO: `ZERO_INCOME`
- WARN: `HIGH_HOURS`, `IGNORED_HOURS`, `DECLINING_INCOME`, `INSUFFICIENT_HISTORY`, `UNVERIFIED_VARIABLE_INCOME`, `LOW_VS_P10`, `HIGH_VS_P90`, `YTD_MISMATCH`, `W2_ANNUAL_MISMATCH`, `VARIABLE_INCOME_SHARE`, `HOURLY_OT_NO_HISTORY`
- HIGH: `HIGH_DTI`, `ZERO_INCOME_DTI`, `EXTREME_VS_MEDIAN`

Benchmark checks flag base pay below p10, above p90, or strictly more than twice the median. A top-coded p90 is not compared. Missing benchmark fields are identified in the result.

## Tests and examples

```powershell
python -m pytest -q
.\scripts\run_examples.ps1
```

The example runner expects a validation failure for the intentionally invalid JSON example and continues through all examples.

Additional demonstrations are `examples\rental_haircut.json` (75% rental income), `examples\variable_income_share.json` (`VARIABLE_INCOME_SHARE`), and `examples\hourly_ot_no_history.json` (`HOURLY_OT_NO_HISTORY`, alongside unverified variable income). The example test asserts exact flag codes and status for every JSON example.

## Limitations and completion

Completed: Tiers 1-3, including paystub/W-2 text extraction, document cross-checks, adjustable rental haircut, audit JSON, and extra underwriter flags. PDF extraction is text-based; scanned/image-only PDFs require manual entry. Required employee name, job title, SOC code, and state fields are mapped from printed labels with no defaults. Paystub YTD comparison also requires a pay period number; the extractor does not estimate it from the pay date. Unsupported or differently labeled PDF layouts require manual entry. FastAPI was an optional stretch and is not included.

## Three-minute walkthrough video script

1. **0:00-0:30** - Introduce the calculator and show a normal JSON input with mixed income and debts.
2. **0:30-1:00** - Run the CLI; point out the monthly income, calculation formulas, DTI, flags, and benchmark comparison.
3. **1:00-1:30** - Show the declining-bonus and high-DTI examples to explain variable averaging and the strict 45% boundary.
4. **1:30-2:15** - Generate and extract the fictional paystub and W-2; show the YTD and annualized wage cross-checks and audit JSON.
5. **2:15-2:45** - Demonstrate a 0.75 rental haircut and the review flags for variable-income share or unsupported hourly overtime.
6. **2:45-3:00** - Run `python -m pytest -q` and `.\scripts\run_examples.ps1`; summarize benchmark coverage and text-only PDF limitations.
