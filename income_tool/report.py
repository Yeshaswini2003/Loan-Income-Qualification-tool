from html import escape

from .conversion import format_benchmark_money


def to_html(result) -> str:
    flag_rows = "".join(
        f"<tr><td>{escape(flag.severity.value)}</td><td><strong>{escape(flag.code)}</strong></td>"
        f"<td>{escape(flag.message)}</td></tr>"
        for flag in result.flags
    ) or "<tr><td colspan='3'>No flags</td></tr>"
    item_rows = "".join(
        f"<tr><td>{escape(item.type)}</td><td>${item.monthly_amount:,.2f}</td>"
        f"<td>{escape(item.formula)}</td></tr>"
        for item in result.items
    )
    assumption_rows = "".join(f"<li>{escape(value)}</li>" for value in result.assumptions)
    rounding = f"<p>{escape(result.rounding_note)}</p>" if result.rounding_note else ""
    dti_text = "N/A" if result.dti is None else f"{result.dti:.2%}"
    if isinstance(result.benchmark, dict):
        label = result.benchmark.get("occupation_title") or result.job_title or "Occupation unavailable"
        area = result.benchmark.get("area") or result.state or "Location unavailable"
        benchmark_heading = f"{escape(str(label))} - {escape(str(area))}"
        if result.benchmark.get("status") == "not_applicable":
            benchmark_html = f"<p>{escape(str(result.benchmark.get('reason', 'No base pay to compare')))}</p>"
        elif result.benchmark.get("status") == "available":
            benchmark_html = (
                f"<p>Source: BLS OEWS 2025 | Geographic level: "
                f"{escape(str(result.benchmark.get('geographic_level', 'Unavailable')))}</p>"
                f"<p>10th percentile: {format_benchmark_money(result.benchmark.get('a_pct10'))} | "
                f"Median: {format_benchmark_money(result.benchmark.get('a_median'))} | "
                f"90th percentile: {format_benchmark_money(result.benchmark.get('a_pct90'))}</p>"
            )
        else:
            benchmark_html = f"<p>Benchmark unavailable: {escape(str(result.benchmark.get('reason', 'No benchmark data.')))}</p>"
            benchmark_heading = f"{benchmark_heading} (unavailable)"
    else:
        benchmark_heading = "Occupation unavailable"
        benchmark_html = "<p>Benchmark unavailable.</p>"
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Loan Income Qualification</title>
<style>body{{font-family:Arial,sans-serif;margin:24px;color:#222}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccc;padding:8px;text-align:left}}th{{background:#eee}}.big{{font-size:28px;font-weight:bold}}</style>
</head><body><h1>Loan Income Qualification Summary</h1>
<p>Applicant: {escape(result.applicant_name or 'Not provided')}</p>
<p>Job: {escape(result.job_title or 'Not provided')}</p>
<p>State: {escape(result.state or 'Not provided')}</p>
<p>Status: <strong>{escape(result.status)}</strong></p>
<p class="big">${result.total_monthly_income:,.2f}/month</p><p>DTI: <strong>{dti_text}</strong></p>
<h2>Flags</h2><table><tr><th>Severity</th><th>Code</th><th>Reason</th></tr>{flag_rows}</table>
<h2>Income Items</h2><table><tr><th>Type</th><th>Monthly</th><th>Formula</th></tr>{item_rows}</table>
<h2>Benchmark: {benchmark_heading}</h2>{benchmark_html}
{rounding}<h2>Assumptions</h2><ul>{assumption_rows}</ul></body></html>"""
