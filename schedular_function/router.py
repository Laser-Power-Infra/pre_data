"""FastAPI routes Ofelia calls to run the SFG sync. Mounted by api.py.

  GET  /api/scheduler/sfg-sync   -> credential probe only ({"auth":"ok"}); does NOT run
  POST /api/scheduler/sfg-sync   -> runs the full fetch + DB mirror, returns the result

Gate: header `x-api-key` must equal env SFG_SYNC_API_KEY (compared timing-safe).
Fails closed — 503 if the key is not configured on the server, so a missing secret
never lets an unauthenticated run through. Mirrors the gmd scheduler's auth.
"""
import os, hashlib, hmac
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from .sync_job import run_sfg_sync, JobAlreadyRunningError, JOB

API_KEY_ENV = "SFG_SYNC_API_KEY"
API_KEY_HEADER = "x-api-key"
PATH = "/api/scheduler/sfg-sync"

router = APIRouter()


def _auth(request: Request):
    """None when authorized; otherwise a JSONResponse (503 unset / 401 bad key)."""
    expected = (os.environ.get(API_KEY_ENV) or "").strip()
    if not expected:
        return JSONResponse({"success": False, "error": f"{API_KEY_ENV} not configured on server"},
                            status_code=503)
    provided = request.headers.get(API_KEY_HEADER) or ""
    a = hashlib.sha256(provided.encode()).digest()
    b = hashlib.sha256(expected.encode()).digest()
    if not hmac.compare_digest(a, b):
        return JSONResponse({"success": False, "error": "Invalid or missing x-api-key"},
                            status_code=401)
    return None


@router.get(PATH)
def probe(request: Request):
    return _auth(request) or {"auth": "ok", "job": JOB}


@router.post(PATH)
def run(request: Request):
    bad = _auth(request)
    if bad:
        return bad
    try:
        return run_sfg_sync()
    except JobAlreadyRunningError as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=409)
    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)
