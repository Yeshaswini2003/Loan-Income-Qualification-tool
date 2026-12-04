import csv
from pathlib import Path

from openpyxl import load_workbook


RAW_PATH = Path("data/raw/oesm25st/state_M2025_dl.xlsx")
OUT_PATH = Path("data/benchmarks.csv")
MISSING = {"", "*", "**", "#"}


def clean_annual(value):
    if value is None:
        return None
    text = str(value).strip()
    if text in MISSING:
        return None
    try:
        return str(float(text) if "." in text else int(text))
    except (ValueError, TypeError):
        return None


def main() -> None:
    workbook = load_workbook(RAW_PATH, read_only=True, data_only=True)
    sheet = workbook["state_M2025_dl"]
    rows = sheet.iter_rows(values_only=True)
    headers = list(next(rows))
    index = {name: headers.index(name) for name in (
        "OCC_CODE", "OCC_TITLE", "AREA_TITLE", "PRIM_STATE",
        "A_PCT10", "A_MEDIAN", "A_PCT90",
    )}

    written = []
    output_rows = []
    raw_samples = []
    with OUT_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "soc_code", "occupation_title", "area", "a_pct10",
            "a_median", "a_pct90", "top_coded_pct90", "source", "data_year",
        ])
        for values in rows:
            soc = str(values[index["OCC_CODE"]] or "").strip()
            title = str(values[index["OCC_TITLE"]] or "").strip()
            area_title = str(values[index["AREA_TITLE"]] or "").strip()
            prim_state = str(values[index["PRIM_STATE"]] or "").strip()
            if not soc or soc == "OCC_CODE" or not area_title:
                continue
            p90_raw = values[index["A_PCT90"]]
            top_coded = str(p90_raw).strip() == "#"
            area = "National" if area_title.lower() in {"u.s.", "us", "national"} else area_title
            writer.writerow([
                soc, title, area,
                clean_annual(values[index["A_PCT10"]]),
                clean_annual(values[index["A_MEDIAN"]]),
                None if top_coded else clean_annual(p90_raw),
                "true" if top_coded else "false",
                "BLS OEWS",
                "2025",
            ])
            output_rows.append([
                soc, title, area,
                clean_annual(values[index["A_PCT10"]]),
                clean_annual(values[index["A_MEDIAN"]]),
                None if top_coded else clean_annual(p90_raw),
                "true" if top_coded else "false",
            ])
            if len(raw_samples) < 5:
                raw_samples.append([
                    soc, title, area,
                    values[index["A_PCT10"]],
                    values[index["A_MEDIAN"]],
                    p90_raw,
                ])
            if prim_state and prim_state.lower() not in {"", "us"} and area != prim_state:
                writer.writerow([
                    soc, title, prim_state,
                    clean_annual(values[index["A_PCT10"]]),
                    clean_annual(values[index["A_MEDIAN"]]),
                    None if top_coded else clean_annual(p90_raw),
                    "true" if top_coded else "false",
                    "BLS OEWS",
                    "2025",
                ])
            if prim_state:
                written.append((soc, title, area, prim_state,
                                clean_annual(values[index["A_PCT10"]]),
                                clean_annual(values[index["A_MEDIAN"]]),
                                None if top_coded else clean_annual(p90_raw),
                                top_coded))
    print(f"Wrote {len(written)} rows to {OUT_PATH}")
    print("\n5 raw-to-benchmark verification samples:")
    for raw_row, csv_row in zip(raw_samples, output_rows):
        print("RAW:", raw_row)
        print("CSV:", csv_row)


if __name__ == "__main__":
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    main()
