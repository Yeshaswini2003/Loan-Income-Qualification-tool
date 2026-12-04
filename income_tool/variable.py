from decimal import Decimal
from typing import Optional

from .models import Flag, Severity


VARIABLE_TYPES = {"overtime", "bonus", "commission"}


def average_variable_income(item: dict, stated_monthly: Decimal) -> tuple[Decimal, list[Flag]]:
    item_type = str(item.get("type", "")).lower()
    if item_type not in VARIABLE_TYPES:
        return stated_monthly, []

    history = item.get("history")
    if history is None:
        return stated_monthly, [Flag(
            "UNVERIFIED_VARIABLE_INCOME",
            Severity.WARN,
            f"{item_type.title()} income has no two-year history and uses the stated amount.",
        )]
    if not isinstance(history, dict):
        raise ValueError("history must be an object")

    year_1_present = "year_1" in history
    year_2_present = "year_2" in history
    if not year_1_present and not year_2_present:
        raise ValueError("history must contain year_1 or year_2")

    def parse(value: object) -> Optional[Decimal]:
        if isinstance(value, bool) or value is None:
            return None
        try:
            parsed = Decimal(str(value))
        except Exception:
            return None
        return parsed if parsed.is_finite() else None

    year_1 = parse(history.get("year_1")) if year_1_present else None
    year_2 = parse(history.get("year_2")) if year_2_present else None

    if (year_1_present and year_1 is None) or (year_2_present and year_2 is None):
        raise ValueError("history values must be numeric")
    if (year_1 is not None and year_1 < 0) or (year_2 is not None and year_2 < 0):
        raise ValueError("history values must not be negative")

    if year_1 is not None and year_2 is not None:
        if year_1 < year_2:
            return year_1 / Decimal("12"), [Flag(
                "DECLINING_INCOME",
                Severity.WARN,
                f"{item_type.title()} income declined from the prior year; only the most recent year is used.",
            )]
        return (year_1 + year_2) / Decimal("24"), []

    one_year = year_1 if year_1 is not None else year_2
    return one_year / Decimal("12"), [Flag(
        "INSUFFICIENT_HISTORY",
        Severity.WARN,
        f"{item_type.title()} income has only one year of history; it is divided by 12.",
    )]
