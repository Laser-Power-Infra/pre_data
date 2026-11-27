"""Mirror every generated table CSV into PostgreSQL (schema `sfg`), no duplicates.

    py load_db.py            # reads DATABASE_URL from .env

Mirror-latest model: each run TRUNCATEs + reloads each table from its CSV, so the DB
always matches the latest fetch and rows never duplicate across runs. Reads only local
files (data/*.csv + tables_manifest.json) — run it after gen_tables.py / refresh.py.
Columns are all TEXT (lossless for mixed data); identifiers are quoted (headers contain
spaces/parens). Reuses the CSVs gen_tables already produces; adds no new data fetch.
"""
import os, re, csv, json, sys, io
import psycopg2
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, ".env"))

def ident(name):
    """Sanitize a table/schema stem into a safe lowercase identifier."""
    s = re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")
    return s or "t"

def columns_of(csv_path):
    """CSV header -> list of unique, non-blank column names (order preserved)."""
    with open(csv_path, newline="", encoding="utf-8") as f:
        header = next(csv.reader(f), [])
    out, seen = [], {}
    for i, c in enumerate(header):
        c = (c or "").strip() or f"col_{i}"
        if c in seen:                      # exact-duplicate header -> name_2, name_3...
            seen[c] += 1
            c = f"{c}_{seen[c]}"
        else:
            seen[c] = 1
        out.append(c)
    return out

def existing_columns(cur, table):
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema='sfg' AND table_name=%s ORDER BY ordinal_position", (table,))
    return [r[0] for r in cur.fetchall()]

def q(name):   # quote an identifier, escaping embedded quotes
    return '"' + str(name).replace('"', '""') + '"'

def load_one(cur, table, friendly, csv_path):
    cols = columns_of(csv_path)
    if not cols:
        print(f"SKIP {table}: empty header"); return 0
    # Recreate only when the schema drifted (keeps any manual indexes otherwise).
    if existing_columns(cur, table) != cols:
        cur.execute(f"DROP TABLE IF EXISTS sfg.{q(table)}")
        coldefs = ", ".join(f"{q(c)} text" for c in cols)
        cur.execute(f"CREATE TABLE sfg.{q(table)} ({coldefs})")
    cur.execute(f"TRUNCATE sfg.{q(table)}")
    with open(csv_path, "rb") as f:
        cur.copy_expert(f"COPY sfg.{q(table)} FROM STDIN WITH (FORMAT csv, HEADER true)", f)
    cur.execute(f"SELECT count(*) FROM sfg.{q(table)}")
    n = cur.fetchone()[0]
    cur.execute("INSERT INTO sfg.sync_log(table_name, friendly_name, source_file, rows) "
                "VALUES (%s,%s,%s,%s)", (table, friendly, os.path.basename(csv_path), n))
    return n

def main():
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        sys.exit("ERROR: DATABASE_URL not set (put it in .env).")
    try:
        conn = psycopg2.connect(url)
    except Exception as e:
        sys.exit(f"ERROR: cannot connect to DATABASE_URL: {e}")
    conn.autocommit = False
    manifest = json.load(open(os.path.join(HERE, "tables_manifest.json"), encoding="utf-8"))["tables"]

    with conn.cursor() as cur:
        cur.execute("SET client_encoding TO 'UTF8'")
        cur.execute("CREATE SCHEMA IF NOT EXISTS sfg")
        cur.execute("CREATE TABLE IF NOT EXISTS sfg.sync_log("
                    "id serial PRIMARY KEY, table_name text, friendly_name text, "
                    "source_file text, rows int, loaded_at timestamptz DEFAULT now())")
        conn.commit()

    ok = total = 0
    for t in manifest:
        csv_path = os.path.join(HERE, t["file"].replace("/", os.sep))
        if not os.path.exists(csv_path):
            print(f"SKIP {t['file']}: file missing"); continue
        table = ident(os.path.basename(t["file"])[:-4])
        try:
            with conn.cursor() as cur:
                cur.execute("SET client_encoding TO 'UTF8'")
                n = load_one(cur, table, t.get("name", table), csv_path)
            conn.commit()
            ok += 1; total += n
            print(f"OK   sfg.{table:34} {n:>8,} rows")
        except Exception as e:
            conn.rollback()
            print(f"SKIP sfg.{table}: {str(e)[:120]}")

    conn.close()
    print(f"\nMirrored {ok}/{len(manifest)} tables, {total:,} rows total into schema 'sfg'.")

if __name__ == "__main__":
    main()
