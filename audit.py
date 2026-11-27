"""Audit which SFG endpoints return data WITHOUT a login token.
Probes each read-only GET endpoint twice: no-token vs with-token, then compares.
Token read from env SFG_TOKEN (never hard-coded). Run:  python audit.py
"""
import os, re, csv, json, sys
import requests

BASE = "https://laser-sfg.duckdns.org"
TIMEOUT = 10

# GET-only, read-shaped paths pulled from the homepage JS.
# Mutation verbs are deliberately excluded and also blocked by GUARD below.
ENDPOINTS = [
    "/whoami", "/rm-rank-master", "/att-cost-master", "/att-location-master",
    "/mc-stuck-list", "/resp-person-master", "/date-wise-rm-rate", "/stk-item-resp",
    "/stk-resp-person", "/load-bom-data", "/load-mrp-prod-bom", "/load-splits",
    "/ed-prod/sums", "/notifications", "/hedging-notifications", "/hedging-requests",
    "/khg/config", "/khg/devices", "/khg/roster", "/khg/daily",
    "/stock-recon/config", "/stock-recon/counts", "/wa/config", "/wa/rules",
    "/workongrid-data", "/ai/config", "/mss-category-capacity", "/dead-stock-api",
    "/bal-mc-drum-planning", "/bal-mc-sample-entry", "/bal-offer-closure",
    "/bal-prod-closure", "/sample-lab-info", "/sample-track-closer",
    "/prod-done-month", "/planning-followup", "/del-sched-req-for-mc",
    "/mc-exp-close", "/bal-di-ag-ic-inputs", "/bal-ins-ag-offer-inputs",
    "/bal-inv-ag-di-inputs", "/bal-mc-closure-inputs", "/app-build",
    "/bal-mc-docs", "/sample-docs",
]

# Safety net: never probe a path that could change state.
GUARD = re.compile(r"save|send|mail|mark|upload|sync|push|bulk|delete|execute|sql|rebuild|read$|request-")

def probe(path, token):
    headers = {"x-auth-token": token} if token else {}
    try:
        r = requests.get(BASE + path, headers=headers, timeout=TIMEOUT)
    except Exception as e:
        return {"status": "ERR", "bytes": 0, "ctype": "", "shape": str(e)[:60], "sample": ""}
    body = r.text
    shape, sample = "", body[:200].replace("\n", " ")
    try:
        j = r.json()
        if isinstance(j, dict) and "rows" in j and isinstance(j["rows"], list):
            shape = f"rows:{len(j['rows'])}"
        elif isinstance(j, dict):
            shape = "keys:" + ",".join(list(j.keys())[:6])
        elif isinstance(j, list):
            shape = f"list:{len(j)}"
    except Exception:
        shape = "non-json"
    return {"status": r.status_code, "bytes": len(r.content),
            "ctype": r.headers.get("content-type", "").split(";")[0],
            "shape": shape, "sample": sample}

def verdict(no, yes):
    if no["status"] == 200 and no["bytes"] > 0 and "non-json" not in no["shape"] and no["ctype"].startswith("application/json"):
        return "EXPOSED"
    if no["status"] == 200 and yes["status"] == 200 and no["sample"] != yes["sample"]:
        return "token-only-diff"
    if no["status"] in (401, 403) and yes["status"] == 200:
        return "protected"
    return "other"

def main():
    token = os.environ.get("SFG_TOKEN", "")
    if not token:
        print("WARNING: SFG_TOKEN not set — only the no-token probe will run.\n")
    rows = []
    for path in ENDPOINTS:
        assert not GUARD.search(path), f"blocked unsafe path: {path}"
        no = probe(path, None)
        yes = probe(path, token) if token else {"status": "-", "bytes": 0, "ctype": "", "shape": "", "sample": ""}
        v = verdict(no, yes)
        rows.append({"endpoint": path, "verdict": v,
                     "notoken_status": no["status"], "notoken_bytes": no["bytes"],
                     "token_status": yes["status"], "token_bytes": yes["bytes"],
                     "ctype": no["ctype"] or yes["ctype"], "shape": no["shape"] or yes["shape"]})
                     # no "sample" column: it held real response data (names, codes) and the CSV is committed

    order = {"EXPOSED": 0, "token-only-diff": 1, "protected": 2, "other": 3}
    rows.sort(key=lambda r: (order.get(r["verdict"], 9), r["endpoint"]))

    print(f"{'VERDICT':16} {'ENDPOINT':28} {'NOTOK':6} {'TOK':6} {'SHAPE':14} CTYPE")
    print("-" * 90)
    for r in rows:
        print(f"{r['verdict']:16} {r['endpoint']:28} {str(r['notoken_status']):6} {str(r['token_status']):6} {r['shape'][:14]:14} {r['ctype']}")
    exposed = [r for r in rows if r["verdict"] == "EXPOSED"]
    print(f"\n{len(exposed)} EXPOSED of {len(rows)} probed.")

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit-report.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print(f"Full report -> {out}")

# self-check: guard must reject a known mutation path
assert GUARD.search("/khg/daily/mail"), "GUARD failed to block a mail endpoint"

if __name__ == "__main__":
    main()
