from html import escape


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
    benchmark_lines = result.benchmark_report_lines()
    benchmark_details = "".join(
        f"<p>{escape(line)}</p>" for line in benchmark_lines
    )
    if isinstance(result.benchmark, dict):
        label = result.benchmark.get("occupation_title") or result.job_title or "Occupation unavailable"
        area = result.benchmark.get("area") or result.state or "Location unavailable"
        benchmark_heading = f"{escape(str(label))} - {escape(str(area))}"
        if result.benchmark.get("status") == "not_applicable":
            benchmark_heading = f"{benchmark_heading} (not applicable)"
        elif result.benchmark.get("status") != "available":
            benchmark_heading = f"{benchmark_heading} (unavailable)"
        benchmark_html = benchmark_details
    else:
        benchmark_heading = "Occupation unavailable"
        benchmark_html = "<p>Benchmark unavailable.</p>"
    cross_check_rows = "".join(
        f"<li>{escape(line)}</li>" for line in result.cross_check_report_lines()
    )
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Loan Income Qualification</title>
<style>body{{font-family:Arial,sans-serif;margin:24px;color:#222}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccc;padding:8px;text-align:left}}th{{background:#eee}}.big{{font-size:28px;font-weight:bold}}</style>
</head><body><h1>Loan Income Qualification Summary</h1>
<p>Applicant: {escape(result.applicant_name or 'Not provided')}</p>
<p>Job: {escape(result.job_title or 'Not provided')}</p>
<p>State: {escape(result.state or 'Not provided')}</p>
<p>Status: <strong>{escape(result.status)}</strong></p>
<p>{escape(result.review_reason())}</p>
<p class="big">${result.total_monthly_income:,.2f}/month</p><p>DTI: <strong>{escape(result.dti_display())}</strong></p>
<h2>Flags</h2><table><tr><th>Severity</th><th>Code</th><th>Reason</th></tr>{flag_rows}</table>
<h2>Income Items</h2><table><tr><th>Type</th><th>Monthly</th><th>Formula</th></tr>{item_rows}</table>
<h2>Benchmark: {benchmark_heading}</h2>{benchmark_html}
<h2>Cross-checks</h2><ul>{cross_check_rows}</ul>
{rounding}<h2>Assumptions</h2><ul>{assumption_rows}</ul></body></html>"""
