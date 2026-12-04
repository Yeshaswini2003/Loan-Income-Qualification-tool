from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Optional

from .conversion import format_benchmark_money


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

    def to_dict(self) -> dict:
        return {
            "items": [item.to_dict() for item in self.items],
            "total_monthly_income": str(self.total_monthly_income),
            "dti": None if self.dti is None else str(self.dti),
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
        }

    def to_json(self) -> str:
        import json
        return json.dumps(self.to_dict(), indent=2)

    def to_text(self) -> str:
        lines = [
            "Loan Income Qualification Summary",
            f"Applicant: {self.applicant_name or 'Not provided'}",
            f"Job: {self.job_title or 'Not provided'}",
            f"State: {self.state or 'Not provided'}",
            f"Status: {self.status}",
            f"Qualifying monthly income: ${self.total_monthly_income:,.2f}",
        ]
        if self.dti is not None:
            lines.append(f"DTI: {self.dti:.2%}")
        else:
            lines.append("DTI: N/A")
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
            if self.benchmark.get("status") == "not_applicable":
                lines.append(f"- {self.benchmark.get('reason', 'No base pay to compare')}")
            elif self.benchmark.get("status") == "available":
                lines.append(
                    f"- BLS OEWS 2025; geographic level: {self.benchmark.get('geographic_level', 'Unavailable')}"
                )
                lines.append(f"- 10th percentile: {format_benchmark_money(self.benchmark.get('a_pct10'))}")
                lines.append(f"- Median: {format_benchmark_money(self.benchmark.get('a_median'))}")
                lines.append(f"- 90th percentile: {format_benchmark_money(self.benchmark.get('a_pct90'))}")
            else:
                lines.append(f"- Unavailable: {self.benchmark.get('reason', 'No benchmark data.')}")
        if self.rounding_note:
            lines.append(self.rounding_note)
        return "\n".join(lines)

    def to_html(self) -> str:
        from .report import to_html
        return to_html(self)


class ValidationFailed(Exception):
    def __init__(self, errors: list[dict]):
        super().__init__("Input validation failed")
        self.errors = errors
