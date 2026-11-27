"""Pull every saved Oracle query via POST /oracle/execute and save results to
data/oracle_<ID>.json ({query_name, columns, rows, count}). Token REQUIRED.

    py pull_oracle.py <TOKEN>    (or set SFG_TOKEN)

Safety: only POSTs to /oracle/execute, and only with a query_id from the live
catalog returned by GET /oracle/queries. Never touches /gsheet-push or any write.
shortcut: param queries run with catalog DEFAULT params only (no per-query UI);
          add params here if a specific slice is needed.
"""
import os, sys, json
import requests

BASE = "https://laser-sfg.duckdns.org"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)

def main():
    token = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SFG_TOKEN", "")
    if not token:
        sys.exit("ERROR: no token. Run:  py pull_oracle.py <TOKEN>")
    h = {"x-auth-token": token}

    # 1. live catalog (the only source of valid query_ids)
    cat = requests.get(BASE + "/oracle/queries", headers=h, timeout=30)
    cat.raise_for_status()
    queries = cat.json()["queries"]
    valid = {(q.get("id") or q.get("query_id")) for q in queries}
    print(f"{len(queries)} queries in catalog\n")

    for q in queries:
        qid = q.get("id") or q.get("query_id")
        assert qid in valid, f"refusing query_id not in catalog: {qid}"  # guard
        # default params from the catalog, if any
        params = {p["name"]: p.get("default", "") for p in (q.get("params") or [])}
        body = {"query_id": qid, "params": params, "force_refresh": False}
        try:
            r = requests.post(BASE + "/oracle/execute", headers={**h, "Content-Type": "application/json"},
                              data=json.dumps(body), timeout=60)
            r.raise_for_status()
            j = r.json()
        except Exception as e:
            print(f"SKIP {qid:26} {str(e)[:70]}")
            continue
        rows = j.get("rows", [])
        rec = {"query_id": qid, "query_name": j.get("query_name", qid),
               "columns": j.get("columns", []), "rows": rows, "count": j.get("count", len(rows))}
        safe = "".join(c if (c.isalnum() or c in "-_") else "_" for c in str(qid))
        with open(os.path.join(OUT, f"oracle_{safe}.json"), "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False)
        print(f"OK   {qid:26} {len(rows):>6} rows | {len(rec['columns'])} cols")

    print(f"\nSaved to {OUT}")

if __name__ == "__main__":
    main()
