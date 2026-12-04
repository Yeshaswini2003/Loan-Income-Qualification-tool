from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Optional

from .conversion import format_benchmark_money, format_money


class Severity(str, Enum):
    INFO = "INFO"
    WARN = "WARN"
    HIGH = "HIGH"


@dataclass(frozen=True)
class Flag:
    code: str
    severity: Severity
    message: str

    def to_dict(self) -> dict:
        return {"code": self.code, "severity": self.severity.value, "message": self.message}


@dataclass(frozen=True)
class IncomeItem:
    type: str
    amount: Decimal
    frequency: str
    hours_per_week: Optional[Decimal] = None
    history: Optional[dict] = None


@dataclass(frozen=True)
class Debt:
    name: str
    monthly_payment: Decimal


@dataclass(frozen=True)
class Applicant:
    name: str = ""
    job_title: str = ""
    soc_code: str = ""
    state: str = ""
    area: str = ""


@dataclass(frozen=True)
class ItemResult:
    type: str
    frequency: str
    unrounded_monthly_amount: Decimal
    monthly_amount: Decimal
    formula: str

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "frequency": self.frequency,
            "monthly_amount": str(self.monthly_amount),
            "formula": self.formula,
        }


@dataclass
class QualificationResult:
    items: list[ItemResult]
    total_monthly_income: Decimal
    dti: Optional[Decimal] = None
    flags: list[Flag] = field(default_factory=list)
    benchmark: object = "unavailable"
    status: str = "OK"
    assumptions: list[str] = field(default_factory=list)
    rounding_note: Optional[str] = None
    applicant_name: str = ""
    job_title: str = ""
    state: str = ""
    debts_listed: bool = False
    audit_trail: dict = field(default_factory=dict)
    cross_checks: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "items": [item.to_dict() for item in self.items],
            "total_monthly_income": str(self.total_monthly_income),
            "dti": None if self.dti is None else format(self.dti, ".2f"),
            "flags": [flag.to_dict() for flag in self.flags],
            "benchmark": self.benchmark,
            "status": self.status,
            "assumptions": self.assumptions,
            "rounding_note": self.rounding_note,
            "applicant": {
                "name": self.applicant_name,
                "job_title": self.job_title,
                "state": self.state,
            },
            "debts_listed": self.debts_listed,
            "audit_trail": self.audit_trail,
            "cross_checks": self.cross_checks,
        }

    def to_json(self) -> str:
        import json
        return json.dumps(self.to_dict(), indent=2)

    def dti_display(self) -> str:
        if self.dti is None:
            return "N/A"
        display = f"{self.dti:.2%}"
        if self.dti == 0 and not self.debts_listed:
            return f"{display} (no debts listed)"
        return display

    def review_reason(self) -> str:
        if self.status == "OK":
            return "No review needed."
        summaries = []
        for severity in (Severity.WARN, Severity.HIGH):
            codes = [flag.code for flag in self.flags if flag.severity == severity]
            summary = f"{severity.value}: {len(codes)}"
            if codes:
                summary += f" [{', '.join(codes)}]"
            summaries.append(summary)
        return f"Review reason: {'; '.join(summaries)}."

    def benchmark_report_lines(self) -> list[str]:
        if not isinstance(self.benchmark, dict):
            return ["Benchmark unavailable."]
        if self.benchmark.get("status") == "not_applicable":
            return [str(self.benchmark.get("reason", "No base pay to compare"))]

        annual_base_pay = self.benchmark.get("annual_base_pay")
        lines = []
        if annual_base_pay is not None:
            base_pay = Decimal(str(annual_base_pay))
            lines.append(f"Applicant annual base pay: {format_money(base_pay)}")
            if self.benchmark.get("status") == "available":
                comparisons = (
                    ("a_pct10", "10th percentile"),
                    ("a_median", "median"),
                    ("a_pct90", "90th percentile"),
                )
                positions = []
                for field, label in comparisons:
                    value = self.benchmark.get(field)
                    if value is None:
                        if field == "a_pct90" and self.benchmark.get("top_coded_pct90"):
                            positions.append("90th percentile is top-coded")
                        else:
                            positions.append(f"{label} unavailable")
                        continue
                    percentile = Decimal(str(value))
                    if base_pay < percentile:
                        relation = "below"
                    elif base_pay > percentile:
                        relation = "above"
                    else:
                        relation = "at"
                    positions.append(
                        f"{relation} {label} ({format_benchmark_money(str(value))})"
                    )
                lines.append(f"Relative to percentiles: {'; '.join(positions)}.")
            else:
                lines.append("Relative to percentiles: unavailable (benchmark unavailable).")

        if self.benchmark.get("status") == "available":
            lines.append(
                f"Source: BLS OEWS {self.benchmark.get('data_year', 'Unavailable')}; "
                f"geographic level: {self.benchmark.get('geographic_level', 'Unavailable')}."
            )
        else:
            lines.append(f"Benchmark unavailable: {self.benchmark.get('reason', 'No benchmark data.')}")
        return lines

    def cross_check_report_lines(self) -> list[str]:
        lines = []
        for key, label in (("ytd", "YTD"), ("w2", "W-2")):
            check = self.cross_checks.get(key, {})
            expected = check.get("expected")
            actual = check.get("actual")
            difference = check.get("difference_percent")
            tolerance = check.get("tolerance")
            status = check.get("status", "skipped")
            if status == "skipped":
                reason = check.get("reason", "Comparison data was not provided.")
                lines.append(f"{label}: skipped - {reason}")
                continue
            expected_text = "not available" if expected is None else f"${Decimal(str(expected)):,.2f}"
            actual_text = "not available" if actual is None else f"${Decimal(str(actual)):,.2f}"
            difference_text = "not available" if difference is None else f"{Decimal(str(difference)):.2f}%"
            tolerance_text = "not available" if tolerance is None else f"{Decimal(str(tolerance)):.2%}"
            line = (
                f"{label}: {status}; expected {expected_text}; "
                f"actual {actual_text}; difference {difference_text}; tolerance {tolerance_text}."
            )
            lines.append(line)
        return lines

    def to_text(self) -> str:
        lines = [
            "Loan Income Qualification Summary",
            f"Applicant: {self.applicant_name or 'Not provided'}",
            f"Job: {self.job_title or 'Not provided'}",
            f"State: {self.state or 'Not provided'}",
            f"Status: {self.status}",
            self.review_reason(),
            f"Qualifying monthly income: ${self.total_monthly_income:,.2f}",
            f"DTI: {self.dti_display()}",
        ]
        for flag in self.flags:
            lines.append(f"{flag.severity.value} [{flag.code}] {flag.message}")
        lines.append("")
        lines.append("Income items:")
        for item in self.items:
            lines.append(f"- {item.type}: ${item.monthly_amount:,.2f}/mo; {item.formula}")
        if isinstance(self.benchmark, dict):
            lines.append("")
            label = self.benchmark.get("occupation_title") or self.job_title or "Occupation unavailable"
            area = self.benchmark.get("area") or self.state or "Location unavailable"
            lines.append(f"Benchmark: {label} - {area}")
            lines.extend(f"- {line}" for line in self.benchmark_report_lines())
        if self.rounding_note:
            lines.append(self.rounding_note)
        lines.append("")
        lines.append("Cross-checks:")
        lines.extend(f"- {line}" for line in self.cross_check_report_lines())
        lines.append("")
        lines.append("Assumptions:")
        lines.extend(f"- {assumption}" for assumption in self.assumptions)
        return "\n".join(lines)

    def to_html(self) -> str:
        from .report import to_html
        return to_html(self)


class ValidationFailed(Exception):
    def __init__(self, errors: list[dict]):
        super().__init__("Input validation failed")
        self.errors = errors
