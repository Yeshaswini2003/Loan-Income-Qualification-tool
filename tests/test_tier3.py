import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pdfplumber
import pytest

from income_tool import qualify
from income_tool.cli import main as cli_main
from income_tool.models import ValidationFailed
from income_tool.pdf_extract import PDFExtractionError, extract_pdf, extract_pdfs


SAMPLE_PDFS = Path("examples/pdfs")


def document_payload():
    return {
        "income_items": [{"type": "base", "amount": "3000", "frequency": "bi-weekly"}],
        "document_data": {
            "gross_pay_per_period": "3000",
            "periods_elapsed": 12,
            "ytd_gross": "36000",
            "annualized_income": "78000",
        },
    }


def test_fictional_paystub_pdf_extracts_income_and_period_data():
    extracted = extract_pdf(SAMPLE_PDFS / "paystub_jane_sample.pdf")
    assert extracted["applicant"]["name"] == "Jane Q. Sample"
    assert extracted["applicant"]["job_title"] == "Data Scientist"
    assert extracted["applicant"]["soc_code"] == "15-2051"
    assert extracted["applicant"]["state"] == "Texas"
    assert extracted["income_items"] == [{
        "type": "base",
        "amount": "3000.00",
        "frequency": "bi-weekly",
    }]
    assert extracted["document_data"]["periods_elapsed"] == 12
    assert extracted["document_data"]["pay_date"] == "06/13/2025"
    assert extracted["document_data"]["ytd_gross"] == "36000.00"


def test_fictional_w2_pdf_extracts_box_1_as_annual_income():
    extracted = extract_pdf(SAMPLE_PDFS / "w2_jane_sample.pdf")
    assert extracted["applicant"]["name"] == "Jane Q. Sample"
    assert extracted["applicant"]["job_title"] == "Data Scientist"
    assert extracted["applicant"]["soc_code"] == "15-2051"
    assert extracted["applicant"]["state"] == "Texas"
    assert extracted["document_data"]["w2_box_1"] == "78000.00"
    assert extracted["income_items"] == [{
        "type": "base",
        "amount": "78000.00",
        "frequency": "annual",
    }]


def test_sample_pdf_documents_are_obviously_fictional():
    for path in SAMPLE_PDFS.glob("*.pdf"):
        with pdfplumber.open(path) as document:
            text = "\n".join(page.extract_text() or "" for page in document.pages)
        assert "FICTIONAL SAMPLE" in text
        assert "Jane Q. Sample" in text
        assert "Fictional Example Employer LLC" in text
        assert "000-00-0000" in text


def test_combined_paystub_and_w2_match_ytd_and_annualized_amounts():
    extracted = extract_pdfs([
        SAMPLE_PDFS / "paystub_jane_sample.pdf",
        SAMPLE_PDFS / "w2_jane_sample.pdf",
    ])
    result = qualify(extracted, benchmarks_path="missing.csv")
    assert result.total_monthly_income == Decimal("6500.00")
    assert not any(flag.code in {"YTD_MISMATCH", "W2_ANNUAL_MISMATCH"} for flag in result.flags)
    assert result.cross_checks["ytd"]["status"] == "passed"
    assert result.cross_checks["w2"]["status"] == "passed"
    assert result.to_dict()["cross_checks"] == result.cross_checks
    assert result.to_dict()["audit_trail"]["cross_checks"] == result.cross_checks
    assert "YTD: passed;" in result.to_text()
    assert "<h2>Cross-checks</h2>" in result.to_html()
    assert "W-2: passed;" in result.to_html()


def test_w2_alone_does_not_compare_against_a_missing_annualization():
    result = qualify(extract_pdf(SAMPLE_PDFS / "w2_jane_sample.pdf"), benchmarks_path="missing.csv")
    assert result.total_monthly_income == Decimal("6500.00")
    assert not any(flag.code == "W2_ANNUAL_MISMATCH" for flag in result.flags)
    assert result.cross_checks["ytd"]["status"] == "skipped"
    assert result.cross_checks["w2"]["status"] == "skipped"
    assert result.cross_checks["w2"]["reason"]
    assert "YTD: skipped - Paystub YTD data was not provided." in result.to_text()
    assert "YTD: skipped - Paystub YTD data was not provided." in result.to_html()
    assert "W-2: skipped - W-2 Box 1 or annualized pay was not provided." in result.to_text()
    assert "W-2: skipped - W-2 Box 1 or annualized pay was not provided." in result.to_html()


def test_ytd_mismatch_flagged_above_five_percent():
    payload = document_payload()
    payload["document_data"]["ytd_gross"] = "30000"
    result = qualify(payload, benchmarks_path="missing.csv")
    assert any(flag.code == "YTD_MISMATCH" for flag in result.flags)


def test_ytd_exactly_five_percent_difference_is_not_flagged():
    payload = document_payload()
    payload["document_data"]["ytd_gross"] = "34200"
    result = qualify(payload, benchmarks_path="missing.csv")
    assert not any(flag.code == "YTD_MISMATCH" for flag in result.flags)


def test_ytd_difference_within_five_percent_is_not_flagged():
    payload = document_payload()
    payload["document_data"]["ytd_gross"] = "35000"
    result = qualify(payload, benchmarks_path="missing.csv")

    assert result.cross_checks["ytd"]["status"] == "passed"
    assert not any(flag.code == "YTD_MISMATCH" for flag in result.flags)


def test_mismatch_paystub_pdf_raises_ytd_mismatch():
    result = qualify(
        extract_pdf(SAMPLE_PDFS / "paystub_mismatch.pdf"),
        benchmarks_path="missing.csv",
    )

    assert result.cross_checks["ytd"]["status"] == "mismatch"
    assert result.cross_checks["ytd"]["difference_percent"] == "20.00"
    assert any(flag.code == "YTD_MISMATCH" for flag in result.flags)


def test_ytd_tolerance_is_configurable():
    payload = document_payload()
    payload["document_data"]["ytd_gross"] = "30000"
    result = qualify(payload, benchmarks_path="missing.csv", config={"ytd_tolerance": "0.20"})
    assert not any(flag.code == "YTD_MISMATCH" for flag in result.flags)


def test_w2_box_1_mismatch_compared_with_annualized_pay():
    payload = document_payload()
    payload["document_data"]["w2_box_1"] = "90000"
    result = qualify(payload, benchmarks_path="missing.csv")
    assert any(flag.code == "W2_ANNUAL_MISMATCH" for flag in result.flags)
    assert result.cross_checks["w2"]["status"] == "mismatch"


def test_w2_tolerance_defaults_to_ten_percent_and_boundary_passes():
    payload = document_payload()
    payload["document_data"]["w2_box_1"] = "85800"

    result = qualify(payload, benchmarks_path="missing.csv")

    assert result.cross_checks["w2"]["status"] == "passed"
    assert result.cross_checks["w2"]["difference_percent"] == "10.00"
    assert result.cross_checks["w2"]["tolerance"] == "0.10"
    assert result.to_dict()["audit_trail"]["config"]["w2_tolerance"] == "0.10"


def test_w2_tolerance_is_strict_above_boundary_and_configurable():
    payload = document_payload()
    payload["document_data"]["w2_box_1"] = "85807.81"
    over_boundary = qualify(payload, benchmarks_path="missing.csv")
    assert over_boundary.cross_checks["w2"]["status"] == "mismatch"

    payload["document_data"]["w2_box_1"] = "90000"
    relaxed = qualify(
        payload,
        benchmarks_path="missing.csv",
        config={"w2_tolerance": "0.20"},
    )
    assert relaxed.cross_checks["w2"]["status"] == "passed"
    assert relaxed.cross_checks["w2"]["tolerance"] == "0.20"


def test_rental_haircut_is_applied_and_recorded_in_audit_json():
    payload = {"income_items": [{"type": "rental", "amount": "1000", "frequency": "monthly"}]}
    result = qualify(payload, benchmarks_path="missing.csv", config={"rental_haircut": "0.75"})
    assert result.total_monthly_income == Decimal("750.00")
    assert "0.75 rental haircut" in result.items[0].formula

    audit = json.loads(result.to_json())["audit_trail"]
    assumption = "Rental income is counted at 75%."
    assert assumption in result.assumptions
    assert assumption in result.to_text()
    assert assumption in result.to_html()
    assert assumption in result.to_json()
    assert audit["input"]["income_items"][0]["amount"] == "1000"
    assert audit["config"]["rental_haircut"] == "0.75"
    assert audit["formulas"][0]["formula"] == result.items[0].formula
    assert audit["flags"] == [flag.to_dict() for flag in result.flags]


def test_audit_trail_records_benchmark_source_year_and_timestamp():
    result = qualify({
        "applicant": {
            "job_title": "Data Scientist",
            "soc_code": "15-2051",
            "state": "Texas",
        },
        "income_items": [{"type": "base", "amount": "120000", "frequency": "annual"}],
    })
    audit = result.to_dict()["audit_trail"]

    assert audit["benchmark"] == {"source": "BLS OEWS", "year": "2025"}
    generated_at = datetime.fromisoformat(audit["generated_at"])
    assert generated_at.tzinfo is not None


def test_default_rental_haircut_leaves_rent_unchanged():
    result = qualify(
        {"income_items": [{"type": "rental", "amount": "1000", "frequency": "monthly"}]},
        benchmarks_path="missing.csv",
    )
    assert result.total_monthly_income == Decimal("1000.00")
    assert "rental haircut" not in result.items[0].formula
    assert "Rental income is counted at 100%." in result.assumptions


def test_variable_income_share_flag_is_strictly_above_25_percent():
    at_boundary = {
        "income_items": [
            {"type": "base", "amount": "300", "frequency": "monthly"},
            {"type": "overtime", "amount": 1, "frequency": "annual",
             "history": {"year_1": 1200, "year_2": 1200}},
        ],
    }
    above_boundary = {
        "income_items": [
            {"type": "base", "amount": "300", "frequency": "monthly"},
            {"type": "overtime", "amount": 1, "frequency": "annual",
             "history": {"year_1": 1800, "year_2": 1800}},
        ],
    }
    at_result = qualify(at_boundary, benchmarks_path="missing.csv")
    above_result = qualify(above_boundary, benchmarks_path="missing.csv")
    assert not any(flag.code == "VARIABLE_INCOME_SHARE" for flag in at_result.flags)
    assert any(flag.code == "VARIABLE_INCOME_SHARE" for flag in above_result.flags)


def test_hourly_overtime_without_history_gets_specific_flag():
    result = qualify({
        "income_items": [
            {"type": "base", "amount": "25", "frequency": "hourly", "hours_per_week": 40},
            {"type": "overtime", "amount": "500", "frequency": "monthly"},
        ],
    }, benchmarks_path="missing.csv")
    assert any(flag.code == "HOURLY_OT_NO_HISTORY" for flag in result.flags)


def test_cli_accepts_pdf_and_writes_audit_json(tmp_path, monkeypatch, capsys):
    output = tmp_path / "audit.json"
    html_output = tmp_path / "report.html"
    monkeypatch.setattr(sys, "argv", [
        "income-tool",
        "--pdf", str(SAMPLE_PDFS / "paystub_jane_sample.pdf"),
        "--pdf", str(SAMPLE_PDFS / "w2_jane_sample.pdf"),
        "--html", str(html_output),
        "--json", str(output),
    ])
    assert cli_main() == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("Loan Income Qualification Summary\n")
    assert "Applicant: Jane Q. Sample" in captured.out
    assert captured.out.endswith(f"Report written to {html_output} (Status: OK)\n")
    assert "Applicant: Jane Q. Sample" in html_output.read_text(encoding="utf-8")
    audit = json.loads(output.read_text(encoding="utf-8"))
    assert audit["audit_trail"]["input"]["document_data"]["w2_box_1"] == "78000.00"
    assert audit["audit_trail"]["config"]["ytd_tolerance"] == "0.05"


def test_cli_applies_config_from_input_json(tmp_path, monkeypatch, capsys):
    html_output = tmp_path / "report.html"
    monkeypatch.setattr(sys, "argv", [
        "income-tool", "--input", "examples/rental_haircut.json",
        "--html", str(html_output),
    ])

    assert cli_main() == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("Loan Income Qualification Summary\n")
    assert captured.out.endswith(f"Report written to {html_output} (Status: OK)\n")
    html = html_output.read_text(encoding="utf-8")
    assert "$750.00/mo" in html
    assert "0.75 rental haircut" in html


def test_cli_default_prints_summary_and_writes_html(tmp_path, monkeypatch, capsys):
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps({
        "applicant": {
            "name": "Jane Sample",
            "job_title": "Software Developer",
            "soc_code": "15-1252",
            "state": "California",
        },
        "income_items": [{"type": "base", "amount": "60000", "frequency": "annual"}],
        "debts": [{"name": "Car loan", "monthly_payment": "500"}],
    }), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["income-tool", "--input", str(input_path)])

    assert cli_main() == 0
    captured = capsys.readouterr()
    html_output = tmp_path / "out" / "report.html"
    assert captured.out.startswith("Loan Income Qualification Summary\n")
    assert "Applicant: Jane Sample" in captured.out
    assert "Status: OK" in captured.out
    assert "No review needed." in captured.out
    assert "Qualifying monthly income: $5,000.00" in captured.out
    assert "DTI: 10.00%" in captured.out
    assert "Income items:\n- base: $5,000.00/mo;" in captured.out
    assert "Benchmark:" in captured.out
    assert "Assumptions:" in captured.out
    assert captured.out.endswith("Report written to out\\report.html (Status: OK)\n")
    assert "$5,000.00/month" in html_output.read_text(encoding="utf-8")


def test_cli_no_html_skips_report_and_json_still_works(tmp_path, monkeypatch, capsys):
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps({
        "income_items": [{"type": "base", "amount": "60000", "frequency": "annual"}]
    }), encoding="utf-8")
    json_output = tmp_path / "audit.json"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", [
        "income-tool", "--input", str(input_path), "--no-html", "--json", str(json_output),
    ])

    assert cli_main() == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("Loan Income Qualification Summary\n")
    assert "Report written to" not in captured.out
    assert not (tmp_path / "out" / "report.html").exists()
    assert json.loads(json_output.read_text(encoding="utf-8"))["total_monthly_income"] == "5000.00"


@pytest.mark.parametrize("output_option", ["--html", "--json"])
def test_cli_creates_output_parent_directories(tmp_path, monkeypatch, output_option):
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps({
        "income_items": [{"type": "base", "amount": "60000", "frequency": "annual"}]
    }), encoding="utf-8")
    output_path = tmp_path / "nested" / "reports" / "report.out"
    arguments = ["income-tool", "--input", str(input_path)]
    if output_option == "--json":
        arguments.extend(["--html", str(tmp_path / "html-report.html")])
    arguments.extend([output_option, str(output_path)])
    monkeypatch.setattr(sys, "argv", arguments)

    assert cli_main() == 0
    assert output_path.is_file()


@pytest.mark.parametrize("output_option", ["--html", "--json"])
def test_cli_output_path_is_directory_fails_cleanly(tmp_path, monkeypatch, capsys, output_option):
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps({
        "income_items": [{"type": "base", "amount": "60000", "frequency": "annual"}]
    }), encoding="utf-8")
    output_path = tmp_path / "output-directory"
    output_path.mkdir()
    arguments = ["income-tool", "--input", str(input_path)]
    if output_option == "--json":
        arguments.extend(["--html", str(tmp_path / "report.html")])
    arguments.extend([output_option, str(output_path)])
    monkeypatch.setattr(sys, "argv", arguments)

    assert cli_main() == 1
    captured = capsys.readouterr()
    assert f"Could not write {output_path}:" in captured.err
    assert "Close the file if it is open elsewhere, or choose another path." in captured.err
    assert "Traceback" not in captured.err


@pytest.mark.parametrize("output_option", ["--html", "--json"])
def test_cli_permission_error_fails_cleanly(tmp_path, monkeypatch, capsys, output_option):
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps({
        "income_items": [{"type": "base", "amount": "60000", "frequency": "annual"}]
    }), encoding="utf-8")
    output_path = tmp_path / "protected" / "report.out"
    original_write_text = Path.write_text

    def deny_output_write(path, data, *args, **kwargs):
        if path == output_path:
            raise PermissionError("access denied")
        return original_write_text(path, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", deny_output_write)
    arguments = ["income-tool", "--input", str(input_path)]
    if output_option == "--json":
        arguments.extend(["--html", str(tmp_path / "report.html")])
    arguments.extend([output_option, str(output_path)])
    monkeypatch.setattr(sys, "argv", arguments)

    assert cli_main() == 1
    captured = capsys.readouterr()
    assert f"Could not write {output_path}: access denied." in captured.err
    assert "Close the file if it is open elsewhere, or choose another path." in captured.err
    assert "Traceback" not in captured.err


@pytest.mark.parametrize("input_content,expected_message", [
    (None, "Could not read input file"),
    ("{ malformed json", "Invalid JSON in"),
])
def test_cli_input_read_errors_are_clear(tmp_path, monkeypatch, capsys, input_content, expected_message):
    input_path = tmp_path / "input.json"
    if input_content is not None:
        input_path.write_text(input_content, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["income-tool", "--input", str(input_path)])

    assert cli_main() == 2
    captured = capsys.readouterr()
    assert expected_message in captured.err
    assert "Traceback" not in captured.err


def test_cli_validation_failure_stays_on_screen_with_exit_code_two(tmp_path, monkeypatch, capsys):
    input_path = tmp_path / "invalid.json"
    input_path.write_text(json.dumps({
        "income_items": [{"type": "base", "amount": "-1", "frequency": "monthly"}]
    }), encoding="utf-8")
    output_path = tmp_path / "report.html"
    monkeypatch.setattr(sys, "argv", [
        "income-tool", "--input", str(input_path), "--html", str(output_path),
    ])

    assert cli_main() == 2
    captured = capsys.readouterr()
    assert "Validation failed:" in captured.err
    assert "must not be negative" in captured.err
    assert captured.out == ""
    assert not output_path.exists()
    assert "Traceback" not in captured.err


def test_pdf_extraction_failure_has_clear_manual_entry_fallback(tmp_path, monkeypatch, capsys):
    bad_pdf = tmp_path / "not-a-pdf.pdf"
    bad_pdf.write_text("not a PDF", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["income-tool", "--pdf", str(bad_pdf)])
    assert cli_main() == 2
    captured = capsys.readouterr()
    error = captured.err
    assert "PDF extraction failed:" in error
    assert "Manual-entry fallback:" in error
    assert captured.out == ""
    assert "Traceback" not in error


def test_unrecognized_readable_pdf_raises_manual_entry_error(tmp_path):
    from reportlab.pdfgen import canvas

    path = tmp_path / "unrecognized.pdf"
    document = canvas.Canvas(str(path))
    document.drawString(72, 720, "This fictional document has no income fields.")
    document.save()
    with pytest.raises(PDFExtractionError, match="No supported paystub fields"):
        extract_pdf(path)


def test_paystub_without_period_number_requests_manual_entry(tmp_path):
    from reportlab.pdfgen import canvas

    path = tmp_path / "missing-period-number.pdf"
    document = canvas.Canvas(str(path))
    for index, line in enumerate([
        "FICTIONAL SAMPLE",
        "Employee: Jane Q. Sample",
        "Job Title: Data Scientist",
        "SOC Code: 15-2051",
        "State: Texas",
        "Pay Frequency: Bi-weekly",
        "Gross Pay: $3,000.00",
        "YTD Gross: $36,000.00",
    ]):
        document.drawString(72, 720 - index * 20, line)
    document.save()

    with pytest.raises(PDFExtractionError, match="pay period number"):
        extract_pdf(path)


@pytest.mark.parametrize(
    ("missing_label", "error_label"),
    [("Job Title", "job title"), ("SOC Code", "SOC code"), ("State", "state")],
)
def test_pdf_requires_job_title_soc_code_and_state(tmp_path, missing_label, error_label):
    from reportlab.pdfgen import canvas

    path = tmp_path / "missing-metadata.pdf"
    rows = [
        "FICTIONAL SAMPLE",
        "Employee: Jane Q. Sample",
        "Job Title: Data Scientist",
        "SOC Code: 15-2051",
        "State: Texas",
        "Box 1 Wages: $78,000.00",
    ]
    rows = [row for row in rows if not row.startswith(f"{missing_label}:")]
    document = canvas.Canvas(str(path))
    for index, line in enumerate(rows):
        document.drawString(72, 720 - index * 20, line)
    document.save()

    with pytest.raises(PDFExtractionError, match=f"Could not find {error_label}"):
        extract_pdf(path)


def test_pdf_failure_can_fall_back_to_manual_json(tmp_path, monkeypatch, capsys):
    bad_pdf = tmp_path / "not-a-pdf.pdf"
    bad_pdf.write_text("not a PDF", encoding="utf-8")
    manual = tmp_path / "manual.json"
    manual.write_text(json.dumps({
        "income_items": [{"type": "base", "amount": "60000", "frequency": "annual"}]
    }), encoding="utf-8")
    html_output = tmp_path / "report.html"
    monkeypatch.setattr(sys, "argv", [
        "income-tool", "--pdf", str(bad_pdf), "--input", str(manual),
        "--html", str(html_output),
    ])
    assert cli_main() == 0
    captured = capsys.readouterr()
    assert "Falling back to manual input" in captured.err
    assert captured.out.startswith("Loan Income Qualification Summary\n")
    assert captured.out.endswith(f"Report written to {html_output} (Status: OK)\n")
    assert "$5,000.00" in html_output.read_text(encoding="utf-8")
    assert "Traceback" not in captured.err


def test_pdf_and_missing_manual_fallback_report_clear_read_error(tmp_path, monkeypatch, capsys):
    bad_pdf = tmp_path / "not-a-pdf.pdf"
    bad_pdf.write_text("not a PDF", encoding="utf-8")
    missing_input = tmp_path / "missing.json"
    monkeypatch.setattr(sys, "argv", [
        "income-tool", "--pdf", str(bad_pdf), "--input", str(missing_input),
    ])

    assert cli_main() == 2
    captured = capsys.readouterr()
    assert "PDF extraction failed:" in captured.err
    assert f"Falling back to manual input: {missing_input}" in captured.err
    assert f"Could not read input file '{missing_input}':" in captured.err
    assert "Traceback" not in captured.err


def test_config_rejects_out_of_range_rental_haircut():
    with pytest.raises(ValidationFailed):
        qualify(
            {"income_items": [{"type": "rental", "amount": "1000", "frequency": "monthly"}]},
            config={"rental_haircut": "1.5"},
        )
