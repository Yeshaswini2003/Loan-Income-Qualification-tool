# Loan Income Qualification Tool

A calculator that turns income documents or entered figures into a clear monthly income summary for review.

## What problem does this solve?

People can be paid by the hour, receive bonuses, or earn rent. Comparing those amounts directly is difficult because they cover different time periods. This tool converts them into one monthly qualifying-income figure and shows the math.

For example, assume:

| Income | Example calculation | Monthly amount |
|---|---:|---:|
| Hourly base pay: $25/hour, 40 hours/week | $25 x 40 x 52 / 12 | $4,333.33 |
| Annual bonus: $12,000 most recent year and $10,000 prior year | ($12,000 + $10,000) / 24 months | $916.67 |
| Rental income: $2,000/month, default 100% counted | $2,000 x 100% | $2,000.00 |
| **Combined qualifying income** | **Add the unrounded monthly amounts, then round once** | **$7,250.00** |

The bonus uses two years of history, so it is averaged over 24 months. If the most recent year were lower than the prior year, the tool would use only the most recent year divided by 12.

## How it works

```text
Input JSON -> Validate -> Convert to monthly -> Variable income averaging -> DTI -> Benchmark check -> Report (OK / REVIEW)
```

`DTI` is monthly debt divided by qualifying monthly income. The report shows the converted amounts, formulas, flags, any benchmark comparison, and assumptions. `OK` means no warning or high-severity flag was raised; `REVIEW` means a reviewer should examine one or more flags.

## See it in action

This is the actual output from `python -m income_tool.cli --input examples\declining_bonus.json`:

```text
Loan Income Qualification Summary
Applicant: Declining Bonus
Job: Data Scientist
State: Texas
Status: REVIEW
Review reason: WARN: 1 [DECLINING_INCOME]; HIGH: 0.
Qualifying monthly income: $8,833.33
DTI: 0.00% (no debts listed)
WARN [DECLINING_INCOME] Bonus income declined from the prior year; only the most recent year is used.

Income items:
- base: $8,333.33/mo; $100,000.00 / 12 months = $8,333.33/mo
- bonus: $500.00/mo; Most recent year $6,000.00 is lower than prior year $9,000.00, so the 24-month average is not used: $6,000.00 / 12 months = $500.00/mo

Benchmark: Data Scientists - Texas
- Applicant annual base pay: $100,000.00
- Relative to percentiles: above 10th percentile ($64,540); below median ($122,090); below 90th percentile ($170,780).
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
Report written to out\report.html (Status: REVIEW)
```

- **Applicant and job:** identifies whose income is being summarized.
- **Status and review reason:** shows that falling bonus income raised `DECLINING_INCOME`.
- **Qualifying income and DTI:** gives the combined monthly amount and debt ratio; no debts were listed here.
- **Flag and income items:** explain the warning and show each monthly conversion formula.
- **Benchmark:** compares annual base pay with BLS wage percentiles for the occupation and state.
- **Cross-checks:** show document checks as skipped because paystub/W-2 comparison data was not provided.
- **Assumptions:** lists calculation conventions, and the final line names the HTML report.

## Quick start

In Windows PowerShell, run these five commands from the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m income_tool.cli --input examples\normal.json
Start-Process .\out\report.html
```

The default command prints the text summary and writes `out\report.html`. Use `--help` to see the CLI options. The help output is:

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

| Option | What it does |
|---|---|
| `--input PATH` | Read a JSON input file. It can also be the manual-entry fallback when PDF extraction fails. |
| `--pdf PATH` | Extract a supported paystub or W-2 PDF. Repeat it to provide both documents. |
| `--html PATH` | Write HTML to a chosen path instead of `out\report.html`. |
| `--no-html` | Skip the HTML file but still print the text summary. |
| `--json PATH` | Write the audit/result data as JSON. |

The Python API accepts the same input structure:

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

The API also exposes `result.to_text()`. Use `--html PATH` to select a different HTML path, or combine `--json PATH` with the CLI to write an audit file. The audit includes the original input, normalized config, item formulas, flags, document cross-checks, benchmark source/year, and a UTC `generated_at` timestamp. It is not written unless `--json` is supplied.

## The example files

The expected flags/status below are asserted by the example tests. `OK` examples have no WARN or HIGH flags; INFO-only flags do not change that status. `INVALID` means input validation failed.

| File | What it demonstrates | Expected flag or result |
|---|---|---|
| `examples/benchmark_extreme.json` | Base pay far above the occupation median and above p90 | `HIGH_VS_P90`, `EXTREME_VS_MEDIAN`; `REVIEW` |
| `examples/benchmark_high.json` | Base pay above the 90th percentile | `HIGH_VS_P90`; `REVIEW` |
| `examples/benchmark_low.json` | Base pay below the 10th percentile | `LOW_VS_P10`; `REVIEW` |
| `examples/declining_bonus.json` | Bonus fell from the prior year | `DECLINING_INCOME`; use the most recent year; `REVIEW` |
| `examples/dti_exactly_45.json` | DTI exactly at the default 45% threshold | No `HIGH_DTI`; `OK` |
| `examples/high_dti.json` | DTI above the default threshold | `HIGH_DTI`; `REVIEW` |
| `examples/hourly_ot_no_history.json` | Hourly base pay with overtime lacking history | `UNVERIFIED_VARIABLE_INCOME`, `HOURLY_OT_NO_HISTORY`; `REVIEW` |
| `examples/invalid_input.json` | Invalid frequency and invalid amount | Validation errors; CLI exits non-zero |
| `examples/missing_history.json` | Commission with no history and a high variable-income share | `UNVERIFIED_VARIABLE_INCOME`, `VARIABLE_INCOME_SHARE`; `REVIEW` |
| `examples/normal.json` | Annual salary, car debt, and benchmark comparison | No flags; `OK` |
| `examples/rental_haircut.json` | Rental income counted at a configured 75% | No flags; `OK`; $750/month qualifying rent |
| `examples/variable_income_share.json` | Variable income exceeds 25% of total qualifying income | `VARIABLE_INCOME_SHARE`; `REVIEW` |
| `examples/pdfs/paystub_jane_sample.pdf` | Fictional paystub with labeled fields and YTD gross | `OK`; YTD check passes; W-2 check is skipped unless paired |
| `examples/pdfs/paystub_mismatch.pdf` | Fictional paystub whose YTD amount does not match expected gross | `YTD_MISMATCH`; `REVIEW` |
| `examples/pdfs/w2_jane_sample.pdf` | Fictional W-2 for the sample employee | Pair with `paystub_jane_sample.pdf`; W-2 annual check passes |

The sample PDFs use Jane Q. Sample, Fictional Example Employer LLC, and placeholder SSN `000-00-0000`. They are synthetic demonstration documents, not real tax or employment records. All three explicitly label `Job Title: Data Scientist`, `SOC Code: 15-2051`, and `State: Texas`; the extractor maps those labels directly and does not infer or default the fields.

To regenerate the fictional PDFs:

```powershell
python scripts\make_sample_pdfs.py
```

Run a single paystub, pair it with the W-2, or try the mismatch example:

```powershell
python -m income_tool.cli --pdf examples\pdfs\paystub_jane_sample.pdf
python -m income_tool.cli --pdf examples\pdfs\paystub_jane_sample.pdf --pdf examples\pdfs\w2_jane_sample.pdf --json out\pdf_audit.json
python -m income_tool.cli --pdf examples\pdfs\paystub_mismatch.pdf
```

If extraction fails, the CLI prints a manual-entry prompt. Add `--input path\to\manual.json` with `--pdf` to use that JSON as a fallback. Paystub extraction needs labeled gross pay, pay frequency, pay period number, YTD gross, employee name, job title, SOC code, and state. A pay date alone is not used to estimate the pay period.

The example runner writes valid JSON example reports to `out\examples\<name>.html`, then prints one status line per example. It also runs the sample paystub/W-2 pair and mismatch PDF, saving their HTML reports to the same folder. The intentionally invalid JSON example prints its expected validation status and does not produce a report:

```powershell
.\scripts\run_examples.ps1
```

## Key terms

| Term | Plain-language meaning |
|---|---|
| **CLI** | Command-line interface: run the calculator by entering a command in PowerShell. |
| **API** | A Python interface that another Python program can call directly. |
| **JSON** | A structured text format for the applicant, income, debts, and optional settings. |
| **Benchmark** | A comparison with wage data for similar occupations and locations. |
| **Percentile** | A point in a wage distribution. The 10th percentile is a lower-wage reference, the median is the midpoint (50th percentile), and the 90th percentile is a higher-wage reference. |
| **DTI** | Debt-to-income ratio: total monthly debt payments divided by qualifying monthly income. |
| **Flag** | A structured note with a code, severity, and explanation. A flag can call out something to review without changing the calculation. |
| **Status** | `OK` when there are no WARN/HIGH flags; `REVIEW` when there is at least one; invalid input is reported as an error instead of a result. |
| **Decimal** | A decimal-number representation used for money so calculations avoid binary floating-point rounding surprises. |
| **Qualifying income** | The monthly amount the tool calculates from the provided income sources and configured rules. |
| **Variable income** | Overtime, bonus, or commission whose history may be used to determine a monthly amount. |

## The benchmark data

The benchmark source is the **Bureau of Labor Statistics Occupational Employment and Wage Statistics (BLS OEWS), May 2025**. The project includes the state-level workbook at `data/raw/oesm25st/state_M2025_dl.xlsx`; the public source archive is [BLS OEWS state data](https://www.bls.gov/oes/special-requests/oesm25st.zip).

`data/benchmarks.csv` has one row per occupation code and area. It stores the SOC occupation code/title, full area name, state abbreviation, annual 10th percentile, median and 90th percentile, whether p90 is top-coded, source, and data year. `scripts/build_benchmarks.py` reads those fields from the workbook, cleans missing values, records top-coded p90 values, and writes the CSV.

Run `python scripts\build_benchmarks.py` to rebuild it. `scripts/verify_benchmarks.py` matches CSV areas and occupation codes to the original workbook, compares the p10, median, and p90 values, and reports missing rows and mismatches. The current checked-in data produced:

```text
csv rows: 37408
not found in raw: 0
mismatches: 0
```

The lookup accepts a state name or two-letter abbreviation, ignoring case and surrounding whitespace. It uses an exact state row when available and otherwise tries the same occupation's national row. It does not use metro-area data. Only annual base pay is compared with the benchmark. A top-coded p90 is not compared; missing benchmark fields are identified in the report.

BLS OEWS measures wage and salary workers. It does not measure self-employment income and is not a benchmark for rental, bonus, commission, or other non-base income. Optional HUD Median Family Income or ACS B19013 fallback data is not implemented.

## Formulas and rules

### Income conversions

| Pay frequency | Monthly conversion |
|---|---|
| Hourly | `amount x hours_per_week x 52 / 12` |
| Weekly | `amount x 52 / 12` |
| Bi-weekly | `amount x 26 / 12` |
| Semi-monthly | `amount x 2` |
| Monthly | `amount x 1` |
| Annual | `amount / 12` |
| Rental haircut | Converted rent x `rental_haircut` (default `1.00`; valid range 0-1) |

The aliases `biweekly` and `semimonthly` are accepted. Currency calculations use `Decimal` and remain unrounded internally; displayed money is rounded to cents using ROUND_HALF_UP. The total is rounded once from unrounded monthly values, so it may differ by a cent from adding individually rounded display amounts. The tool assumes 52 weeks per year, 26 bi-weekly pay periods, and 24 semi-monthly payments.

### Variable income

| History provided for overtime, bonus, or commission | Monthly amount used |
|---|---|
| Two annual totals and recent year is equal to or above prior year | `(year_1 + year_2) / 24` |
| Two annual totals and recent year is below prior year | `year_1 / 12`; raises `DECLINING_INCOME` |
| One annual total | Provided year / 12; raises `INSUFFICIENT_HISTORY` |
| No history | Use the stated amount and frequency; raises `UNVERIFIED_VARIABLE_INCOME` |

`year_1` means the most recent year. A `VARIABLE_INCOME_SHARE` warning is raised only when overtime, bonus, and commission together exceed 25% of total qualifying income. Hourly base pay with overtime and no overtime history also raises `HOURLY_OT_NO_HISTORY`.

### Flag thresholds

| Severity | Flag | Trigger |
|---|---|---|
| INFO | `ZERO_INCOME` | An income item is zero. |
| WARN | `HIGH_HOURS` | Hourly hours are above 80 per week. |
| WARN | `IGNORED_HOURS` | `hours_per_week` is supplied for non-hourly income and is ignored. |
| WARN | `DECLINING_INCOME` | Most recent variable-income year is lower than the prior year; only the recent year is used. |
| WARN | `INSUFFICIENT_HISTORY` | Only one year of variable-income history is available. |
| WARN | `UNVERIFIED_VARIABLE_INCOME` | Variable income has no two-year history and uses the stated amount. |
| WARN | `LOW_VS_P10` | Annual base pay is below the local 10th percentile. |
| WARN | `HIGH_VS_P90` | Annual base pay is above the local 90th percentile. |
| WARN | `YTD_MISMATCH` | Paystub YTD differs from expected gross by more than `ytd_tolerance` (default 5%). |
| WARN | `W2_ANNUAL_MISMATCH` | W-2 Box 1 differs from annualized pay by more than `w2_tolerance` (default 10%). |
| WARN | `VARIABLE_INCOME_SHARE` | Overtime, bonus, and commission exceed 25% of qualifying income combined. |
| WARN | `HOURLY_OT_NO_HISTORY` | Hourly base pay is paired with overtime that has no history. |
| HIGH | `HIGH_DTI` | DTI is strictly above `dti_threshold` (default 45%). Exactly 45% is not flagged by default. |
| HIGH | `ZERO_INCOME_DTI` | Monthly debt payments are above zero but qualifying income is zero, so DTI cannot be calculated. |
| HIGH | `EXTREME_VS_MEDIAN` | Annual base pay is strictly more than twice the local median. |

Any WARN or HIGH flag makes the result `REVIEW`. INFO flags alone do not change the status. Benchmark comparisons use annual base pay; a top-coded p90 is not compared.

The `config` object may override `dti_threshold`, `rental_haircut`, `ytd_tolerance`, and `w2_tolerance`. DTI threshold and rental haircut must be from 0 to 1; tolerances cannot be negative. For example:

```json
{
  "config": {
    "rental_haircut": "0.75",
    "ytd_tolerance": "0.05",
    "w2_tolerance": "0.10"
  }
}
```

YTD expected gross is gross pay per period multiplied by periods elapsed. The YTD check needs `gross_pay_per_period`, `periods_elapsed`, and `ytd_gross`. The W-2 check compares `w2_box_1` with `annualized_income`. Reports and audit JSON show each check as `passed`, `mismatch`, or `skipped`, together with expected and actual amounts, percent difference, and tolerance. `skipped` means the comparison data was unavailable, not that it passed.

### Validation rules

| Input | Rule |
|---|---|
| Top-level input | Must be a JSON object; `income_items` must be a non-empty list. |
| Income item | Must be an object with a supported type: `base`, `overtime`, `bonus`, `commission`, `rental`, or `other`. |
| Frequency | Must be hourly, weekly, bi-weekly, semi-monthly, monthly, or annual. |
| Amount/history/debt | Must be finite numeric values and cannot be negative. Booleans are not accepted as numbers. |
| Hourly pay | Requires `hours_per_week` greater than zero. More than 80 hours raises a warning. |
| History | Must contain at least one of `year_1` or `year_2`; supplied values must be finite and non-negative. |
| Debts | Must be a list of objects with non-negative numeric `monthly_payment` values. |
| Config | DTI threshold and rental haircut must be between 0 and 1; YTD and W-2 tolerances must be non-negative. |
| Document YTD data | If any YTD field is supplied, all three required YTD fields are needed; elapsed periods must be a positive whole number. |

Input errors are collected and reported together. The CLI writes validation errors to the terminal and exits non-zero.

## Assumptions and limitations

- The calculations use 52 weeks per year, unrounded `Decimal` values, and round displayed money only at the end.
- Overtime, bonus, and commission history values are annual totals. `year_1` is the most recent year.
- Rental income is counted at 100% by default; a configured haircut may lower it.
- Only `base` income is included in annual base pay for wage-benchmark checks.
- PDF extraction supports readable, text-based layouts only. Scanned/image-only PDFs and unrecognized layouts need manual entry.
- Paystub extraction requires labeled gross pay, pay frequency, pay period number, YTD gross, employee name, job title, SOC code, and state. A pay date alone is not used to estimate the pay period.
- Employee name, job title, SOC code, and state are mapped from printed labels with no defaults. If required information is absent, extraction asks for manual entry.
- PDF input is supported, but reports are HTML/text; PDFs are not an output format.
- A benchmark may be unavailable when the SOC/state pair is missing; the same SOC's national row is used when available.
- The tool does not include metro-area benchmarks, optional HUD/ACS fallback data, or FastAPI.
- `REVIEW` is a request for human attention, not an automatic loan decision.

## Project structure

```text
loan-income-tool/
|-- .gitattributes
|-- .gitignore
|-- README.md
|-- requirements.txt
|-- data/
|   |-- benchmarks.csv
|   \-- raw/
|       \-- oesm25st/
|           \-- state_M2025_dl.xlsx
|-- docs/
|   \-- images/
|       \-- .gitkeep
|-- examples/
|   |-- benchmark_extreme.json
|   |-- benchmark_high.json
|   |-- benchmark_low.json
|   |-- declining_bonus.json
|   |-- dti_exactly_45.json
|   |-- high_dti.json
|   |-- hourly_ot_no_history.json
|   |-- invalid_input.json
|   |-- missing_history.json
|   |-- normal.json
|   |-- rental_haircut.json
|   |-- variable_income_share.json
|   \-- pdfs/
|       |-- paystub_jane_sample.pdf
|       |-- paystub_mismatch.pdf
|       \-- w2_jane_sample.pdf
|-- income_tool/
|   |-- __init__.py
|   |-- api.py
|   |-- benchmark.py
|   |-- cli.py
|   |-- conversion.py
|   |-- dti.py
|   |-- models.py
|   |-- pdf_extract.py
|   |-- report.py
|   |-- validation.py
|   \-- variable.py
|-- scripts/
|   |-- build_benchmarks.py
|   |-- make_sample_pdfs.py
|   |-- run_examples.ps1
|   \-- verify_benchmarks.py
\-- tests/
    |-- test_sample_pdfs.py
    |-- test_tier1.py
    |-- test_tier2.py
    \-- test_tier3.py
```

## Tiers completed

- [x] **Tier 1:** income validation and conversion, monthly formulas, and text/HTML reports.
- [x] **Tier 2:** variable-income history, debts and DTI, BLS wage benchmarks, and review flags.
- [x] **Tier 3:** paystub/W-2 text extraction, YTD and annualized-income cross-checks, configurable rental haircut, audit JSON, and additional review flags.

Run the full tests and examples with:

```powershell
python -m pytest
.\scripts\run_examples.ps1
```

Tests assert the expected flags and status for every JSON example. The example runner saves valid example reports under `out\examples` and recognizes the invalid example as expected.

## Screenshots

Add the screenshots at these paths:

![Example report](docs/images/report.png)

![Web page](docs/images/web-page.png)
