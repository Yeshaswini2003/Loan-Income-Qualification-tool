from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


OUTPUT_DIR = Path("examples/pdfs")


def build_pdf(path: Path, title: str, rows: list[tuple[str, str]]) -> None:
    styles = getSampleStyleSheet()
    document = SimpleDocTemplate(str(path), pagesize=letter, title=title, invariant=1)
    content = [
        Paragraph("FICTIONAL SAMPLE - NOT A REAL PERSON OR TAX DOCUMENT", styles["Title"]),
        Spacer(1, 16),
        Paragraph(title, styles["Heading2"]),
        Spacer(1, 10),
    ]
    content.extend(Paragraph(f"{label}: {value}", styles["Normal"]) for label, value in rows)
    document.build(content)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    build_pdf(
        OUTPUT_DIR / "paystub_jane_sample.pdf",
        "Pay Statement - Fictional Example Employer LLC",
        [
            ("Employee", "Jane Q. Sample"),
            ("Employer", "Fictional Example Employer LLC"),
            ("SSN", "000-00-0000"),
            ("Job Title", "Data Scientist"),
            ("SOC Code", "15-2051"),
            ("State", "Texas"),
            ("Pay Frequency", "Bi-weekly"),
            ("Gross Pay", "$3,000.00"),
            ("Pay Period Number", "12"),
            ("Pay Date", "06/13/2025"),
            ("YTD Gross", "$36,000.00"),
        ],
    )
    build_pdf(
        OUTPUT_DIR / "paystub_mismatch.pdf",
        "Pay Statement - Fictional Example Employer LLC - Mismatch Test",
        [
            ("Employee", "Jane Q. Sample"),
            ("Employer", "Fictional Example Employer LLC"),
            ("SSN", "000-00-0000"),
            ("Job Title", "Data Scientist"),
            ("SOC Code", "15-2051"),
            ("State", "Texas"),
            ("Pay Frequency", "Bi-weekly"),
            ("Gross Pay", "$3,000.00"),
            ("Pay Period Number", "12"),
            ("Pay Date", "06/13/2025"),
            ("YTD Gross", "$28,800.00"),
        ],
    )
    build_pdf(
        OUTPUT_DIR / "w2_jane_sample.pdf",
        "W-2 Wage Statement - Fictional Example Employer LLC",
        [
            ("Employee name", "Jane Q. Sample"),
            ("Employer", "Fictional Example Employer LLC"),
            ("SSN", "000-00-0000"),
            ("Job Title", "Data Scientist"),
            ("SOC Code", "15-2051"),
            ("State", "Texas"),
            ("Box 1 Wages, tips, other compensation", "$78,000.00"),
        ],
    )
    print(f"Generated three fictional sample PDFs in {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
