import argparse
import json
import sys
from pathlib import Path

from .api import qualify
from .models import ValidationFailed


def main() -> int:
    parser = argparse.ArgumentParser(description="Loan Income Qualification Tool")
    parser.add_argument("--input", required=True, help="Path to input JSON")
    parser.add_argument("--html", help="Write an HTML report")
    parser.add_argument("--json", dest="json_output", help="Write result JSON")
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        result = qualify(data)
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
