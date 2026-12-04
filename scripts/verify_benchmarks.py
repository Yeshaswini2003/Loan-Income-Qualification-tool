import csv, openpyxl

wb = openpyxl.load_workbook('data/raw/oesm25st/state_M2025_dl.xlsx', read_only=True)
raw, ix = {}, None
for ws in wb.worksheets:
    rows = ws.iter_rows(values_only=True)
    hdr = list(next(rows))
    if 'AREA_TITLE' in hdr and 'A_PCT10' in hdr:
        ix = {h: i for i, h in enumerate(hdr)}
        for r in rows:
            raw[(str(r[ix['AREA_TITLE']]), str(r[ix['OCC_CODE']]))] = (
                r[ix['A_PCT10']], r[ix['A_MEDIAN']], r[ix['A_PCT90']])
        break

def num(v):
    try:
        return float(str(v).replace(',', ''))
    except (TypeError, ValueError):
        return None

rows = list(csv.DictReader(open('data/benchmarks.csv', encoding='utf-8-sig')))
bad, missing = [], 0
for r in rows:
    if len(r['area']) == 2:
        continue
    key = (r['area'], r['soc_code'])
    if key not in raw:
        missing += 1
        continue
    for name, rv, cv in zip(('p10', 'median', 'p90'), raw[key],
                            (r['a_pct10'], r['a_median'], r['a_pct90'])):
        if num(rv) != num(cv):
            bad.append((key, name, rv, cv))

print('csv rows:', len(rows))
print('not found in raw:', missing)
print('mismatches:', len(bad))
for b in bad[:10]:
    print(b)
