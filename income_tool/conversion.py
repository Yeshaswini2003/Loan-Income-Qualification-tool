from decimal import Decimal, ROUND_HALF_UP
from typing import Optional


FREQUENCY_ALIASES = {
    "biweekly": "bi-weekly",
    "semimonthly": "semi-monthly",
}


def normalize_frequency(value: object) -> Optional[str]:
    if not isinstance(value, str):
        return None
    normalized = value.strip().lower()
    normalized = FREQUENCY_ALIASES.get(normalized, normalized)
    if normalized in {"hourly", "weekly", "bi-weekly", "semi-monthly", "monthly", "annual"}:
        return normalized
    return None


def convert_monthly(amount: Decimal, frequency: str, hours_per_week: Optional[Decimal] = None) -> Decimal:
    if frequency == "hourly":
        return amount * (hours_per_week or Decimal("0")) * Decimal("52") / Decimal("12")
    if frequency == "weekly":
        return amount * Decimal("52") / Decimal("12")
    if frequency == "bi-weekly":
        return amount * Decimal("26") / Decimal("12")
    if frequency == "semi-monthly":
        return amount * Decimal("2")
    if frequency == "monthly":
        return amount
    if frequency == "annual":
        return amount / Decimal("12")
    raise ValueError("Unknown frequency")


def format_money(value: Decimal) -> str:
    displayed = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"${displayed:,.2f}"


def format_benchmark_money(value: Optional[str]) -> str:
    if value is None:
        return "Unavailable"
    displayed = Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return f"${displayed:,.0f}"


def format_hours(value: Optional[Decimal]) -> str:
    if value is None:
        return "0"
    return str(value.quantize(Decimal("1")) if value == value.to_integral() else value.normalize())


def make_formula(amount: Decimal, frequency: str, hours_per_week: Optional[Decimal] = None) -> str:
    monthly = convert_monthly(amount, frequency, hours_per_week)
    result = f" = {format_money(monthly)}/mo"
    if frequency == "hourly":
        return f"{format_money(amount)}/hr x {format_hours(hours_per_week)} hrs/wk x 52 wks / 12 months{result}"
    if frequency == "weekly":
        return f"{format_money(amount)} x 52 wks / 12 months{result}"
    if frequency == "bi-weekly":
        return f"{format_money(amount)} x 26 pay periods / 12 months{result}"
    if frequency == "semi-monthly":
        return f"{format_money(amount)} x 2{result}"
    if frequency == "monthly":
        return f"{format_money(amount)} x 1{result}"
    return f"{format_money(amount)} / 12 months{result}"
