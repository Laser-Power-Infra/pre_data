"""FastAPI service exposing every sfg.* table as a GET route named after the table.

    py -m uvicorn api:app --host 0.0.0.0 --port 8090      (LAN)
    py -m uvicorn api:app --host 127.0.0.1 --port 8090    (local only)

Routes:
  GET /                 -> list of tables (name, rows, last load, url)
  GET /{table}          -> rows of that table as a JSON array
                           optional ?limit=(1..100000, default 1000)&offset=(>=0)

Tables are reflected live from the DB `sfg` schema, so new tables added by a refresh
appear automatically (no restart). The {table} path is validated against the real
table list and quoted as an identifier — no SQL injection. Read-only (GET only).
"""
import os, time
import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool
from fastapi import FastAPI, HTTPException, Query
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
SCHEMA = "sfg"

# Kept in the DB but NOT served over the API (individual-employee data).
# shortcut: explicit denylist; if employee tables churn, switch to a prefix/marker rule.
HIDDEN = frozenset({
    # "oracle_emp_punch_hist", "oracle_e446045b", "oracle_f0e2d745", 
    "oracle_1151486d",
    # "oracle_b9d89f11",
    #   "oracle_emp_allocation",
    #     "oracle_emp_allocation_hist",
    # "oracle_hr_emp_shift_plan", "oracle_1e14fd93", "feed_team_manpower", "khg_roster",
})

url = os.environ.get("DATABASE_URL")
if not url:
    raise SystemExit("DATABASE_URL not set (put it in .env).")
pool = ThreadedConnectionPool(1, 10, url)

app = FastAPI(title="SFG Data API", description="Read-only access to every sfg.* table.")

# Scheduler endpoint Ofelia calls to run the fetch + DB mirror (POST /api/scheduler/sfg-sync).
from schedular_function.router import router as scheduler_router
app.include_router(scheduler_router)

def query(q, args=None):
    conn = pool.getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(q, args or ())
            rows = cur.fetchall()
        conn.commit()
        return rows
    except Exception:
        conn.rollback()                 # never return a poisoned connection to the pool
        raise
    finally:
        pool.putconn(conn)

_tables_cache = {"at": 0.0, "set": set()}
def known_tables():
    """Table names in the sfg schema, cached 60s so a refresh's new tables still appear."""
    if time.monotonic() - _tables_cache["at"] > 60:
        rows = query("SELECT table_name FROM information_schema.tables WHERE table_schema=%s",
                     (SCHEMA,))
        _tables_cache.update(at=time.monotonic(), set={r["table_name"] for r in rows} - HIDDEN)
    return _tables_cache["set"]

@app.get("/")
def index():
    """List every exposed table with its latest load info."""
    rows = query(
        """SELECT t.table_name,
                  s.friendly_name, s.rows, s.loaded_at
           FROM information_schema.tables t
           LEFT JOIN LATERAL (
               SELECT friendly_name, rows, loaded_at FROM sfg.sync_log
               WHERE table_name = t.table_name ORDER BY loaded_at DESC LIMIT 1
           ) s ON true
           WHERE t.table_schema = %s AND t.table_name <> 'sync_log'
                 AND t.table_name <> ALL(%s)
           ORDER BY t.table_name""", (SCHEMA, list(HIDDEN)))
    for r in rows:
        r["url"] = "/" + r["table_name"]
    return {"schema": SCHEMA, "count": len(rows), "tables": rows}

def _cached(path):
    """Return the stored body for a non-tabular endpoint mirrored into sfg.json_cache."""
    rows = query("SELECT data FROM sfg.json_cache WHERE path=%s", (path,))
    if not rows:
        raise HTTPException(status_code=404, detail=f"No cached data for {path}")
    return rows[0]["data"]

# Non-tabular endpoints mirrored from the main app (see load_json_cache.py). Declared
# before /{table} so /load-splits isn't matched as a table name.
@app.get("/load-splits")
def load_splits():
    return _cached("/load-splits")

@app.get("/ed-prod/sums")
def ed_prod_sums():
    return _cached("/ed-prod/sums")

@app.get("/{table}")
def get_table(table: str,
              limit: int = Query(1000, ge=1, le=100000),
              offset: int = Query(0, ge=0)):
    """Return rows of one table as a JSON array (paged with limit/offset)."""
    if table not in known_tables():
        raise HTTPException(status_code=404, detail=f"No such table: {table}")
    q = sql.SQL("SELECT * FROM {}.{} LIMIT %s OFFSET %s").format(
        sql.Identifier(SCHEMA), sql.Identifier(table))
    return query(q, (limit, offset))
