"""Pull the Transporter Master tab from the N8n invoice Google Sheet into
data/transporter_master.json (list-of-dicts, so gen_tables.py turns it into a CSV
and load_db.py mirrors it to sfg.transporter_master). No SFG token needed.

Auth reuses gmd's Google service account (scope spreadsheets.readonly). Creds come from
GDRIVE_CLIENT_EMAIL / GDRIVE_PRIVATE_KEY in this repo's .env, else gmd's .env as a dev fallback.
shortcut: reads gmd/.env as a dev fallback; in Docker put the two vars in SFG .env.

    py pull_transporters.py
"""
import os, json, urllib.parse
import requests
from dotenv import load_dotenv, dotenv_values
from google.oauth2 import service_account
from google.auth.transport.requests import Request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)
load_dotenv(os.path.join(HERE, ".env"))

SHEET_ID = "1LU3TUiFCP0RhHYSYrMook8tPmQ6PeNqX_vS7FENh_R0"
GID = 1512051300                                  # tab "Tranporter Master" (resolved by id, not name)
SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
# gmd's .env (dev fallback for the service-account creds)
GMD_ENV = os.path.join(HERE, "..", "gmd-quotation-process", "apps", "gmd-quotation-process", ".env")


def _creds():
    """Service-account email + private key: this repo's env first, else gmd's .env."""
    email = os.environ.get("GOOGLE_SERVICE_ACCOUNT_EMAIL") or os.environ.get("GDRIVE_CLIENT_EMAIL")
    key = os.environ.get("GOOGLE_PRIVATE_KEY") or os.environ.get("GDRIVE_PRIVATE_KEY")
    if not (email and key):
        g = dotenv_values(GMD_ENV)
        email = email or g.get("GOOGLE_SERVICE_ACCOUNT_EMAIL") or g.get("GDRIVE_CLIENT_EMAIL")
        key = key or g.get("GOOGLE_PRIVATE_KEY") or g.get("GDRIVE_PRIVATE_KEY")
    if not (email and key):
        raise SystemExit("ERROR: no Google service-account creds (GOOGLE_SERVICE_ACCOUNT_EMAIL / "
                         "GOOGLE_PRIVATE_KEY in .env, or gmd's .env).")
    info = {"client_email": email, "private_key": key.replace("\\n", "\n"),
            "token_uri": "https://oauth2.googleapis.com/token"}
    c = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    c.refresh(Request())
    return c.token


def _get(url, token):
    r = requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=60)
    if r.status_code == 403:
        raise SystemExit(f"ERROR 403: the service account cannot read this sheet. Share it "
                         f"(Viewer) with the service-account email, then re-run.\n{r.text[:200]}")
    r.raise_for_status()
    return r.json()


def main():
    token = _creds()
    base = f"https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}"
    # resolve the tab title from its gid (survives a tab rename)
    meta = _get(base + "?fields=sheets.properties(sheetId,title)", token)
    title = next((s["properties"]["title"] for s in meta["sheets"]
                  if s["properties"]["sheetId"] == GID), None)
    if not title:
        raise SystemExit(f"ERROR: no tab with gid {GID} in the sheet.")
    rng = urllib.parse.quote(f"'{title}'!A:Z", safe="")
    vals = _get(f"{base}/values/{rng}?valueRenderOption=UNFORMATTED_VALUE", token)
    grid = vals.get("values", [])
    if len(grid) < 2:
        raise SystemExit(f"ERROR: tab '{title}' returned no data rows.")

    header = [str(h).strip() for h in grid[0]]
    gi = header.index("GSTINNO") if "GSTINNO" in header else None
    rows = []
    for raw in grid[1:]:
        row = {header[i]: (raw[i] if i < len(raw) else "") for i in range(len(header))}
        gst = str(row.get("GSTINNO", "")).strip() if gi is not None else ""
        row["PAN"] = gst[2:12] if len(gst) == 15 else ""     # PAN is chars 3-12 of a GSTIN
        rows.append(row)

    assert header and rows, "empty header or no rows"
    with open(os.path.join(OUT, "transporter_master.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    named = sum(1 for r in rows if str(r.get("ACC NAME", "")).strip())
    print(f"OK   tab '{title}': {len(rows)} transporters ({named} named), "
          f"{sum(1 for r in rows if r.get('PAN'))} with PAN -> data/transporter_master.json")


if __name__ == "__main__":
    main()
