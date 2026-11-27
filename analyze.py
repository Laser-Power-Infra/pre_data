"""Aggregate the pulled SFG data into a compact dashboard_data.json (KPIs + top-N only).
No raw rows leave here, so the dashboard file stays small. Run: python analyze.py
"""
import os, json, csv, re
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")

def jload(name):
    with open(os.path.join(D, name), encoding="utf-8") as f:
        return json.load(f)

def rows(name, key="rows"):
    try:
        j = jload(name)
        return j.get(key, j if isinstance(j, list) else [])
    except Exception:
        return []

def dig(name, *keys):
    """Load a data file and walk nested keys; [] if the file is missing or the shape changed."""
    try:
        j = jload(name)
        for k in keys:
            j = j[k]
        return j
    except Exception:
        return []

def fnum(x):
    try: return float(str(x).replace(",", ""))
    except Exception: return 0.0

def topn(counter, n=10):
    return [{"label": k, "value": v} for k, v in counter.most_common(n)]

out = {"kpis": {}, "charts": {}}

# --- Receivables (workongrid): 18.8k invoices, outstanding_amount per party ---
wog = dig("workongrid-data.json", "data", "data")
by_party = defaultdict(float); total_out = 0.0; open_inv = 0
for r in wog:
    amt = fnum(r.get("outstanding_amount"))
    if amt:
        total_out += amt; open_inv += 1
        by_party[(r.get("party_name") or "—").strip()] += amt
out["kpis"]["outstanding_total"] = round(total_out)
out["kpis"]["open_invoices"] = open_inv
out["kpis"]["invoices_total"] = len(wog)
out["charts"]["outstanding_by_party"] = sorted(
    [{"label": k, "value": round(v)} for k, v in by_party.items()],
    key=lambda x: -x["value"])[:10]

# --- Hedging requests: value (rate) by responsible person ---
hreq = dig("hedging-requests.json", "data")
hed_val = sum(fnum(r.get("rate")) for r in hreq)
by_emp = defaultdict(float)
for r in hreq:
    by_emp[(r.get("emp_name") or "—").strip()] += fnum(r.get("rate"))
out["kpis"]["hedging_requests"] = len(hreq)
out["kpis"]["hedging_value"] = round(hed_val)
out["charts"]["hedging_by_person"] = sorted(
    [{"label": k, "value": round(v)} for k, v in by_emp.items()],
    key=lambda x: -x["value"])[:10]

# --- Dead stock: by stock_type & top godowns ---
dead = dig("dead-stock-api.json", "items")
out["kpis"]["dead_stock_lines"] = len(dead)
out["charts"]["dead_by_type"] = topn(Counter((d.get("stock_type") or "—") for d in dead), 6)
out["charts"]["dead_by_godown"] = topn(Counter((d.get("godown_code") or "—") for d in dead), 10)

# --- Stuck machines: by reason ---
stuck = rows("mc-stuck-list.json")
out["kpis"]["stuck_machines"] = len(stuck)
out["charts"]["stuck_by_reason"] = topn(Counter((s.get("stuck_reason") or "—").strip()[:40] for s in stuck), 8)

# --- RM master: items per responsible person ---
rm = rows("rm-rank-master.json")
out["kpis"]["rm_items"] = len(rm)
out["charts"]["rm_by_person"] = topn(Counter((r.get("responsible_person") or "—").strip() for r in rm), 10)

# --- Production done this month: total + top MCs ---
prod = rows("prod-done-month.json")
out["kpis"]["prod_done_total"] = round(sum(fnum(p.get("done")) for p in prod), 2)
out["kpis"]["prod_mcs"] = len(prod)
out["charts"]["prod_top_mc"] = sorted(
    [{"label": p.get("mc_no"), "value": round(fnum(p.get("done")), 2)} for p in prod],
    key=lambda x: -x["value"])[:10]

# --- Roster: by shift ---
ros = rows("khg_roster.json")
out["kpis"]["roster_rows"] = len(ros)
out["charts"]["roster_by_shift"] = topn(Counter((r.get("shift_code") or "—") for r in ros), 8)

# --- Capacity by category (top) ---
cap = rows("mss-category-capacity.json")
out["charts"]["capacity_by_cat"] = sorted(
    [{"label": (c.get("category") or "—")[:30], "value": fnum(c.get("capacity_per_day"))} for c in cap],
    key=lambda x: -x["value"])[:10]

# --- RM rate records count ---
out["kpis"]["rm_rate_records"] = jload("date-wise-rm-rate.json").get("count", 0)

out["generated"] = __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M")
with open(os.path.join(HERE, "dashboard_data.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, indent=1)

print("KPIs:")
for k, v in out["kpis"].items():
    print(f"  {k:22} {v:,}" if isinstance(v, (int, float)) else f"  {k:22} {v}")
print(f"\nWrote dashboard_data.json ({os.path.getsize(os.path.join(HERE,'dashboard_data.json')):,} B)")
