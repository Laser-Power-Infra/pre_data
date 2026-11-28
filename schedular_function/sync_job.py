"""The one function the scheduler runs: a full SFG fetch -> CSV -> DB mirror.

Reuses refresh.py unchanged (the same steps `py refresh.py <TOKEN>` runs:
pull every endpoint -> gen_tables -> load_db -> charts). Ofelia hits the HTTP
route in router.py, which calls run_sfg_sync(). An in-process latch refuses an
overlapping run (ofelia's no-overlap only guards its own trigger, not a manual one).
"""
import os, sys, time, subprocess, threading
from datetime import datetime, timezone
from dotenv import dotenv_values

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                       # repo root, where refresh.py lives

JOB = "sfg-sync"
_lock = threading.Lock()


class JobAlreadyRunningError(Exception):
    def __init__(self):
        super().__init__(f'Job "{JOB}" is already running.')


def _token():
    """SFG login token: process env SFG_TOKEN, then .env (SFG_TOKEN, then super-auth-token)."""
    env = dotenv_values(os.path.join(ROOT, ".env"))
    tok = os.environ.get("SFG_TOKEN") or env.get("SFG_TOKEN") or env.get("super-auth-token")
    return (tok or "").strip()


def run_sfg_sync():
    """Run the whole refresh pipeline once. Returns a result dict; raises
    JobAlreadyRunningError if a run is already in flight."""
    if not _lock.acquire(blocking=False):
        raise JobAlreadyRunningError()
    started = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat()
    try:
        token = _token()
        if not token:
            return {"success": False, "job": JOB, "startedAt": started_at, "elapsedMs": 0,
                    "error": "no SFG token (set SFG_TOKEN env or super-auth-token in .env)"}
        # PYTHONUNBUFFERED so each step's prints flush live through the pipe.
        env = {**os.environ, "SFG_TOKEN": token, "PYTHONUNBUFFERED": "1"}
        p = subprocess.Popen([sys.executable, "refresh.py"], cwd=ROOT, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, bufsize=1)
        lines = []
        for line in p.stdout:
            print(line, end="", flush=True)   # -> uvicorn/container logs, live
            lines.append(line.rstrip("\n"))
        rc = p.wait()
        elapsed = round((time.monotonic() - started) * 1000)
        mirrored = next((ln.strip() for ln in lines if ln.startswith("Mirrored")), "")
        return {"success": rc == 0, "job": JOB, "startedAt": started_at,
                "elapsedMs": elapsed,
                "steps": {"returncode": rc, "mirrored": mirrored,
                          "tail": "\n".join(lines[-12:])}}
    finally:
        _lock.release()


if __name__ == "__main__":          # manual run / self-check
    import json
    print(json.dumps(run_sfg_sync(), indent=2))
