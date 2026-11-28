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
        env = {**os.environ, "SFG_TOKEN": token}
        p = subprocess.run([sys.executable, "refresh.py"], cwd=ROOT, env=env,
                           capture_output=True, text=True)
        elapsed = round((time.monotonic() - started) * 1000)
        lines = p.stdout.strip().splitlines()
        mirrored = next((ln.strip() for ln in lines if ln.startswith("Mirrored")), "")
        return {"success": p.returncode == 0, "job": JOB, "startedAt": started_at,
                "elapsedMs": elapsed,
                "steps": {"returncode": p.returncode, "mirrored": mirrored,
                          "tail": "\n".join(lines[-12:])}}
    finally:
        _lock.release()


if __name__ == "__main__":          # manual run / self-check
    import json
    print(json.dumps(run_sfg_sync(), indent=2))
