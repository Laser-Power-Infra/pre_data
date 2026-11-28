# schedular_function — Ofelia-triggered SFG sync

Lets the Ofelia scheduler run the full SFG data sync over HTTP, the same way the
gmd-quotation-process scheduler works.

```
Ofelia  --(cron)-->  infra/sfg-sync.sh  --(GET probe, then POST)-->
    /api/scheduler/sfg-sync  (router.py)  -->  run_sfg_sync()  -->  refresh.py
        (pull every endpoint -> gen_tables -> load_db -> charts)
```

## Files
| File | Role |
|------|------|
| `sync_job.py` | `run_sfg_sync()` — runs `refresh.py` once, returns a result dict. In-process latch refuses an overlapping run. |
| `router.py` | FastAPI `GET`/`POST /api/scheduler/sfg-sync`, gated by `x-api-key`. Mounted in `../api.py`. |
| `infra/sfg-sync.sh` | What Ofelia executes: GET probe (auth only), then POST (runs the job), fails on `success=false`. |
| `infra/sfg-sync.conf` | Ofelia `[job-local]` block — cron schedule + `no-overlap`. |

## Endpoint
| Method | Path | Does |
|--------|------|------|
| `GET`  | `/api/scheduler/sfg-sync` | Credential probe only — returns `{"auth":"ok"}`. Never runs the job. |
| `POST` | `/api/scheduler/sfg-sync` | Runs the full fetch + DB mirror. Returns `{success, job, startedAt, elapsedMs, steps}`. |

Auth: header `x-api-key` must equal env **`SFG_SYNC_API_KEY`**. Fails closed — `503` if
that env var is unset on the server, `401` on a missing/wrong key, `409` if a run is
already in flight.

## Run it
1. On the app host, set the secret and start the API (the router is already mounted):
   ```bash
   export SFG_SYNC_API_KEY="<a long random secret>"
   py -m uvicorn api:app --host 0.0.0.0 --port 8090
   ```
2. **Ofelia** (infrastructure repo) already carries the job: `infra/sfg-sync.sh` is copied to
   `infrastructure/ofelia/scripts/api/sfg-sync.sh` and `infra/sfg-sync.conf` is appended to
   `infrastructure/ofelia/config.ini`. Set `SFG_APP_SERVER=http://sfg-automation:8090` and
   `SFG_SYNC_API_KEY` (same value) in `infrastructure/.env`, then recreate the ofelia container.
   Edit a script here? Copy it there too.

Manual test:
```bash
curl -H "x-api-key: $SFG_SYNC_API_KEY" http://127.0.0.1:8090/api/scheduler/sfg-sync        # {"auth":"ok"}
curl -X POST -H "x-api-key: $SFG_SYNC_API_KEY" http://127.0.0.1:8090/api/scheduler/sfg-sync # runs the sync
```

## The SFG token
`refresh.py` needs a live SFG login token to fetch. `run_sfg_sync()` reads it from the
process env `SFG_TOKEN`, else `SFG_TOKEN` in `.env`, else `super-auth-token` in `.env` —
so just put `SFG_TOKEN=<token>` in `.env`. **SFG tokens expire quickly** — for a scheduled
job that token must be a long-lived/service token, or kept fresh, or the protected endpoints
return 401 and only the already-public tables refresh.
