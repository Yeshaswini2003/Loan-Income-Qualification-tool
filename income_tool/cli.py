import argparse
import json
import sys
from pathlib import Path

from .api import qualify
from .models import ValidationFailed
from .pdf_extract import PDFExtractionError, extract_pdfs


def _write_output(path: str, content: str) -> bool:
    try:
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8")
    except OSError as exc:
        reason = str(exc).replace("\r", " ").replace("\n", " ")
        print(
            f"Could not write {path}: {reason}. "
            "Close the file if it is open elsewhere, or choose another path.",
            file=sys.stderr,
        )
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Loan Income Qualification Tool")
    parser.add_argument("--input", help="Path to input JSON (also used as PDF extraction fallback)")
    parser.add_argument("--pdf", action="append", help="Paystub or W-2 PDF; repeat to pair both documents")
    html_group = parser.add_mutually_exclusive_group()
    html_group.add_argument(
        "--html",
        help="HTML report path (default: out/report.html)",
    )
    html_group.add_argument("--no-html", action="store_true", help="Skip writing the HTML report")
    parser.add_argument("--json", dest="json_output", help="Write result JSON")
    args = parser.parse_args()
    if not args.input and not args.pdf:
        parser.error("provide --input or --pdf")

    try:
        data = None
        if args.pdf:
            try:
                data = extract_pdfs(args.pdf)
            except PDFExtractionError as exc:
                print(f"PDF extraction failed: {exc}", file=sys.stderr)
                if not args.input:
                    print("Manual-entry fallback: rerun with --input <JSON file>.", file=sys.stderr)
                    return 2
                print(f"Falling back to manual input: {args.input}", file=sys.stderr)
        if data is None:
            if not args.input:
                return 2
            try:
                input_text = Path(args.input).read_text(encoding="utf-8-sig")
            except OSError as exc:
                print(f"Could not read input file '{args.input}': {exc}", file=sys.stderr)
                return 2
            try:
                data = json.loads(input_text)
            except json.JSONDecodeError as exc:
                print(f"Invalid JSON in '{args.input}': {exc.msg}", file=sys.stderr)
                return 2
        input_config = data.get("config") if isinstance(data, dict) else None
        result = qualify(data, config=input_config)
    except ValidationFailed as exc:
        print("Validation failed:", file=sys.stderr)
        for error in exc.errors:
            print(f"- {error['field']}: {error['message']}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Could not complete qualification: {exc}", file=sys.stderr)
        return 2
    html_path = args.html or str(Path("out") / "report.html")
    if not args.no_html and not _write_output(html_path, result.to_html()):
        return 1
    if args.json_output and not _write_output(args.json_output, result.to_json()):
        return 1
    print(result.to_text())
    if not args.no_html:
        print(f"Report written to {html_path} (Status: {result.status})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
