from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from .conversion import convert_monthly, format_money, make_formula, normalize_frequency
from .models import Flag, ItemResult, QualificationResult, Severity, ValidationFailed
from .validation import INCOME_TYPES, parse_decimal
from .variable import average_variable_income
from .dti import calculate_dti
from .benchmark import benchmark_check


DEFAULT_CONFIG = {
    "dti_threshold": 0.45,
    "rental_haircut": 1.00,
    "ytd_tolerance": 0.05,
    "w2_tolerance": Decimal("0.10"),
}


def _json_safe(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def _decimal_text(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _cross_check(
    expected: Decimal | None,
    actual: Decimal | None,
    tolerance: Decimal,
    skipped_reason: str,
) -> dict:
    check = {
        "status": "skipped",
        "expected": None if expected is None else format(expected, ".2f"),
        "actual": None if actual is None else format(actual, ".2f"),
        "difference_percent": None,
        "tolerance": format(tolerance, "f"),
        "reason": skipped_reason,
    }
    if expected is None or actual is None:
        return check

    difference = abs(actual - expected)
    if expected == 0:
        difference_percent = None if difference else Decimal("0")
        mismatch = difference > 0
    else:
        difference_percent = difference / abs(expected) * Decimal("100")
        mismatch = difference_percent / Decimal("100") > tolerance
    check.update({
        "status": "mismatch" if mismatch else "passed",
        "difference_percent": (
            None if difference_percent is None else format(difference_percent, ".2f")
        ),
        "reason": None,
    })
    return check


def qualify(applicant: dict, *, benchmarks_path: str | None = "data/benchmarks.csv", config: dict | None = None) -> QualificationResult:
    """Convert applicant income items to one qualifying monthly amount.

    Example::

        result = qualify({"income_items": [{"type": "base", "amount": 60000,
                                           "frequency": "annual"}]})
    """
    if not isinstance(applicant, dict):
        raise ValidationFailed([{"field": "applicant", "message": "input must be a JSON object"}])

    if config is not None and not isinstance(config, dict):
        raise ValidationFailed([{"field": "config", "message": "must be an object"}])
    raw_config = {**DEFAULT_CONFIG, **(config or {})}
    config_errors: list[dict] = []
    effective_config: dict[str, Decimal] = {}
    for key in ("dti_threshold", "rental_haircut", "ytd_tolerance", "w2_tolerance"):
        value = parse_decimal(raw_config[key], f"config.{key}", config_errors)
        if value is None:
            continue
        if key in {"dti_threshold", "rental_haircut"} and not Decimal("0") <= value <= Decimal("1"):
            config_errors.append({"field": f"config.{key}", "message": "must be between 0 and 1"})
        elif key in {"ytd_tolerance", "w2_tolerance"} and value < 0:
            config_errors.append({"field": f"config.{key}", "message": "must not be negative"})
        else:
            effective_config[key] = value
    if config_errors:
        raise ValidationFailed(config_errors)
    rental_haircut = effective_config["rental_haircut"]

    errors: list[dict] = []
    flags: list[Flag] = []
    income_items = applicant.get("income_items")
    if not isinstance(income_items, list):
        errors.append({"field": "income_items", "message": "must be a list"})
        income_items = []
    elif not income_items:
        errors.append({"field": "income_items", "message": "must not be empty"})

    item_results: list[ItemResult] = []
    for index, raw in enumerate(income_items):
        prefix = f"income_items[{index}]"
        if not isinstance(raw, dict):
            errors.append({"field": prefix, "message": "must be an object"})
            continue

        item_type = raw.get("type")
        if not isinstance(item_type, str) or item_type.strip().lower() not in INCOME_TYPES:
            errors.append({"field": f"{prefix}.type", "message": "unknown income type"})
            item_type = str(item_type).strip().lower() if item_type is not None else ""
        else:
            item_type = item_type.strip().lower()

        frequency = normalize_frequency(raw.get("frequency"))
        if frequency is None:
            errors.append({"field": f"{prefix}.frequency", "message": "unknown frequency"})

        amount = parse_decimal(raw.get("amount"), f"{prefix}.amount", errors)
        if amount is not None and amount < 0:
            errors.append({"field": f"{prefix}.amount", "message": "must not be negative"})
        if amount is not None and amount == 0:
            flags.append(Flag("ZERO_INCOME", Severity.INFO, f"{item_type or 'Unknown'} income item is zero."))

        hours: Optional[Decimal] = None
        if frequency == "hourly":
            if "hours_per_week" not in raw:
                errors.append({
                    "field": f"{prefix}.hours_per_week",
                    "message": "hours_per_week is required for hourly pay",
                })
            else:
                hours = parse_decimal(raw.get("hours_per_week"), f"{prefix}.hours_per_week", errors)
            if hours is not None:
                if hours <= 0:
                    errors.append({"field": f"{prefix}.hours_per_week", "message": "must be greater than zero"})
                elif hours > Decimal("80"):
                    flags.append(Flag("HIGH_HOURS", Severity.WARN, f"{hours.normalize()} hours per week exceeds 80."))
        elif "hours_per_week" in raw:
            flags.append(Flag("IGNORED_HOURS", Severity.WARN, "hours_per_week is only used for hourly income and was ignored."))

        if amount is None or frequency is None or (frequency == "hourly" and (hours is None or hours <= 0)):
            continue

        unrounded = convert_monthly(amount, frequency, hours)
        try:
            unrounded, variable_flags = average_variable_income(raw, unrounded)
            flags.extend(variable_flags)
        except ValueError as exc:
            errors.append({"field": f"{prefix}.history", "message": str(exc)})
            continue
        if item_type == "rental":
            unrounded *= rental_haircut
        displayed = unrounded.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        formula = make_formula(amount, frequency, hours)
        if item_type == "rental" and rental_haircut != Decimal("1"):
            base_formula = formula.rsplit(" = ", 1)[0]
            formula = (
                f"{base_formula} x {_decimal_text(rental_haircut)} rental haircut"
                f" = {format_money(displayed)}/mo"
            )
        if item_type in {"overtime", "bonus", "commission"} and isinstance(raw.get("history"), dict):
            history = raw["history"]
            if "year_1" in history and "year_2" in history:
                y1 = Decimal(str(history["year_1"]))
                y2 = Decimal(str(history["year_2"]))
                if y1 < y2:
                    formula = (
                        f"Most recent year ${y1:,.2f} is lower than prior year ${y2:,.2f}, "
                        f"so the 24-month average is not used: "
                        f"${y1:,.2f} / 12 months = ${displayed:,.2f}/mo"
                    )
                else:
                    formula = f"(${y1:,.2f} + ${y2:,.2f}) / 24 months = ${displayed:,.2f}/mo"
            elif "year_1" in history or "year_2" in history:
                year = Decimal(str(history.get("year_1", history.get("year_2"))))
                formula = f"${year:,.2f}/yr / 12 months = ${displayed:,.2f}/mo"
        item_results.append(ItemResult(
            type=item_type,
            frequency=frequency,
            unrounded_monthly_amount=unrounded,
            monthly_amount=displayed,
            formula=formula,
        ))

    if errors:
        raise ValidationFailed(errors)

    total_unrounded = sum((item.unrounded_monthly_amount for item in item_results), Decimal("0"))
    total = total_unrounded.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    variable_income = sum(
        (
            item.unrounded_monthly_amount
            for item in item_results
            if item.type in {"overtime", "bonus", "commission"}
        ),
        Decimal("0"),
    )
    if total_unrounded > 0 and variable_income / total_unrounded > Decimal("0.25"):
        flags.append(Flag(
            "VARIABLE_INCOME_SHARE",
            Severity.WARN,
            f"Variable income is {variable_income / total_unrounded:.2%} of qualifying income, above 25%.",
        ))
    has_hourly_base = any(item.type == "base" and item.frequency == "hourly" for item in item_results)
    has_overtime_without_history = any(
        isinstance(raw, dict)
        and str(raw.get("type", "")).strip().lower() == "overtime"
        and not raw.get("history")
        for raw in income_items
    )
    if has_hourly_base and has_overtime_without_history:
        flags.append(Flag(
            "HOURLY_OT_NO_HISTORY",
            Severity.WARN,
            "Hourly applicant reports overtime without history to support the amount.",
        ))

    total_debt = Decimal("0")
    debts = applicant.get("debts", [])
    if debts is None:
        debts = []
    debts_listed = bool(debts)
    if not isinstance(debts, list):
        errors.append({"field": "debts", "message": "must be a list"})
    else:
        for index, debt in enumerate(debts):
            prefix = f"debts[{index}]"
            if not isinstance(debt, dict):
                errors.append({"field": prefix, "message": "must be an object"})
                continue
            payment = parse_decimal(debt.get("monthly_payment"), f"{prefix}.monthly_payment", errors)
            if payment is not None:
                if payment < 0:
                    errors.append({"field": f"{prefix}.monthly_payment", "message": "must not be negative"})
                else:
                    total_debt += payment
    if errors:
        raise ValidationFailed(errors)

    cross_checks = {
        "ytd": _cross_check(
            None, None, effective_config["ytd_tolerance"],
            "Paystub YTD data was not provided.",
        ),
        "w2": _cross_check(
            None, None, effective_config["w2_tolerance"],
            "W-2 Box 1 or annualized pay was not provided.",
        ),
    }
    document_data = applicant.get("document_data")
    if document_data is not None:
        if not isinstance(document_data, dict):
            errors.append({"field": "document_data", "message": "must be an object"})
        else:
            ytd_fields = ("gross_pay_per_period", "periods_elapsed", "ytd_gross")
            has_ytd_data = any(field in document_data for field in ytd_fields)
            if has_ytd_data and not all(field in document_data for field in ytd_fields):
                errors.append({
                    "field": "document_data",
                    "message": "YTD checks require gross_pay_per_period, periods_elapsed, and ytd_gross",
                })
            elif has_ytd_data:
                gross = parse_decimal(
                    document_data["gross_pay_per_period"],
                    "document_data.gross_pay_per_period",
                    errors,
                )
                periods = parse_decimal(
                    document_data["periods_elapsed"],
                    "document_data.periods_elapsed",
                    errors,
                )
                ytd = parse_decimal(document_data["ytd_gross"], "document_data.ytd_gross", errors)
                if periods is not None and (periods <= 0 or periods != periods.to_integral_value()):
                    errors.append({
                        "field": "document_data.periods_elapsed",
                        "message": "must be a positive whole number",
                    })
                if gross is not None and periods is not None and ytd is not None and periods > 0:
                    expected_ytd = gross * periods
                    cross_checks["ytd"] = _cross_check(
                        expected_ytd,
                        ytd,
                        effective_config["ytd_tolerance"],
                        "Paystub YTD data was not provided.",
                    )
                    if cross_checks["ytd"]["status"] == "mismatch":
                        flags.append(Flag(
                            "YTD_MISMATCH",
                            Severity.WARN,
                            f"Reported YTD gross ${ytd:,.2f} differs from expected ${expected_ytd:,.2f} "
                            f"(per-period gross x periods elapsed) by more than "
                            f"{effective_config['ytd_tolerance']:.2%}.",
                        ))

            w2_box_1 = None
            annualized = None
            if "w2_box_1" in document_data:
                w2_box_1 = parse_decimal(
                    document_data["w2_box_1"], "document_data.w2_box_1", errors
                )
            if "annualized_income" in document_data:
                annualized = parse_decimal(
                    document_data["annualized_income"], "document_data.annualized_income", errors
                )
            cross_checks["w2"] = _cross_check(
                annualized,
                w2_box_1,
                effective_config["w2_tolerance"],
                "W-2 Box 1 or annualized pay was not provided.",
            )
            if cross_checks["w2"]["status"] == "mismatch":
                flags.append(Flag(
                    "W2_ANNUAL_MISMATCH",
                    Severity.WARN,
                    f"W-2 Box 1 wages ${w2_box_1:,.2f} differ from annualized pay "
                    f"${annualized:,.2f} by more than "
                    f"{effective_config['w2_tolerance']:.2%}.",
                ))
    if errors:
        raise ValidationFailed(errors)

    threshold = effective_config["dti_threshold"]
    dti, dti_flags = calculate_dti(total_debt, total_unrounded, threshold)
    flags.extend(dti_flags)

    base_items = [item for item in item_results if item.type == "base"]
    annual_base_pay = sum(
        (item.unrounded_monthly_amount * Decimal("12") for item in item_results if item.type == "base"),
        Decimal("0"),
    )
    applicant_details = applicant.get("applicant")
    if not isinstance(applicant_details, dict):
        applicant_details = {}
    if not base_items or annual_base_pay == 0:
        benchmark_result = {
            "status": "not_applicable",
            "reason": "No base pay to compare",
            "occupation_title": str(applicant_details.get("job_title", "")),
            "area": str(applicant_details.get("state", "")),
        }
        benchmark_flags = []
    else:
        benchmark_result, benchmark_flags = benchmark_check(
            applicant_details,
            annual_base_pay,
            benchmarks_path or "data/benchmarks.csv",
        )
    flags.extend(benchmark_flags)

    displayed_items = sum((item.monthly_amount for item in item_results), Decimal("0"))
    rounding_note = None
    if displayed_items != total:
        rounding_note = "Rounding note: the displayed items use rounded values; the qualifying total was rounded once from unrounded monthly values."

    status = "REVIEW" if any(flag.severity in (Severity.WARN, Severity.HIGH) for flag in flags) else "OK"
    assumptions = [
        "52 weeks per year.",
        f"Rental income is counted at {_decimal_text(rental_haircut * Decimal('100'))}%.",
        "Money is calculated with Decimal values and rounded once at the final displayed output.",
        "Overtime, bonus, and commission with two annual history values use their 24-month average; one year is divided by 12, and no history uses the stated amount and frequency.",
        "When the most recent variable-income year is lower than the prior year, only the most recent year is used, divided by 12.",
    ]
    audit_trail = {
        "input": _json_safe(applicant),
        "config": {key: _json_safe(value) for key, value in effective_config.items()},
        "benchmark": {
            "source": benchmark_result.get("source") if isinstance(benchmark_result, dict) else None,
            "year": benchmark_result.get("data_year") if isinstance(benchmark_result, dict) else None,
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "formulas": [
            {
                "type": item.type,
                "monthly_amount": str(item.monthly_amount),
                "formula": item.formula,
            }
            for item in item_results
        ],
        "flags": [flag.to_dict() for flag in flags],
        "cross_checks": cross_checks,
    }
    return QualificationResult(
        items=item_results,
        total_monthly_income=total,
        dti=dti,
        flags=flags,
        benchmark=benchmark_result,
        status=status,
        assumptions=assumptions,
        rounding_note=rounding_note,
        applicant_name=str(applicant_details.get("name", "")),
        job_title=str(applicant_details.get("job_title", "")),
        state=str(applicant_details.get("state", "")),
        debts_listed=debts_listed,
        audit_trail=audit_trail,
        cross_checks=cross_checks,
    )
