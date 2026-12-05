# Loan Income Qualification Tool

A Python calculator for converting applicant income to one qualifying monthly figure, reviewing variable income and monthly debt obligations, and comparing annual base pay with public wage benchmarks. The current implementation includes Tiers 1-3.

## Install (Windows PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Run the calculator

By default, the CLI prints the plain-text summary and writes an HTML report to `out\report.html`. The final terminal line confirms the HTML path:

```powershell
python -m income_tool.cli --input examples\normal.json
```

Actual output:

```text
Loan Income Qualification Summary
Applicant: Jane Sample
Job: Software Developer
State: California
Status: OK
No review needed.
Qualifying monthly income: $15,000.00
DTI: 3.00%

Income items:
- base: $15,000.00/mo; $180,000.00 / 12 months = $15,000.00/mo

Benchmark: Software Developers - California
- Applicant annual base pay: $180,000.00
- Relative to percentiles: above 10th percentile ($105,060); above median ($174,410); below 90th percentile ($272,670).
- Source: BLS OEWS 2025; geographic level: State.

Cross-checks:
- YTD: skipped - Paystub YTD data was not provided.
- W-2: skipped - W-2 Box 1 or annualized pay was not provided.

Assumptions:
- 52 weeks per year.
- Rental income is counted at 100%.
- Money is calculated with Decimal values and rounded once at the final displayed output.
- Overtime, bonus, and commission with two annual history values use their 24-month average; one year is divided by 12, and no history uses the stated amount and frequency.
- When the most recent variable-income year is lower than the prior year, only the most recent year is used, divided by 12.
Report written to out\report.html (Status: OK)
```

Run `--help` for all options. `--html PATH` chooses another HTML path, `--json PATH` writes audit/data JSON, and `--no-html` skips HTML output while retaining the terminal summary. `--html` and `--no-html` cannot be used together.

```powershell
python -m income_tool.cli --help
```

Actual output:

```text
usage: cli.py [-h] [--input INPUT] [--pdf PDF] [--html HTML | --no-html]
              [--json JSON_OUTPUT]

Loan Income Qualification Tool

options:
  -h, --help          show this help message and exit
  --input INPUT       Path to input JSON (also used as PDF extraction
                      fallback)
  --pdf PDF           Paystub or W-2 PDF; repeat to pair both documents
  --html HTML         HTML report path (default: out/report.html)
  --no-html           Skip writing the HTML report
  --json JSON_OUTPUT  Write result JSON
```

Choose a custom HTML path and write audit JSON with:

```powershell
python -m income_tool.cli --input examples\normal.json --html out\custom.html --json out\audit.json
```

Actual output (the summary is the same as the default run; the final path reflects `--html`):

```text
Loan Income Qualification Summary
Applicant: Jane Sample
Job: Software Developer
State: California
Status: OK
No review needed.
Qualifying monthly income: $15,000.00
DTI: 3.00%

Income items:
- base: $15,000.00/mo; $180,000.00 / 12 months = $15,000.00/mo

Benchmark: Software Developers - California
- Applicant annual base pay: $180,000.00
- Relative to percentiles: above 10th percentile ($105,060); above median ($174,410); below 90th percentile ($272,670).
- Source: BLS OEWS 2025; geographic level: State.

Cross-checks:
- YTD: skipped - Paystub YTD data was not provided.
- W-2: skipped - W-2 Box 1 or annualized pay was not provided.

Assumptions:
- 52 weeks per year.
- Rental income is counted at 100%.
- Money is calculated with Decimal values and rounded once at the final displayed output.
- Overtime, bonus, and commission with two annual history values use their 24-month average; one year is divided by 12, and no history uses the stated amount and frequency.
- When the most recent variable-income year is lower than the prior year, only the most recent year is used, divided by 12.
Report written to out\custom.html (Status: OK)
```

Skip the HTML file while keeping the terminal summary:

```powershell
python -m income_tool.cli --input examples\normal.json --no-html
```

Actual output is the same summary shown above, without the final `Report written to ...` line.

```text
Loan Income Qualification Summary
Applicant: Jane Sample
Job: Software Developer
State: California
Status: OK
No review needed.
Qualifying monthly income: $15,000.00
DTI: 3.00%

Income items:
- base: $15,000.00/mo; $180,000.00 / 12 months = $15,000.00/mo

Benchmark: Software Developers - California
- Applicant annual base pay: $180,000.00
- Relative to percentiles: above 10th percentile ($105,060); above median ($174,410); below 90th percentile ($272,670).
- Source: BLS OEWS 2025; geographic level: State.

Cross-checks:
- YTD: skipped - Paystub YTD data was not provided.
- W-2: skipped - W-2 Box 1 or annualized pay was not provided.

Assumptions:
- 52 weeks per year.
- Rental income is counted at 100%.
- Money is calculated with Decimal values and rounded once at the final displayed output.
- Overtime, bonus, and commission with two annual history values use their 24-month average; one year is divided by 12, and no history uses the stated amount and frequency.
- When the most recent variable-income year is lower than the prior year, only the most recent year is used, divided by 12.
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
print(result.to_html())
```

The audit trail is written when `--json` is supplied. It includes the original calculator input, normalized config, item formulas, structured flags, YTD/W-2 cross-check results, benchmark source/year, and a UTC `generated_at` timestamp. It is not written to a file by default.

## PDF input examples

Generate the obviously fictional sample documents, including a paystub designed to trigger a YTD mismatch:

```powershell
python scripts\make_sample_pdfs.py
```

Actual output:

```text
Generated three fictional sample PDFs in examples\pdfs
```

The sample paystub and W-2 use Jane Q. Sample, Fictional Example Employer LLC, and placeholder SSN `000-00-0000`. They are synthetic demonstration documents, not real tax or employment records. All three PDFs explicitly print `Job Title: Data Scientist`, `SOC Code: 15-2051`, and `State: Texas`. The extractor maps those labeled values directly to the applicant fields; it does not infer or default them. Missing values cause extraction to fail with a manual-entry prompt.

PDF is an input format only. The CLI prints the text summary and writes the result as HTML. A single paystub example:

```powershell
python -m income_tool.cli --pdf examples\pdfs\paystub_jane_sample.pdf
```

Actual output:

```text
Loan Income Qualification Summary
Applicant: Jane Q. Sample
Job: Data Scientist
State: Texas
Status: OK
No review needed.
Qualifying monthly income: $6,500.00
DTI: 0.00% (no debts listed)

Income items:
- base: $6,500.00/mo; $3,000.00 x 26 pay periods / 12 months = $6,500.00/mo

Benchmark: Data Scientists - Texas
- Applicant annual base pay: $78,000.00
- Relative to percentiles: above 10th percentile ($64,540); below median ($122,090); below 90th percentile ($170,780).
- Source: BLS OEWS 2025; geographic level: State.

Cross-checks:
- YTD: passed; expected $36,000.00; actual $36,000.00; difference 0.00%; tolerance 5.00%.
- W-2: skipped - W-2 Box 1 or annualized pay was not provided.

Assumptions:
- 52 weeks per year.
- Rental income is counted at 100%.
- Money is calculated with Decimal values and rounded once at the final displayed output.
- Overtime, bonus, and commission with two annual history values use their 24-month average; one year is divided by 12, and no history uses the stated amount and frequency.
- When the most recent variable-income year is lower than the prior year, only the most recent year is used, divided by 12.
Report written to out\report.html (Status: OK)
```

Pair the paystub with the W-2 and save audit JSON:

```powershell
python -m income_tool.cli --pdf examples\pdfs\paystub_jane_sample.pdf --pdf examples\pdfs\w2_jane_sample.pdf --json out\pdf_audit.json
```

Actual output:

```text
Loan Income Qualification Summary
Applicant: Jane Q. Sample
Job: Data Scientist
State: Texas
Status: OK
No review needed.
Qualifying monthly income: $6,500.00
DTI: 0.00% (no debts listed)

Income items:
- base: $6,500.00/mo; $3,000.00 x 26 pay periods / 12 months = $6,500.00/mo

Benchmark: Data Scientists - Texas
- Applicant annual base pay: $78,000.00
- Relative to percentiles: above 10th percentile ($64,540); below median ($122,090); below 90th percentile ($170,780).
- Source: BLS OEWS 2025; geographic level: State.

Cross-checks:
- YTD: passed; expected $36,000.00; actual $36,000.00; difference 0.00%; tolerance 5.00%.
- W-2: passed; expected $78,000.00; actual $78,000.00; difference 0.00%; tolerance 10.00%.

Assumptions:
- 52 weeks per year.
- Rental income is counted at 100%.
- Money is calculated with Decimal values and rounded once at the final displayed output.
- Overtime, bonus, and commission with two annual history values use their 24-month average; one year is divided by 12, and no history uses the stated amount and frequency.
- When the most recent variable-income year is lower than the prior year, only the most recent year is used, divided by 12.
Report written to out\report.html (Status: OK)
```

The mismatch test example:

```powershell
python -m income_tool.cli --pdf examples\pdfs\paystub_mismatch.pdf
```

Actual output:

```text
Loan Income Qualification Summary
Applicant: Jane Q. Sample
Job: Data Scientist
State: Texas
Status: REVIEW
Review reason: WARN: 1 [YTD_MISMATCH]; HIGH: 0.
Qualifying monthly income: $6,500.00
DTI: 0.00% (no debts listed)
WARN [YTD_MISMATCH] Reported YTD gross $28,800.00 differs from expected $36,000.00 (per-period gross x periods elapsed) by more than 5.00%.

Income items:
- base: $6,500.00/mo; $3,000.00 x 26 pay periods / 12 months = $6,500.00/mo

Benchmark: Data Scientists - Texas
- Applicant annual base pay: $78,000.00
- Relative to percentiles: above 10th percentile ($64,540); below median ($122,090); below 90th percentile ($170,780).
- Source: BLS OEWS 2025; geographic level: State.

Cross-checks:
- YTD: mismatch; expected $36,000.00; actual $28,800.00; difference 20.00%; tolerance 5.00%.
- W-2: skipped - W-2 Box 1 or annualized pay was not provided.

Assumptions:
- 52 weeks per year.
- Rental income is counted at 100%.
- Money is calculated with Decimal values and rounded once at the final displayed output.
- Overtime, bonus, and commission with two annual history values use their 24-month average; one year is divided by 12, and no history uses the stated amount and frequency.
- When the most recent variable-income year is lower than the prior year, only the most recent year is used, divided by 12.
Report written to out\report.html (Status: REVIEW)
```

If extraction fails, the CLI prints a manual-entry prompt. Supply `--input path\to\manual.json` with `--pdf` to use that JSON as a fallback. Paystub extraction requires labeled gross pay, pay frequency, pay period number, YTD gross, employee name, job title, SOC code, and state. A pay date alone is not enough to compute expected YTD gross. Only readable, text-based PDFs are supported; scanned/image-only PDFs and unrecognized layouts need manual entry. The extracted result is written as HTML.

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

The example runner writes each valid JSON example's HTML to `out\examples\<name>.html`, then prints one status line per example. It also runs the `paystub_jane_sample` plus W-2 pair and `paystub_mismatch` PDF input, writing their HTML reports to the same folder. The intentionally invalid JSON example prints its expected validation status and does not produce a report.

Additional demonstrations are `examples\rental_haircut.json` (75% rental income), `examples\variable_income_share.json` (`VARIABLE_INCOME_SHARE`), and `examples\hourly_ot_no_history.json` (`HOURLY_OT_NO_HISTORY`, alongside unverified variable income). The example test asserts exact flag codes and status for every JSON example.

## Limitations and completion

Completed: Tiers 1-3, including paystub/W-2 text extraction, document cross-checks, adjustable rental haircut, audit JSON, and extra underwriter flags. PDF extraction is text-based; scanned/image-only PDFs require manual entry. Required employee name, job title, SOC code, and state fields are mapped from printed labels with no defaults. Paystub YTD comparison also requires a pay period number; the extractor does not estimate it from the pay date. Unsupported or differently labeled PDF layouts require manual entry. FastAPI was an optional stretch and is not included.