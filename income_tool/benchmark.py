import csv
from decimal import Decimal
from pathlib import Path
from typing import Optional

from .models import Flag, Severity


STATE_ABBR_TO_NAME = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia",
}


def normalize_state_name(state: str) -> str:
    normalized = state.strip()
    full_name = STATE_ABBR_TO_NAME.get(normalized.upper(), normalized)
    return full_name.casefold()


def load_lookup(path: str) -> dict[tuple[str, str], dict[str, Optional[Decimal]]]:
    lookup: dict[tuple[str, str], dict[str, Optional[Decimal]]] = {}
    if not Path(path).is_file():
        return lookup
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            soc = (row.get("soc_code") or "").strip()
            area = (row.get("area") or "").strip().lower()
            if not soc or not area:
                continue
            def amount(name: str) -> Optional[Decimal]:
                value = (row.get(name) or "").strip()
                if not value:
                    return None
                try:
                    parsed = Decimal(value)
                    return parsed if parsed.is_finite() else None
                except Exception:
                    return None
            lookup[(soc, area)] = {
                "occupation_title": (row.get("occupation_title") or "").strip(),
                "area": (row.get("area") or "").strip(),
                "p10": amount("a_pct10"),
                "median": amount("a_median"),
                "p90": amount("a_pct90"),
                "top_coded": (row.get("top_coded_pct90") or "").strip().lower() == "true",
            }
    return lookup


def benchmark_check(applicant: dict, annual_base_pay: Decimal, benchmarks_path: str) -> tuple[object, list[Flag]]:
    soc = str(applicant.get("soc_code", "")).strip()
    state = str(applicant.get("state", "")).strip()
    occupation_title = str(applicant.get("job_title", "")).strip()
    if not soc or not state:
        return {
            "status": "unavailable",
            "reason": "SOC code and state are required for a benchmark.",
            "occupation_title": occupation_title,
            "area": state or "Unavailable",
            "annual_base_pay": str(annual_base_pay),
        }, []

    lookup = load_lookup(benchmarks_path)
    if not lookup:
        return {
            "status": "unavailable",
            "reason": f"Benchmark file '{benchmarks_path}' is unavailable.",
            "occupation_title": occupation_title,
            "area": state,
            "annual_base_pay": str(annual_base_pay),
        }, []

    key = (soc, normalize_state_name(state))
    row = lookup.get(key)
    level = "State"
    if row is None:
        row = lookup.get((soc, "national"))
        level = "National"
    if row is None:
        return {
            "status": "unavailable",
            "reason": f"No exact state row or national fallback for SOC {soc}.",
            "geographic_level": level,
            "occupation_title": occupation_title,
            "area": state,
            "annual_base_pay": str(annual_base_pay),
        }, []

    result = {
        "status": "available",
        "source": "BLS OEWS",
        "data_year": "2025",
        "geographic_level": level,
        "occupation_title": row["occupation_title"] or occupation_title,
        "area": row["area"],
        "annual_base_pay": str(annual_base_pay),
        "a_pct10": None if row["p10"] is None else str(row["p10"]),
        "a_median": None if row["median"] is None else str(row["median"]),
        "a_pct90": None if row["p90"] is None else str(row["p90"]),
        "top_coded_pct90": row["top_coded"],
    }
    unavailable_fields = []
    if row["p10"] is None:
        unavailable_fields.append("10th percentile")
    if row["median"] is None:
        unavailable_fields.append("median")
    if row["top_coded"]:
        unavailable_fields.append("90th percentile (top-coded)")
    elif row["p90"] is None:
        unavailable_fields.append("90th percentile")
    result["unavailable_fields"] = unavailable_fields
    flags: list[Flag] = []
    if row["p10"] is not None and annual_base_pay < row["p10"]:
        flags.append(Flag("LOW_VS_P10", Severity.WARN, "Annual base pay is below the BLS 10th percentile."))
    if row["p90"] is not None and annual_base_pay > row["p90"]:
        flags.append(Flag("HIGH_VS_P90", Severity.WARN, "Annual base pay is above the BLS 90th percentile."))
    if row["median"] is not None and annual_base_pay > Decimal("2") * row["median"]:
        flags.append(Flag("EXTREME_VS_MEDIAN", Severity.HIGH, "Annual base pay is more than twice the local median."))
    return result, flags
