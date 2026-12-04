from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from .conversion import convert_monthly, make_formula, normalize_frequency
from .models import Flag, ItemResult, QualificationResult, Severity, ValidationFailed
from .validation import INCOME_TYPES, parse_decimal
from .variable import average_variable_income
from .dti import calculate_dti
from .benchmark import benchmark_check


DEFAULT_CONFIG = {
    "dti_threshold": 0.45,
    "rental_haircut": 1.00,
    "ytd_tolerance": 0.05,
}


def qualify(applicant: dict, *, benchmarks_path: str | None = "data/benchmarks.csv", config: dict | None = None) -> QualificationResult:
    """Convert applicant income items to one qualifying monthly amount.

    Example::

        result = qualify({"income_items": [{"type": "base", "amount": 60000,
                                           "frequency": "annual"}]})
    """
    if not isinstance(applicant, dict):
        raise ValidationFailed([{"field": "applicant", "message": "input must be a JSON object"}])

    effective_config = {**DEFAULT_CONFIG, **(config or {})}
    rental_haircut = effective_config["rental_haircut"]
    if isinstance(rental_haircut, bool) or not isinstance(rental_haircut, (int, float, Decimal)):
        raise ValidationFailed([{"field": "config.rental_haircut", "message": "must be numeric"}])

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
        displayed = unrounded.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        formula = make_formula(amount, frequency, hours)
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

    threshold = Decimal(str(effective_config["dti_threshold"]))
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
        "Rental income is not automatically haircut (rental_haircut defaults to 1.00).",
        "Money is calculated with Decimal values and rounded once at the final displayed output.",
        "Overtime, bonus, and commission with two annual history values use their 24-month average; one year is divided by 12, and no history uses the stated amount and frequency.",
        "When the most recent variable-income year is lower than the prior year, only the most recent year is used, divided by 12.",
    ]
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
    )
