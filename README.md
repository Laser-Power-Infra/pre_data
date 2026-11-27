# SFG Automation

Pulls ~89 tables of production & finance data from the SFG web app
(`laser-sfg.duckdns.org`) with a login token, saves them to CSV, mirrors them into
PostgreSQL, and serves them three ways: a table **viewer**, a charts **dashboard**, and a
**REST API** (one GET route per table).

---

## 1. One-time setup

```bash
pip install -r requirements.txt          # requests, psycopg2-binary, fastapi, uvicorn, python-dotenv
```

Create a **`.env`** file in this folder (already present on the main machine):

```
DATABASE_URL = postgresql://USER:PASSWORD@HOST:PORT/DBNAME
super-auth-token = <a login token>      # stored for reference; see note on tokens below
```

- `DATABASE_URL` is read automatically by `load_db.py` and `api.py`.
- **`.env` holds secrets — keep it out of git / any synced folder.**

> **Windows:** use `py` to run Python (bare `python` opens the Microsoft Store stub). On
> Mac/Linux use `python3`.

---

## 2. The one command that does everything: `refresh.py`

Fetch all endpoints → rebuild CSVs → mirror to the database → rebuild the charts, in one run:

```bash
py refresh.py <TOKEN>
```

`<TOKEN>` = the `x-auth-token` / `sfg_auth_token` value from the SFG site
(DevTools → Network → any request → copy the header).

**Tokens expire in minutes, so paste a fresh one each run.** `refresh.py` does *not* read the
token from `.env`; pass it on the command line, or set it once in the shell:

```bash
# alternative: set it as an env var, then run with no argument
export SFG_TOKEN="<TOKEN>"   # PowerShell:  $env:SFG_TOKEN="<TOKEN>"
py refresh.py
```

### What it runs, in order
| Step | Script | Output |
|------|--------|--------|
| 1–6 | `pull_all`, `pull_oracle`, `pull_feed`, `pull_input`, `pull_ppt`, `pull_requests` | `data/*.json` (raw pulls) |
| 7 | `gen_tables.py` | `data/*.csv` + `tables_manifest.json` (feeds the viewer) |
| 8 | `load_db.py` | mirrors every CSV into Postgres schema **`sfg`** |
| 9 | `analyze.py` | `dashboard_data.json` (KPIs) |
| 10 | `build_dashboard.py` | `dashboard.html` |

If any step fails the run stops and prints which one. The data pipeline (7–8) runs **before**
the charts (9–10), so a chart glitch can never block the database sync.

---

## 3. Run the table viewer + charts (static files, port 8080)

The viewer (`viewer.html`) and dashboard (`dashboard.html`) are plain files that read the
CSVs/JSON over HTTP. Serve this folder:

```bash
py -m http.server 8080 --bind 0.0.0.0     # --bind 127.0.0.1 for local-only
```

Then open:
- **Tables:** `http://127.0.0.1:8080/viewer.html`
- **Charts:** `http://127.0.0.1:8080/dashboard.html`
- On the network: `http://<this-machine-ip>:8080/viewer.html`

---

## 4. Run the API (port 8090)

```bash
py -m uvicorn api:app --host 0.0.0.0 --port 8090     # 127.0.0.1 for local-only
```

### API calling logic
Routes are built **live from the database** — every table in schema `sfg` is exposed at a URL
equal to its table name. A refresh that adds a table makes it callable with no restart (the
table list is cached 60s).

| Method & path | Returns |
|---|---|
| `GET /` | Index: every table with its row count, last-load time, and URL |
| `GET /{table}` | That table's rows as a **JSON array** |
| `GET /docs` | Interactive API docs (Swagger UI) |

**Query params on `/{table}`:**
- `limit` — rows to return, `1`–`100000`, default **1000**
- `offset` — rows to skip, default `0` (use with `limit` to page)

An unknown table name returns **404**. Only GET is supported (read-only).

### Examples
```bash
curl http://127.0.0.1:8090/                              # list all tables
curl http://127.0.0.1:8090/feed                          # first 1000 rows of the feed table
curl "http://127.0.0.1:8090/oracle_emp_punch_hist?limit=50"
curl "http://127.0.0.1:8090/ppt_sale?limit=500&offset=500"   # rows 501–1000
```

Response shape of `GET /` :
```json
{ "schema": "sfg", "count": 89,
  "tables": [ { "table_name": "feed", "friendly_name": "Feed: Allocations",
                "rows": 4522, "loaded_at": "2026-11-27T...", "url": "/feed" }, ... ] }
```

`GET /{table}` is a plain array: `[ { "col": "val", ... }, ... ]`.

**Table names** come from the CSV/source name, lower-cased with punctuation turned into `_`:
`Balance MC Documents` → `/bal_mc_docs`, `Oracle: EMP_PUNCH_HIST` → `/oracle_emp_punch_hist`,
the allocations feed → `/feed`. Call `GET /` to see the exact names.

---

## 5. The database

Everything lands in the **`sfg`** schema, one table per source table, all columns `TEXT`
(lossless for mixed data). Each `refresh` **replaces** a table's contents (truncate + reload),
so the DB always matches the latest fetch and rows never duplicate.

- `sfg.sync_log` — one row per table per load (`table_name`, `friendly_name`, `rows`,
  `loaded_at`); your "last updated" record / load history.
- Load the DB without re-fetching (reuses existing CSVs):
  ```bash
  py load_db.py
  ```

Numbers and dates are stored as text — cast them in your SQL (e.g.
`SELECT sum(outstanding_amount::numeric) FROM sfg.workongrid_data`).

---

## 6. Scripts reference

| Script | Role |
|--------|------|
| `refresh.py` | Runs the whole pipeline (sections 2). **Start here.** |
| `pull_all.py` | Pulls the REST endpoints listed in `audit-report.csv`. |
| `pull_oracle.py` | Runs all 41 saved Oracle queries via `/oracle/execute`. |
| `pull_feed.py` | Pulls `/feed` + its tab/action slices. |
| `pull_input.py` | Pulls `/input-api` read actions (incl. `list_users`, needs super-admin). |
| `pull_ppt.py` | Pulls `/ppt/data` (sale/prod/consumption analytics). |
| `pull_requests.py` | GET-only lists of the request queues (`request-for-offer`, etc.). |
| `gen_tables.py` | Turns every pulled JSON into a CSV + `tables_manifest.json`. |
| `load_db.py` | Mirrors the CSVs into Postgres `sfg.*`. |
| `analyze.py` | Aggregates KPIs into `dashboard_data.json`. |
| `build_dashboard.py` | Builds the self-contained `dashboard.html`. |
| `api.py` | FastAPI service (section 4). |
| `audit.py` | Security scan: which endpoints return data **without** a token. Standalone. |

---

## 7. Docker & deploy

The API (section 4) plus the scheduler route run as one container, `sfg-automation`, on the
shared `infra` network at port **8090**. Ofelia (infrastructure repo) POSTs
`/api/scheduler/sfg-sync` hourly to run the full refresh (see `schedular_function/README.md`).

- **CI/CD:** a push to `main` runs `.github/workflows/deploy.yml`: build →
  `ghcr.io/laser-power-infra/sfg-automation:<sha>` → the self-hosted runner pulls it into
  `D:/sfg-automation` and waits for `GET /` to return 200.
- **Server setup (once):** create `D:/sfg-automation/.env` from `.env.example`
  (`DATABASE_URL`, `SFG_TOKEN`, `SFG_SYNC_API_KEY`). In Docker the token must be `SFG_TOKEN`;
  the `super-auth-token` key is only read from a local `.env`, which is not in the image.
- **Local:** uncomment `build: .` in `docker-compose.yml`, then `docker compose up -d --build`.
- The viewer/charts (section 3) are **not** in the container; pulled data lives inside it
  and is rebuilt each sync. Postgres is the store.

---

## 8. Notes & cautions

- **No authentication** on the viewer or API. Bound to `0.0.0.0`, anyone on the LAN can read
  every table (employee punch history, salaries, receivables). Use `--bind 127.0.0.1` /
  `--host 127.0.0.1` for local-only, or add an API-key check before sharing widely. Reaching
  another device may also need a Windows firewall rule allowing the TCP port.
- **Write endpoints are never called.** The pullers only ever GET/list; `/gsheet-push`,
  `save`, `delete`, `/sql`, etc. are deliberately excluded.
- **`list_users`** and fully unfiltered rows need a real super-admin token; a normal-user token
  gets a view-filtered subset and `list_users` returns "Super-admin only" (skipped cleanly).
