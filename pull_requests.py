"""GET the request-queue LIST endpoints (read-only) -> data/<name>.json.
Token REQUIRED.  py pull_requests.py <TOKEN>   (or set SFG_TOKEN)

SAFETY: each of these routes ALSO has POST (create), DELETE (/<id>) and
/erp-date write forms. We call ONLY the bare GET, which is exactly what the
page uses to LIST existing requests:  fetch(path, {cache:'no-store'}).
Never POST/DELETE here. (This is why audit.py's GUARD still refuses them.)
"""
import os, sys
import requests

BASE = "https://laser-sfg.duckdns.org"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)

PATHS = ["/request-for-offer", "/request-prod-order", "/request-po-approval", "/req-mc-erp-date"]

def main():
    token = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SFG_TOKEN", "")
    if not token:
        sys.exit("ERROR: no token. Run:  py pull_requests.py <TOKEN>")
    h = {"x-auth-token": token}
    for p in PATHS:
        name = p.strip("/").replace("/", "_")
        try:
            r = requests.get(BASE + p, headers=h, timeout=60)   # GET only — never POST/DELETE
            r.raise_for_status()
        except Exception as e:
            print(f"SKIP {p}: {e}")
            continue
        with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8") as f:
            f.write(r.text)
        try:
            n = len(r.json().get("rows", []))
        except Exception:
            n = 0
        print(f"OK   {p:22} {n} rows -> data/{name}.json")

if __name__ == "__main__":
    main()
