"""Turn every pulled endpoint into a browsable CSV + build tables_manifest.json
for viewer.html. Catches nested shapes (items / data.data) that pull_all skipped.
Run after pull_all.py:  python gen_tables.py
"""
import os, json, csv
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")

# friendlier names for the sidebar (fallback = filename)
NAMES = {
    "rm-rank-master": "RM Rank Master", "mc-stuck-list": "MC Stuck List",
    "hedging-requests": "Hedging Requests", "hedging-notifications": "Hedging Notifications",
    "prod-done-month": "Production Done (Month)", "att-cost-master": "Attendance Cost Master",
    "mss-category-capacity": "Category Capacity", "khg_roster": "KHG Roster",
    "khg_devices": "KHG Devices", "stock-recon_counts": "Stock Recon Counts",
    "dead-stock-api": "Dead Stock", "workongrid-data": "Work-on-Grid (Invoices)",
    "grid_production": "Grid Production",
    "store_issue": "Work-on-Grid (Store Issue)", "transfer": "Work-on-Grid (Transfer)",
    "breakdown": "Work-on-Grid (Breakdown)",
    "bal-mc-closure-inputs": "MC Closure Inputs", "bal-mc-drum-planning": "MC Drum Planning",
    "bal-mc-sample-entry": "MC Sample Entry", "bal-offer-closure": "Offer Closure",
    "bal-prod-closure": "Prod Closure", "del-sched-req-for-mc": "Delivery Schedule Req",
    "sample-lab-info": "Sample Lab Info", "stk-item-resp": "Stock Item Responsible",
    "stk-resp-person": "Stock Resp Person", "bal-di-ag-ic-inputs": "DI vs IC Inputs",
    "bal-ins-ag-offer-inputs": "INS vs Offer Inputs", "bal-inv-ag-di-inputs": "INV vs DI Inputs",
    "load-mrp-prod-bom": "MRP-Prod BOM Map", "load-bom-data": "BOM Data",
    "date-wise-rm-rate": "Date-wise RM Rate", "resp-person-master": "Responsible Persons",
    "input_api": "Input API (line commitments)", "feed": "Feed: Allocations",
    "input_api_users": "Input API: Users", "input_api_bal_insp": "Input API: Bal Insp Inputs",
    "bal-mc-docs": "Balance MC Documents", "sample-docs": "Sample Documents",
    "feed_mc_status_inputs": "Feed: MC Status Inputs",
    "request-for-offer": "Requests: For Offer", "request-prod-order": "Requests: Prod Order",
    "request-po-approval": "Requests: PO Approval", "req-mc-erp-date": "Requests: MC ERP Date",
    "transporter_master": "Transporter Master",
}

def best_rows(j):
    """Find the main list-of-dicts inside any of our JSON shapes."""
    if isinstance(j, list):
        return j if j and isinstance(j[0], dict) else None
    if isinstance(j, dict):
        for k in ("rows", "items", "data", "records", "users"):
            v = j.get(k)
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
            if isinstance(v, dict):                      # e.g. workongrid: data.data
                for k2 in ("rows", "items", "data", "records", "users"):
                    v2 = v.get(k2)
                    if isinstance(v2, list) and v2 and isinstance(v2[0], dict):
                        return v2
    return None

manifest = []
for fn in sorted(os.listdir(D)):
    if not fn.endswith(".json"):
        continue
    stem = fn[:-5]
    try:
        j = json.load(open(os.path.join(D, fn), encoding="utf-8"))
    except Exception:
        continue
    csv_name = stem + ".csv"

    # columns+rows shape (Oracle queries and /feed): rows are dicts keyed by
    # column, or lists in column order. Use the given columns for order.
    if isinstance(j, dict) and isinstance(j.get("columns"), list) \
            and (stem.startswith("oracle_") or stem.startswith("feed")):
        cols = j["columns"]
        rws = j.get("rows", [])
        with open(os.path.join(D, csv_name), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for r in rws:
                w.writerow([r.get(c, "") for c in cols] if isinstance(r, dict) else r)
        if stem.startswith("oracle_"):
            name = "Oracle: " + str(j.get("query_name") or stem.replace("oracle_", ""))
        elif stem == "feed":
            name = "Feed: Allocations"   # bare /feed returns the list_allocations rows
        else:  # feed_<tab/action> slice: prefer the server's own tab label
            name = "Feed: " + str(j.get("tab") or stem.replace("feed_", "").replace("_", " ").title())
        manifest.append({"file": "data/" + csv_name, "name": name,
                         "rows": len(rws), "cols": len(cols)})
        continue

    # /ppt/data: one JSON, many analytics sections of HEADERLESS row-lists.
    # Split each into its own CSV. col0/col1 (month/item) are certain; later
    # numeric columns are best-effort labels, extras get generic c<i> names.
    # shortcut: middle-column labels inferred from the page JS, not authoritative;
    #           confirm against the source if a value's meaning matters.
    if stem == "ppt_data":
        PPT = {
            "sale":  (["month", "item", "sale_value", "qty_mt"], "PPT Sale (month/item)"),
            "prod":  (["month", "item", "qty_mt", "prod_cost", "prod_value", "basis"], "PPT Production"),
            "cons":  (["month", "fg_item", "rm_item", "qty", "value", "n"], "PPT RM Consumption"),
            "wip":   (["month", "mc_item", "qty"], "PPT WIP"),
            "wipc":  (["month", "mc_item", "rm_item", "qty"], "PPT WIP Consumption"),
            "anoms": (["month", "fg_item", "rm_item"], "PPT Anomalies"),
        }
        for sec, (labels, title) in PPT.items():
            rws = j.get(sec) or []
            if not rws:
                continue
            width = max(len(r) for r in rws)
            hdr = labels + [f"c{i}" for i in range(len(labels), width)]
            cn = f"ppt_{sec}.csv"
            with open(os.path.join(D, cn), "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(hdr)
                w.writerows(rws)
            manifest.append({"file": "data/" + cn, "name": title, "rows": len(rws), "cols": width})
        items = j.get("items") or {}
        if items:
            with open(os.path.join(D, "ppt_items.csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["item_code", "name", "type", "category", "subcategory", "uom", "stock_uom"])
                for code, v in items.items():
                    w.writerow([code] + list(v)[:6])
            manifest.append({"file": "data/ppt_items.csv", "name": "PPT Item Master", "rows": len(items), "cols": 7})
        metal = j.get("metal") or {}
        if metal:
            with open(os.path.join(D, "ppt_metal.csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["item_code", "metal"])
                for code, m in metal.items():
                    w.writerow([code, m])
            manifest.append({"file": "data/ppt_metal.csv", "name": "PPT Metal Map", "rows": len(metal), "cols": 2})
        continue

    rows = best_rows(j)
    if not rows:
        continue                                          # config/scalar endpoints: skip
    cols = list({k for r in rows for k in r})
    # keep a stable, readable column order: first row's keys, then any extras
    first = list(rows[0].keys())
    cols = first + [c for c in cols if c not in first]
    with open(os.path.join(D, csv_name), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})
    manifest.append({"file": "data/" + csv_name,
                     "name": NAMES.get(stem, stem.replace("_", " ").replace("-", " ").title()),
                     "rows": len(rows), "cols": len(cols)})

manifest.sort(key=lambda m: -m["rows"])
json.dump({"tables": manifest, "generated": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M")},
          open(os.path.join(HERE, "tables_manifest.json"), "w", encoding="utf-8"), indent=1)
print(f"{len(manifest)} tables in manifest:")
for m in manifest:
    print(f"  {m['name']:28} {m['rows']:>6} rows  {m['cols']} cols")
