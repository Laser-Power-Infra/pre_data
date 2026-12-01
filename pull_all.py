"""Save ALL accessible endpoints (EXPOSED + protected) to data/<name>.json (+ .csv for rows).
Reads the endpoint list + verdicts from audit-report.csv. Token REQUIRED (protected
endpoints return an auth error without it). Run:  $env:SFG_TOKEN="..."; python pull_all.py
"""
import os, csv, json, sys
import requests

BASE = "https://laser-sfg.duckdns.org"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)

def wanted_paths():
    with open(os.path.join(HERE, "audit-report.csv"), encoding="utf-8") as f:
        return [r["endpoint"] for r in csv.DictReader(f)
                if r["verdict"] in ("EXPOSED", "protected")]

# Grid-production sheet: not in the audit list, pulled as a fixed id -> clean table name.
# shortcut: sheet id hardcoded; if the grid's sheet id changes on the main app, update it here.
EXTRA = {"/workongrid-sheet/vWFrNDH5": "grid_production",
         "/workongrid-sheet/jTNJBPz8": "store_issue",
         "/workongrid-sheet/kFQrUwQ6": "transfer",
         "/workongrid-sheet/VcITiYr8": "breakdown"}

def rows_of(j):
    """Return a list-of-dicts if the JSON clearly holds tabular rows, else None."""
    if isinstance(j, dict):
        if isinstance(j.get("rows"), list): return j["rows"]
        if isinstance(j.get("data"), list): return j["data"]
    if isinstance(j, list): return j
    return None

def main():
    token = os.environ.get("SFG_TOKEN", "")
    if not token:
        sys.exit("ERROR: SFG_TOKEN not set. Protected endpoints need it; aborting so no "
                 "auth-error pages get saved as data. Set it and re-run.")
    headers = {"x-auth-token": token}
    targets = [(p, p.strip("/").replace("/", "_")) for p in wanted_paths()] + list(EXTRA.items())
    for path, name in targets:
        try:
            r = requests.get(BASE + path, headers=headers, timeout=60)
            r.raise_for_status()
        except Exception as e:
            print(f"SKIP {path}: {e}")
            continue
        with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8") as f:
            f.write(r.text)
        note = f"{len(r.content):,} B"
        try:
            rows = rows_of(r.json())
        except Exception:
            rows = None
        if rows and all(isinstance(x, dict) for x in rows):
            cols = list({k for row in rows for k in row})
            with open(os.path.join(OUT, name + ".csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                for row in rows: w.writerow(row)
            note += f" | {len(rows)} rows -> csv"
        print(f"OK   {path:28} {note}")
    print(f"\nSaved to {OUT}")

if __name__ == "__main__":
    main()
