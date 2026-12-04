from decimal import Decimal

import pytest

from income_tool import ValidationFailed, qualify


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
        "soc_code,occupation_title,area,a_pct10,a_median,a_pct90,top_coded_pct90,source,data_year\n"
        "15-1252,Fake Analyst,California,50000,100000,150000,false,BLS OEWS,2025\n"
        "15-1252,Fake Analyst,national,60000,120000,180000,false,BLS OEWS,2025\n"
        "99-9999,Top Coded,California,50000,100000,,true,BLS OEWS,2025\n",
        encoding="utf-8",
    )
    return str(path)


def test_benchmark_low(benchmark_csv):
    payload = base_applicant()
    payload["income_items"] = [{"type": "base", "amount": 40000, "frequency": "annual"}]
    result = qualify(payload, benchmarks_path=benchmark_csv)
    assert any(flag.code == "LOW_VS_P10" for flag in result.flags)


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
    assert "DTI:" in result.to_text()
    assert "Benchmark:" in result.to_text()
    html = result.to_html()
    assert "BLS OEWS" in html
    assert "DTI:" in html
