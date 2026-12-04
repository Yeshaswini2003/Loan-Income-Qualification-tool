from decimal import Decimal, InvalidOperation
from typing import Optional


INCOME_TYPES = {"base", "overtime", "bonus", "commission", "rental", "other"}


def parse_decimal(value: object, field: str, errors: list[dict]) -> Optional[Decimal]:
    if isinstance(value, bool) or value is None:
        errors.append({"field": field, "message": "must be a numeric value"})
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        errors.append({"field": field, "message": "must be a numeric value"})
        return None
    if not parsed.is_finite():
        errors.append({"field": field, "message": "must be a finite numeric value"})
        return None
    return parsed
