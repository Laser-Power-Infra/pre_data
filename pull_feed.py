"""GET /feed (Apps Script live-data proxy) + its tab/action slices -> data/feed*.json.
Token REQUIRED.  py pull_feed.py <TOKEN>   (or set SFG_TOKEN)
All read-only GETs. Each variant is a different master/list the /feed proxy serves.
"""
import os, sys
import requests

BASE = "https://laser-sfg.duckdns.org"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)

# (output filename, query params) — bare feed first, then the tab/action slices.
VARIANTS = [
    ("feed.json", {}),   # bare /feed == action=list_allocations (same rows) — not pulled twice
    ("feed_eqpt_master.json", {"tab": "EQPT_MASTER"}),
    ("feed_sfg_level_master.json", {"tab": "SFG LEVEL MASTER MANUAL"}),
    ("feed_team_manpower.json", {"tab": "TEAM MASTER_MANPOWER"}),
    ("feed_mc_status_inputs.json", {"action": "list_mc_status_inputs"}),
]

def main():
    token = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SFG_TOKEN", "")
    if not token:
        sys.exit("ERROR: no token. Run:  py pull_feed.py <TOKEN>")
    h = {"x-auth-token": token}
    for fname, params in VARIANTS:
        try:
            r = requests.get(BASE + "/feed", params=params, headers=h, timeout=120)
            r.raise_for_status()
        except Exception as e:
            print(f"SKIP /feed {params or '(base)'}: {e}")
            continue
        with open(os.path.join(OUT, fname), "w", encoding="utf-8") as f:
            f.write(r.text)
        print(f"OK   /feed {str(params or '(base)'):42} {len(r.content):>9,} B -> data/{fname}")

if __name__ == "__main__":
    main()
