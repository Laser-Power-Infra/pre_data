"""Mirror the non-tabular endpoint JSON into sfg.json_cache so api.py can serve it from the DB.

/load-splits and /ed-prod/sums return summary JSON ({count,splits,...}), not rows, so
gen_tables/load_db skip them. pull_all.py already saved their bodies to data/*.json;
this upserts those into a key-value cache keyed by the api path. Run after pull_all.py
(refresh.py does). Mirror-latest: on a failed pull the old data/*.json stays, so the DB
keeps serving the last good copy.
"""
import os, json, sys
import psycopg2
from psycopg2.extras import Json
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, ".env"))

# api path -> the data/<file>.json pull_all.py writes (path.strip('/').replace('/','_')).
CACHED = {"/load-splits": "load-splits.json", "/ed-prod/sums": "ed-prod_sums.json"}

def main():
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        sys.exit("ERROR: DATABASE_URL not set (put it in .env).")
    conn = psycopg2.connect(url)
    conn.autocommit = False
    with conn.cursor() as cur:
        cur.execute("CREATE SCHEMA IF NOT EXISTS sfg")
        cur.execute("CREATE TABLE IF NOT EXISTS sfg.json_cache("
                    "path text PRIMARY KEY, data jsonb, fetched_at timestamptz DEFAULT now())")
        conn.commit()
    ok = 0
    for path, fname in CACHED.items():
        fpath = os.path.join(HERE, "data", fname)
        if not os.path.exists(fpath):
            print(f"SKIP {path}: {fname} missing"); continue
        try:
            data = json.load(open(fpath, encoding="utf-8"))
        except Exception as e:
            print(f"SKIP {path}: bad JSON ({str(e)[:80]})"); continue
        with conn.cursor() as cur:
            cur.execute("INSERT INTO sfg.json_cache(path, data, fetched_at) VALUES (%s,%s,now()) "
                        "ON CONFLICT (path) DO UPDATE SET data=EXCLUDED.data, fetched_at=now()",
                        (path, Json(data)))
        conn.commit(); ok += 1
        print(f"OK   {path}")
    conn.close()
    print(f"Cached {ok}/{len(CACHED)} endpoints into sfg.json_cache.")

# self-check: cache keys must map to the exact files pull_all.py writes
for _p, _fn in CACHED.items():
    assert _fn == _p.strip("/").replace("/", "_") + ".json", (_p, _fn)

if __name__ == "__main__":
    main()
