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
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Loan Income Qualification</title>
<style>body{{font-family:Arial,sans-serif;margin:24px;color:#222}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccc;padding:8px;text-align:left}}th{{background:#eee}}.big{{font-size:28px;font-weight:bold}}</style>
</head><body><h1>Loan Income Qualification Summary</h1><p>Status: <strong>{escape(result.status)}</strong></p>
<p class="big">${result.total_monthly_income:,.2f}/month</p>
<h2>Flags</h2><table><tr><th>Severity</th><th>Code</th><th>Reason</th></tr>{flag_rows}</table>
<h2>Income Items</h2><table><tr><th>Type</th><th>Monthly</th><th>Formula</th></tr>{item_rows}</table>
{rounding}<h2>Assumptions</h2><ul>{assumption_rows}</ul></body></html>"""
