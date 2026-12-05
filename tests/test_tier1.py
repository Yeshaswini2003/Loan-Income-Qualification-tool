from decimal import Decimal
import json
import sys

import pytest

from income_tool import ValidationFailed, qualify
from income_tool.cli import main as cli_main


def income(item):
    return qualify({"income_items": [item]})


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ({"type": "base", "amount": 25, "frequency": "hourly", "hours_per_week": 40}, Decimal("4333.33")),
        ({"type": "base", "amount": 500, "frequency": "weekly"}, Decimal("2166.67")),
        ({"type": "base", "amount": 2000, "frequency": "bi-weekly"}, Decimal("4333.33")),
        ({"type": "base", "amount": 1500, "frequency": "semi-monthly"}, Decimal("3000.00")),
        ({"type": "base", "amount": 4000, "frequency": "monthly"}, Decimal("4000.00")),
        ({"type": "base", "amount": 60000, "frequency": "annual"}, Decimal("5000.00")),
    ],
)
def test_all_frequencies(item, expected):
    assert income(item).total_monthly_income == expected


def test_hourly_formula_contains_real_numbers():
    result = income({"type": "base", "amount": "25.00", "frequency": "hourly", "hours_per_week": 40})
    assert "$25.00/hr" in result.items[0].formula
    assert "40 hrs/wk" in result.items[0].formula
    assert "$4,333.33/mo" in result.items[0].formula


def test_biweekly_formula_labels_pay_periods():
    result = income({"type": "base", "amount": 2000, "frequency": "bi-weekly"})
    assert "$2,000.00 x 26 pay periods / 12 months = $4,333.33/mo" in result.items[0].formula


def test_missing_hours_rejected():
    with pytest.raises(ValidationFailed) as exc:
        income({"type": "base", "amount": 25, "frequency": "hourly"})
    assert {
        "field": "income_items[0].hours_per_week",
        "message": "hours_per_week is required for hourly pay",
    } in exc.value.errors


def test_non_numeric_hours_rejected_with_numeric_message():
    with pytest.raises(ValidationFailed) as exc:
        income({"type": "base", "amount": 25, "frequency": "hourly", "hours_per_week": "abc"})
    assert {
        "field": "income_items[0].hours_per_week",
        "message": "must be a numeric value",
    } in exc.value.errors


def test_zero_hours_rejected():
    with pytest.raises(ValidationFailed):
        income({"type": "base", "amount": 25, "frequency": "hourly", "hours_per_week": 0})


def test_negative_hours_rejected():
    with pytest.raises(ValidationFailed):
        income({"type": "base", "amount": 25, "frequency": "hourly", "hours_per_week": -1})


def test_negative_amount_rejected():
    with pytest.raises(ValidationFailed):
        income({"type": "base", "amount": -1, "frequency": "monthly"})


def test_zero_amount_warned():
    result = income({"type": "base", "amount": 0, "frequency": "monthly"})
    assert result.status == "OK"
    assert any(flag.code == "ZERO_INCOME" for flag in result.flags)


def test_unknown_frequency_rejected():
    with pytest.raises(ValidationFailed):
        income({"type": "base", "amount": 100, "frequency": "daily"})


def test_unknown_type_rejected():
    with pytest.raises(ValidationFailed):
        income({"type": "salary", "amount": 100, "frequency": "monthly"})


@pytest.mark.parametrize(("alias", "canonical"), [("biweekly", "bi-weekly"), ("semimonthly", "semi-monthly")])
def test_frequency_aliases(alias, canonical):
    result = income({"type": "base", "amount": 100, "frequency": alias})
    assert result.items[0].frequency == canonical


def test_multiple_items_total():
    result = qualify({"income_items": [
        {"type": "base", "amount": "1.00", "frequency": "monthly"},
        {"type": "other", "amount": "1.00", "frequency": "monthly"},
    ]})
    assert result.total_monthly_income == Decimal("2.00")


def test_rounding_note_when_displayed_item_sum_differs():
    result = qualify({"income_items": [
        {"type": "base", "amount": "0.004", "frequency": "monthly"},
        {"type": "other", "amount": "0.004", "frequency": "monthly"},
    ]})
    assert result.rounding_note is not None


def test_multiple_errors_reported_together():
    with pytest.raises(ValidationFailed) as exc:
        qualify({"income_items": [
            {"type": "base", "amount": "abc", "frequency": "hourly"},
            {"type": "bad", "amount": -5, "frequency": "daily"},
        ]})
    assert len(exc.value.errors) >= 5


@pytest.mark.parametrize("amount", ["abc", None, True, "Infinity"])
def test_nonnumeric_amount_rejected(amount):
    with pytest.raises(ValidationFailed):
        income({"type": "base", "amount": amount, "frequency": "monthly"})


def test_empty_income_list_rejected():
    with pytest.raises(ValidationFailed):
        qualify({"income_items": []})


def test_missing_income_list_rejected():
    with pytest.raises(ValidationFailed):
        qualify({"applicant": {"name": "Test"}})


def test_missing_amount_rejected():
    with pytest.raises(ValidationFailed):
        income({"type": "base", "frequency": "monthly"})


def test_more_than_80_hours_warned():
    result = income({"type": "base", "amount": 25, "frequency": "hourly", "hours_per_week": 81})
    assert result.status == "REVIEW"
    assert any(flag.code == "HIGH_HOURS" for flag in result.flags)


def test_hours_on_non_hourly_item_warned_and_ignored():
    result = income({"type": "base", "amount": 5000, "frequency": "annual", "hours_per_week": 40})
    assert result.total_monthly_income == Decimal("416.67")
    assert any(flag.code == "IGNORED_HOURS" for flag in result.flags)


def test_api_direct_call_and_json_output():
    result = qualify({"income_items": [{"type": "base", "amount": "60000", "frequency": "annual"}]})
    assert result.total_monthly_income == Decimal("5000.00")
    assert '"total_monthly_income": "5000.00"' in result.to_json()
    assert "Loan Income Qualification Summary" in result.to_text()


def test_dti_json_uses_fixed_two_decimal_places_for_zero():
    result = qualify({
        "income_items": [{"type": "base", "amount": "0.01", "frequency": "monthly"}],
        "debts": [],
    })

    assert result.to_dict()["dti"] == "0.00"
    assert '"dti": "0.00"' in result.to_json()


def test_type_is_case_insensitive():
    result = income({"type": "BASE", "amount": 100, "frequency": "MONTHLY"})
    assert result.items[0].type == "base"


def test_cli_reads_utf8_bom_json(tmp_path, monkeypatch, capsys):
    input_path = tmp_path / "bom-input.json"
    input_path.write_text(json.dumps({
        "income_items": [{"type": "base", "amount": 60000, "frequency": "annual"}]
    }), encoding="utf-8-sig")
    output_path = tmp_path / "report.html"
    monkeypatch.setattr(sys, "argv", [
        "income-tool", "--input", str(input_path), "--html", str(output_path),
    ])

    assert cli_main() == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("Loan Income Qualification Summary\n")
    assert captured.out.endswith(f"Report written to {output_path} (Status: OK)\n")
    assert "$5,000.00" in output_path.read_text(encoding="utf-8")
