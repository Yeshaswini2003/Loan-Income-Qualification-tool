import argparse
import json
import sys
from pathlib import Path

from .api import qualify
from .models import ValidationFailed
from .pdf_extract import PDFExtractionError, extract_pdfs


def main() -> int:
    parser = argparse.ArgumentParser(description="Loan Income Qualification Tool")
    parser.add_argument("--input", help="Path to input JSON (also used as PDF extraction fallback)")
    parser.add_argument("--pdf", action="append", help="Paystub or W-2 PDF; repeat to pair both documents")
    parser.add_argument("--html", help="Write an HTML report")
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
            data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        input_config = data.get("config") if isinstance(data, dict) else None
        result = qualify(data, config=input_config)
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON: {exc.msg}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Could not read input file: {exc}", file=sys.stderr)
        return 2
    except ValidationFailed as exc:
        print("Validation failed:", file=sys.stderr)
        for error in exc.errors:
            print(f"- {error['field']}: {error['message']}", file=sys.stderr)
        return 2
    print(result.to_text())
    if args.html:
        Path(args.html).parent.mkdir(parents=True, exist_ok=True)
        Path(args.html).write_text(result.to_html(), encoding="utf-8")
    if args.json_output:
        Path(args.json_output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_output).write_text(result.to_json(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
