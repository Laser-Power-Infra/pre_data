"""GET /ppt/data (financial-year sale/prod/consumption analytics) -> data/ppt_data.json.
Token REQUIRED.  py pull_ppt.py <TOKEN>   (or set SFG_TOKEN)
Read-only. Never calls /ppt/rebuild (that regenerates the deck = write).
"""
import os, sys
import requests

BASE = "https://laser-sfg.duckdns.org"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)

def main():
    token = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SFG_TOKEN", "")
    if not token:
        sys.exit("ERROR: no token. Run:  py pull_ppt.py <TOKEN>")
    try:
        r = requests.get(BASE + "/ppt/data", headers={"x-auth-token": token}, timeout=90)
        r.raise_for_status()
    except Exception as e:
        sys.exit(f"SKIP /ppt/data: {e}")
    with open(os.path.join(OUT, "ppt_data.json"), "w", encoding="utf-8") as f:
        f.write(r.text)
    print(f"OK   /ppt/data   {len(r.content):,} B -> data/ppt_data.json")

if __name__ == "__main__":
    main()
