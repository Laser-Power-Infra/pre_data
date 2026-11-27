"""GET the /input-api read actions -> data/input_api*.json.  Token REQUIRED.
    py pull_input.py <TOKEN>   (or set SFG_TOKEN)

Only LIST-style reads (never save/upsert/delete). action=list_users needs a
super-admin (or granted-admin) token; with a plain token it returns an
"only" error and is skipped — harmless, it becomes a table once an admin
token is used. Row-scope on every action still follows the token's view_filter.
"""
import os, sys, json
import requests

BASE = "https://laser-sfg.duckdns.org"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)

# (action, output file). All read-only.
ACTIONS = [
    ("list", "input_api.json"),                       # line commitments
    ("list_bal_insp_inputs", "input_api_bal_insp.json"),
    ("list_users", "input_api_users.json"),           # super-admin only
]

def main():
    token = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SFG_TOKEN", "")
    if not token:
        sys.exit("ERROR: no token. Run:  py pull_input.py <TOKEN>")
    h = {"x-auth-token": token}
    for action, fname in ACTIONS:
        try:
            r = requests.get(BASE + "/input-api", params={"action": action}, headers=h, timeout=60)
            r.raise_for_status()
            j = r.json()
        except Exception as e:
            print(f"SKIP input-api {action}: {e}")
            continue
        if isinstance(j, dict) and j.get("status") == "error":
            print(f"GATED input-api {action}: {j.get('message')}  (need super-admin token)")
            continue
        with open(os.path.join(OUT, fname), "w", encoding="utf-8") as f:
            json.dump(j, f, ensure_ascii=False)
        rows = j.get("records") or j.get("users") or j.get("rows") or []
        print(f"OK   input-api {action:22} {len(rows):,} rows -> data/{fname}")

if __name__ == "__main__":
    main()
