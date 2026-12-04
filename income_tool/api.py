from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from .conversion import convert_monthly, make_formula, normalize_frequency
from .models import Flag, ItemResult, QualificationResult, Severity, ValidationFailed
from .validation import INCOME_TYPES, parse_decimal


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
        displayed = unrounded.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        item_results.append(ItemResult(
            type=item_type,
            frequency=frequency,
            unrounded_monthly_amount=unrounded,
            monthly_amount=displayed,
            formula=make_formula(amount, frequency, hours),
        ))

    if errors:
        raise ValidationFailed(errors)

    total_unrounded = sum((item.unrounded_monthly_amount for item in item_results), Decimal("0"))
    total = total_unrounded.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    displayed_items = sum((item.monthly_amount for item in item_results), Decimal("0"))
    rounding_note = None
    if displayed_items != total:
        rounding_note = "Rounding note: the displayed items use rounded values; the qualifying total was rounded once from unrounded monthly values."

    status = "REVIEW" if any(flag.severity in (Severity.WARN, Severity.HIGH) for flag in flags) else "OK"
    assumptions = [
        "52 weeks per year.",
        "Rental income is not automatically haircut (rental_haircut defaults to 1.00).",
        "Money is calculated with Decimal values and rounded once at the final displayed output.",
    ]
    return QualificationResult(
        items=item_results,
        total_monthly_income=total,
        dti=None,
        flags=flags,
        benchmark={"status": "unavailable", "reason": "Tier 1 does not perform benchmark checks."},
        status=status,
        assumptions=assumptions,
        rounding_note=rounding_note,
    )
