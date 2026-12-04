from decimal import Decimal
from typing import Optional

from .models import Flag, Severity


def calculate_dti(total_debt: Decimal, qualifying_income: Decimal, threshold: Decimal) -> tuple[Optional[Decimal], list[Flag]]:
    if qualifying_income == 0:
        if total_debt == 0:
            return None, []
        return None, [Flag(
            "ZERO_INCOME_DTI",
            Severity.HIGH,
            "DTI is unavailable because qualifying monthly income is zero.",
        )]
    dti = total_debt / qualifying_income
    if dti > threshold:
        return dti, [Flag(
            "HIGH_DTI",
            Severity.HIGH,
            f"Debt-to-income ratio of {dti:.2%} exceeds the {threshold:.2%} threshold.",
        )]
    return dti, []
