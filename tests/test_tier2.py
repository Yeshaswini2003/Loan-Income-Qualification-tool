import csv
import json
from decimal import Decimal
from pathlib import Path

import pytest

from income_tool import ValidationFailed, qualify


EXAMPLE_EXPECTATIONS = {
    "benchmark_extreme.json": ({"HIGH_VS_P90", "EXTREME_VS_MEDIAN"}, "REVIEW"),
    "benchmark_high.json": ({"HIGH_VS_P90"}, "REVIEW"),
    "benchmark_low.json": ({"LOW_VS_P10"}, "REVIEW"),
    "declining_bonus.json": ({"DECLINING_INCOME"}, "REVIEW"),
    "dti_exactly_45.json": (set(), "OK"),
    "high_dti.json": ({"HIGH_DTI"}, "REVIEW"),
    "invalid_input.json": (set(), "INVALID"),
    "missing_history.json": ({"UNVERIFIED_VARIABLE_INCOME", "VARIABLE_INCOME_SHARE"}, "REVIEW"),
    "normal.json": (set(), "OK"),
    "rental_haircut.json": (set(), "OK"),
    "variable_income_share.json": ({"VARIABLE_INCOME_SHARE"}, "REVIEW"),
    "hourly_ot_no_history.json": ({"UNVERIFIED_VARIABLE_INCOME", "HOURLY_OT_NO_HISTORY"}, "REVIEW"),
}


def base_applicant():
    return {"applicant": {"name": "Test", "job_title": "Analyst", "soc_code": "15-1252", "state": "California"}}


def test_variable_normal_two_year_average():
    payload = base_applicant()
    payload["income_items"] = [{"type": "bonus", "amount": 1, "frequency": "annual",
                                "history": {"year_1": 9000, "year_2": 6000}}]
    result = qualify(payload, benchmarks_path="missing.csv")
    assert result.total_monthly_income == Decimal("625.00")
    assert not any(flag.code == "DECLINING_INCOME" for flag in result.flags)


def test_variable_declining_uses_recent_year():
    payload = base_applicant()
    payload["income_items"] = [{"type": "bonus", "amount": 1, "frequency": "annual",
                                "history": {"year_1": 6000, "year_2": 9000}}]
    result = qualify(payload, benchmarks_path="missing.csv")
    assert result.total_monthly_income == Decimal("500.00")
    assert any(flag.code == "DECLINING_INCOME" for flag in result.flags)
    assert result.status == "REVIEW"
    assert result.items[0].formula == (
        "Most recent year $6,000.00 is lower than prior year $9,000.00, "
        "so the 24-month average is not used: $6,000.00 / 12 months = $500.00/mo"
    )


def test_variable_equal_history_uses_average():
    payload = base_applicant()
    payload["income_items"] = [{"type": "commission", "amount": 1, "frequency": "annual",
                                "history": {"year_1": 6000, "year_2": 6000}}]
    result = qualify(payload, benchmarks_path="missing.csv")
    assert result.total_monthly_income == Decimal("500.00")
    assert not any(flag.code in {"DECLINING_INCOME", "INSUFFICIENT_HISTORY"} for flag in result.flags)


def test_variable_only_one_year():
    payload = base_applicant()
    payload["income_items"] = [{"type": "overtime", "amount": 1, "frequency": "annual",
                                "history": {"year_1": 6000}}]
    result = qualify(payload, benchmarks_path="missing.csv")
    assert result.total_monthly_income == Decimal("500.00")
    assert any(flag.code == "INSUFFICIENT_HISTORY" for flag in result.flags)


def test_variable_no_history_flags_verification():
    payload = base_applicant()
    payload["income_items"] = [{"type": "bonus", "amount": 6000, "frequency": "annual"}]
    result = qualify(payload, benchmarks_path="missing.csv")
    assert result.total_monthly_income == Decimal("500.00")
    assert any(flag.code == "UNVERIFIED_VARIABLE_INCOME" for flag in result.flags)


@pytest.mark.parametrize("history", [
    {"year_1": -1, "year_2": 6000},
    {"year_1": "abc", "year_2": 6000},
])
def test_negative_or_non_numeric_history_rejected(history):
    payload = base_applicant()
    payload["income_items"] = [{"type": "bonus", "amount": 1, "frequency": "annual", "history": history}]
    with pytest.raises(ValidationFailed):
        qualify(payload, benchmarks_path="missing.csv")


def test_dti_exactly_45_not_flagged():
    payload = base_applicant()
    payload["income_items"] = [{"type": "base", "amount": 5000, "frequency": "monthly"}]
    payload["debts"] = [{"name": "Loan", "monthly_payment": 2250}]
    result = qualify(payload, benchmarks_path="missing.csv")
    assert result.dti == Decimal("0.45")
    assert not any(flag.code == "HIGH_DTI" for flag in result.flags)


def test_dti_above_45_flagged():
    payload = base_applicant()
    payload["income_items"] = [{"type": "base", "amount": 5000, "frequency": "monthly"}]
    payload["debts"] = [{"name": "Loan", "monthly_payment": "2250.01"}]
    result = qualify(payload, benchmarks_path="missing.csv")
    assert result.dti is not None
    assert result.dti > Decimal("0.45")
    assert any(flag.code == "HIGH_DTI" for flag in result.flags)


def test_zero_income_dti_not_crash():
    payload = {"income_items": [{"type": "base", "amount": 0, "frequency": "monthly"}],
               "debts": [{"name": "Loan", "monthly_payment": 100}],
               "applicant": {"state": "California", "soc_code": "15-1252"}}
    result = qualify(payload, benchmarks_path="missing.csv")
    assert result.dti is None
    assert any(flag.code == "ZERO_INCOME_DTI" for flag in result.flags)


def test_negative_debt_rejected():
    payload = base_applicant()
    payload["income_items"] = [{"type": "base", "amount": 5000, "frequency": "monthly"}]
    payload["debts"] = [{"name": "Loan", "monthly_payment": -1}]
    with pytest.raises(ValidationFailed):
        qualify(payload, benchmarks_path="missing.csv")


@pytest.fixture
def benchmark_csv(tmp_path):
    path = tmp_path / "benchmarks.csv"
    path.write_text(
        "soc_code,occupation_title,area,state_abbr,a_pct10,a_median,a_pct90,top_coded_pct90,source,data_year\n"
        "15-1252,Fake Analyst,California,CA,50000,100000,150000,false,BLS OEWS,2025\n"
        "15-1252,Fake Analyst,national,,60000,120000,180000,false,BLS OEWS,2025\n"
        "99-9999,Top Coded,California,CA,50000,100000,,true,BLS OEWS,2025\n",
        encoding="utf-8",
    )
    return str(path)


def test_benchmark_low(benchmark_csv):
    payload = base_applicant()
    payload["income_items"] = [{"type": "base", "amount": 40000, "frequency": "annual"}]
    result = qualify(payload, benchmarks_path=benchmark_csv)
    assert any(flag.code == "LOW_VS_P10" for flag in result.flags)


def test_no_base_pay_skips_benchmark_comparison(benchmark_csv):
    payload = base_applicant()
    payload["income_items"] = [{"type": "rental", "amount": 2000, "frequency": "monthly"}]
    result = qualify(payload, benchmarks_path=benchmark_csv)

    assert result.benchmark["status"] == "not_applicable"
    assert result.benchmark["reason"] == "No base pay to compare"
    assert not any(flag.code in {
        "LOW_VS_P10", "HIGH_VS_P90", "EXTREME_VS_MEDIAN",
    } for flag in result.flags)
    assert "No base pay to compare" in result.to_text()
    assert "No base pay to compare" in result.to_html()
    assert "DTI: 0.00% (no debts listed)" in result.to_text()
    assert "0.00% (no debts listed)</strong>" in result.to_html()
    assert "No review needed." in result.to_text()
    assert "No review needed." in result.to_html()


def test_every_example_has_exact_expected_flags_and_status():
    example_paths = sorted(Path("examples").glob("*.json"))
    assert {path.name for path in example_paths} == set(EXAMPLE_EXPECTATIONS)

    for path in example_paths:
        expected_flags, expected_status = EXAMPLE_EXPECTATIONS[path.name]
        with path.open(encoding="utf-8-sig") as handle:
            payload = json.load(handle)
        config = payload.get("config")

        try:
            result = qualify(payload, config=config)
        except ValidationFailed:
            actual_flags = set()
            actual_status = "INVALID"
        else:
            actual_flags = {flag.code for flag in result.flags}
            actual_status = result.status

        assert actual_flags == expected_flags, path.name
        assert actual_status == expected_status, path.name


def test_rental_haircut_example_applies_75_percent_config():
    with Path("examples/rental_haircut.json").open(encoding="utf-8-sig") as handle:
        payload = json.load(handle)
    result = qualify(payload, config=payload["config"])

    assert result.total_monthly_income == Decimal("750.00")
    assumption = "Rental income is counted at 75%."
    assert assumption in result.to_dict()["assumptions"]
    assert assumption in result.to_text()
    assert assumption in result.to_html()
    assert assumption in result.to_json()


def test_normal_example_base_pay_is_between_california_percentiles():
    with Path("examples/normal.json").open(encoding="utf-8-sig") as handle:
        payload = json.load(handle)
    result = qualify(payload)
    benchmark = result.benchmark

    assert Decimal(benchmark["a_pct10"]) < Decimal(benchmark["annual_base_pay"]) < Decimal(benchmark["a_pct90"])
    assert result.flags == []
    assert result.status == "OK"


@pytest.mark.parametrize("state", ["California", "CA", "  cA  ", "  cALIFORNIA  "])
def test_benchmark_accepts_state_name_or_abbreviation(benchmark_csv, state):
    payload = base_applicant()
    payload["applicant"]["state"] = state
    payload["income_items"] = [{"type": "base", "amount": 40000, "frequency": "annual"}]
    result = qualify(payload, benchmarks_path=benchmark_csv)
    assert result.benchmark["status"] == "available"
    assert result.benchmark["geographic_level"] == "State"


def test_built_benchmark_has_no_duplicate_area_soc_keys():
    path = Path("data/benchmarks.csv")
    keys = set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            key = (row["area"], row["soc_code"])
            assert key not in keys
            keys.add(key)


def test_benchmark_high(benchmark_csv):
    payload = base_applicant()
    payload["income_items"] = [{"type": "base", "amount": 160000, "frequency": "annual"}]
    result = qualify(payload, benchmarks_path=benchmark_csv)
    assert any(flag.code == "HIGH_VS_P90" for flag in result.flags)


def test_benchmark_extreme(benchmark_csv):
    payload = base_applicant()
    payload["income_items"] = [{"type": "base", "amount": 250000, "frequency": "annual"},
                               {"type": "bonus", "amount": 1000, "frequency": "annual"}]
    result = qualify(payload, benchmarks_path=benchmark_csv)
    assert any(flag.code == "EXTREME_VS_MEDIAN" for flag in result.flags)


def test_benchmark_national_fallback(benchmark_csv):
    payload = base_applicant()
    payload["applicant"]["state"] = "Nevada"
    payload["income_items"] = [{"type": "base", "amount": 100000, "frequency": "annual"}]
    result = qualify(payload, benchmarks_path=benchmark_csv)
    assert result.benchmark["geographic_level"] == "National"


def test_benchmark_unavailable_without_match(benchmark_csv):
    payload = base_applicant()
    payload["applicant"]["soc_code"] = "11-9999"
    payload["applicant"]["state"] = "Nevada"
    payload["income_items"] = [{"type": "base", "amount": 100000, "frequency": "annual"}]
    result = qualify(payload, benchmarks_path=benchmark_csv)
    assert result.benchmark["status"] == "unavailable"


def test_top_coded_p90_is_not_high_check(benchmark_csv):
    payload = base_applicant()
    payload["applicant"]["soc_code"] = "99-9999"
    payload["income_items"] = [{"type": "base", "amount": 500000, "frequency": "annual"}]
    result = qualify(payload, benchmarks_path=benchmark_csv)
    assert not any(flag.code == "HIGH_VS_P90" for flag in result.flags)
    assert "90th percentile (top-coded)" in result.benchmark["unavailable_fields"]


def test_text_and_html_reports_include_dti_and_benchmark(benchmark_csv):
    payload = base_applicant()
    payload["income_items"] = [{"type": "base", "amount": 100000, "frequency": "annual"}]
    payload["debts"] = [{"name": "Loan", "monthly_payment": 3000}]
    result = qualify(payload, benchmarks_path=benchmark_csv)
    text = result.to_text()
    assert "Applicant: Test" in text
    assert "Job: Analyst" in text
    assert "State: California" in text
    assert "DTI:" in text
    assert "Benchmark: Fake Analyst - California" in text
    assert "$50,000" in text
    assert "$100,000" in text
    assert "$150,000" in text
    assert "Applicant annual base pay: $100,000.00" in text
    assert (
        "Relative to percentiles: above 10th percentile ($50,000); "
        "at median ($100,000); below 90th percentile ($150,000)."
    ) in text
    assert "24-month average" in text
    assert "only the most recent year is used, divided by 12" in text
    html = result.to_html()
    assert "Applicant: Test" in html
    assert "Job: Analyst" in html
    assert "State: California" in html
    assert "Fake Analyst - California" in html
    assert "$50,000" in html
    assert "$100,000" in html
    assert "$150,000" in html
    assert "Applicant annual base pay: $100,000.00" in html
    assert (
        "Relative to percentiles: above 10th percentile ($50,000); "
        "at median ($100,000); below 90th percentile ($150,000)."
    ) in html
    assert "24-month average" in html
    assert "only the most recent year is used, divided by 12" in html
    assert "BLS OEWS" in html
    assert "DTI:" in html


def test_review_reason_lists_warn_and_high_counts_and_codes(benchmark_csv):
    payload = base_applicant()
    payload["income_items"] = [{"type": "base", "amount": 40000, "frequency": "annual"}]
    payload["debts"] = [{"name": "Loan", "monthly_payment": 2000}]
    result = qualify(payload, benchmarks_path=benchmark_csv)
    summary = "Review reason: WARN: 1 [LOW_VS_P10]; HIGH: 1 [HIGH_DTI]."
    assert summary in result.to_text()
    assert summary in result.to_html()
