import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable

import pdfplumber
from pdfminer.pdfdocument import PDFException
from pdfminer.pdfparser import PDFSyntaxError
from pdfplumber.utils.exceptions import PdfminerException

from .conversion import normalize_frequency


class PDFExtractionError(Exception):
    """Raised when a PDF does not contain supported, readable income fields."""


def _match(pattern: str, text: str, label: str) -> str:
    found = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
    if not found:
        raise PDFExtractionError(f"Could not find {label}.")
    return found.group(1).strip()


def _amount(value: str, label: str) -> Decimal:
    try:
        return Decimal(value.replace(",", "").replace("$", "").strip())
    except (InvalidOperation, ValueError) as exc:
        raise PDFExtractionError(f"Could not read numeric {label}.") from exc


def _optional_line(pattern: str, text: str) -> str:
    found = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
    return found.group(1).strip() if found else ""


def _amount_text(value: Decimal) -> str:
    return format(value, "f")


def _annualized_pay(amount: Decimal, frequency: str, hours_per_week: Decimal | None) -> Decimal:
    periods_per_year = {
        "weekly": Decimal("52"),
        "bi-weekly": Decimal("26"),
        "semi-monthly": Decimal("24"),
        "monthly": Decimal("12"),
        "annual": Decimal("1"),
    }
    if frequency == "hourly":
        if hours_per_week is None or hours_per_week <= 0:
            raise PDFExtractionError("Hourly paystub is missing valid hours per week.")
        return amount * hours_per_week * Decimal("52")
    return amount * periods_per_year[frequency]


def _read_pdf(path: str | Path) -> str:
    source = Path(path)
    try:
        with pdfplumber.open(source) as document:
            text = "\n".join(page.extract_text() or "" for page in document.pages)
    except (OSError, ValueError, PDFException, PDFSyntaxError, PdfminerException) as exc:
        raise PDFExtractionError(f"Could not read PDF '{source}': {exc}") from exc
    if not text.strip():
        raise PDFExtractionError(
            f"PDF '{source}' contains no readable text; scanned PDFs need manual entry."
        )
    return text


def _parse_document(text: str) -> dict:
    box_1_text = _optional_line(
        r"^\s*(?:W-2\s+)?Box\s*1(?:\s+Wages[^:]*)?\s*:\s*\$?\s*([\d,]+(?:\.\d{1,2})?)",
        text,
    )
    gross_text = _optional_line(
        r"^\s*Gross Pay\s*:\s*\$?\s*([\d,]+(?:\.\d{1,2})?)", text
    )
    if not box_1_text and not gross_text:
        raise PDFExtractionError("No supported paystub fields or W-2 Box 1 wages were found.")

    name = _optional_line(r"^\s*(?:Employee|Employee name)\s*:\s*(.+)$", text)
    if not name:
        raise PDFExtractionError("Could not find the employee name.")

    applicant = {
        "name": name,
        "job_title": _match(r"^\s*Job Title\s*:\s*(.+)$", text, "job title"),
        "soc_code": _match(r"^\s*SOC Code\s*:\s*(.+)$", text, "SOC code"),
        "state": _match(r"^\s*State\s*:\s*(.+)$", text, "state"),
    }
    document_data: dict[str, object] = {}
    income_items: list[dict] = []

    if box_1_text:
        box_1 = _amount(box_1_text, "W-2 Box 1 wages")
        document_data["w2_box_1"] = _amount_text(box_1)

    if gross_text:
        gross = _amount(gross_text, "gross pay")
        frequency_text = _match(r"^\s*Pay Frequency\s*:\s*(.+)$", text, "pay frequency")
        frequency = normalize_frequency(frequency_text)
        if frequency is None:
            raise PDFExtractionError(f"Unsupported pay frequency '{frequency_text}'.")
        pay_period = _optional_line(r"^\s*Pay Period Number\s*:\s*(\d+)\s*$", text)
        if not pay_period:
            raise PDFExtractionError(
                "Could not find the pay period number needed to verify YTD gross."
            )
        pay_date = _optional_line(r"^\s*Pay Date\s*:\s*(.+)$", text)
        ytd_text = _match(
            r"^\s*YTD Gross\s*:\s*\$?\s*([\d,]+(?:\.\d{1,2})?)", text, "YTD gross"
        )
        hours_text = _optional_line(r"^\s*Hours per Week\s*:\s*([\d.]+)\s*$", text)
        hours = _amount(hours_text, "hours per week") if hours_text else None
        annualized = _annualized_pay(gross, frequency, hours)
        income_item = {
            "type": "base",
            "amount": _amount_text(gross),
            "frequency": frequency,
        }
        if hours is not None:
            income_item["hours_per_week"] = _amount_text(hours)
        income_items.append(income_item)
        document_data.update({
            "gross_pay_per_period": _amount_text(gross),
            "pay_frequency": frequency,
            "periods_elapsed": int(pay_period) if pay_period else None,
            "pay_date": pay_date or None,
            "ytd_gross": _amount_text(_amount(ytd_text, "YTD gross")),
            "annualized_income": _amount_text(annualized),
        })
        document_data = {
            key: value for key, value in document_data.items() if value is not None
        }

    if not income_items and "w2_box_1" in document_data:
        income_items.append({
            "type": "base",
            "amount": document_data["w2_box_1"],
            "frequency": "annual",
        })
    if not income_items:
        raise PDFExtractionError("No supported paystub fields or W-2 Box 1 wages were found.")

    return {
        "applicant": applicant,
        "income_items": income_items,
        "debts": [],
        "document_data": document_data,
    }


def extract_pdf(path: str | Path) -> dict:
    """Extract one fictional or user-supplied paystub/W-2 into calculator input."""
    return _parse_document(_read_pdf(path))


def extract_pdfs(paths: Iterable[str | Path]) -> dict:
    """Extract one paystub and optionally one W-2, combining their cross-check data."""
    results = [extract_pdf(path) for path in paths]
    if not results:
        raise PDFExtractionError("Provide at least one PDF.")

    paystubs = [
        result for result in results
        if "gross_pay_per_period" in result["document_data"]
    ]
    w2_documents = [
        result for result in results
        if "w2_box_1" in result["document_data"]
    ]
    if len(paystubs) > 1 or len(w2_documents) > 1:
        raise PDFExtractionError("Provide no more than one paystub and one W-2 PDF.")
    if len(results) > 1:
        names = {
            result["applicant"]["name"].casefold()
            for result in results
        }
        if len(names) != 1:
            raise PDFExtractionError("The PDF files do not appear to belong to the same applicant.")

    primary = paystubs[0] if paystubs else results[0]
    combined = {
        "applicant": dict(primary["applicant"]),
        "income_items": list(primary["income_items"]),
        "debts": [],
        "document_data": dict(primary["document_data"]),
    }
    for document in w2_documents:
        if document is not primary:
            combined["document_data"]["w2_box_1"] = document["document_data"]["w2_box_1"]
    return combined
