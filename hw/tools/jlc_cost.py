#!/usr/bin/env python3
"""Price the JLC BOM from JLCPCB's live parts library.

  jlc_cost.py build/fab/jukebox-bom.csv [--boards 5 10 50 100]

For each board quantity: per line, parts bought = qty x boards + JLC's
attrition (lossNumber), at the price break for that count, raised to the
part's minimum order; plus the loading fee for every Extended part line
(Basic and Preferred parts have none). Prints USD. PCB fabrication, SMT
setup / stencil and shipping are not included: take those from the JLC
quote page.
"""
import argparse, csv, json, time, urllib.request

URL = 'https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList'
EXT_FEE = 3.00          # USD per Extended part line per order (JLC, 2026)


def lookup(code):
    req = urllib.request.Request(URL, data=json.dumps(
        {'keyword': code, 'currentPage': 1, 'pageSize': 5}).encode(),
        headers={'Content-Type': 'application/json'})
    for attempt in range(5):
        try:
            rows = json.load(urllib.request.urlopen(req, timeout=30))['data']['componentPageInfo']['list']
            break
        except OSError:
            time.sleep(2 * (attempt + 1))
    else:
        raise SystemExit(f'JLC API unreachable looking up {code}')
    time.sleep(0.3)
    return next((r for r in rows or [] if r['componentCode'] == code), None)


def unit_price(r, n):
    br = sorted(r['componentPrices'], key=lambda p: p['startNumber'])
    price = br[0]['productPrice']
    for p in br:
        if n >= p['startNumber']:
            price = p['productPrice']
    return price


ap = argparse.ArgumentParser()
ap.add_argument('bom')
ap.add_argument('--boards', type=int, nargs='+', default=[5, 10, 50, 100])
a = ap.parse_args()

lines = []
for row in csv.DictReader(open(a.bom)):
    code, refs = row['LCSC Part #'], row['Designator'].split(',')
    r = lookup(code)
    if not r:
        raise SystemExit(f'NOT FOUND {code} {row["Designator"]}')
    kind = 'base' if r['componentLibraryType'] == 'base' else ('pref' if r.get('preferredComponentFlag') else 'ext')
    lines.append((row, len(refs), r, kind))

print(f"{'LCSC':<10} {'kind':<5} {'qty':>3} {'stock':>8} {'unit@1':>8}  part")
for row, q, r, kind in lines:
    print(f"{row['LCSC Part #']:<10} {kind:<5} {q:>3} {r['stockCount']:>8} {unit_price(r, q):>8.4f}  "
          f"{row['Designator'][:22]:<22} {r['componentModelEn']}")
ext = sum(1 for *_, k in lines if k == 'ext')
print(f'\n{ext} Extended lines x ${EXT_FEE:.2f} loading fee per order\n')
print(f"{'boards':>6} {'parts':>9} {'ext fees':>9} {'total':>9} {'per board':>10}")
for nb in a.boards:
    parts = 0.0
    for row, q, r, kind in lines:
        n = q * nb + r.get('lossNumber', 0)
        n = max(n, r.get('leastNumber') or 0)
        parts += n * unit_price(r, n)
        if r['stockCount'] < n:
            print(f"  SHORT at {nb} boards: {row['LCSC Part #']} stock {r['stockCount']} need {n}")
    fees = ext * EXT_FEE
    print(f'{nb:>6} {parts:>9.2f} {fees:>9.2f} {parts + fees:>9.2f} {(parts + fees) / nb:>10.2f}')
