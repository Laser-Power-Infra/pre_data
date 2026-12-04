"""One-command refresh: pull every API, then rebuild everything the dashboards use.

    python refresh.py <TOKEN>
    # or: set SFG_TOKEN once, then just  python refresh.py

Runs, in order:
  pull_all.py        -> data/*.json + .csv   (all 38 endpoints)
  analyze.py         -> dashboard_data.json  (KPIs for dashboard.html)
  gen_tables.py      -> data/*.csv + tables_manifest.json  (for viewer.html)
  build_dashboard.py -> dashboard.html
Grab a fresh token from DevTools each run (they expire in minutes).
"""
import os, sys, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
# Pulls first, then the data pipeline (CSV + DB) so nothing blocks the sync,
# then the legacy charts last (analyze/build_dashboard are the most fragile).
STEPS = ["pull_all.py", "pull_oracle.py", "pull_feed.py", "pull_input.py", "pull_ppt.py",
         "pull_requests.py", "pull_transporters.py", "gen_tables.py", "load_db.py",
         "load_json_cache.py", "analyze.py", "build_dashboard.py"]

def main():
    token = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SFG_TOKEN", "")
    if not token:
        sys.exit("ERROR: no token. Run:  python refresh.py <TOKEN>\n"
                 "(copy x-auth-token / sfg_auth_token from DevTools > Network)")
    env = {**os.environ, "SFG_TOKEN": token}
    for step in STEPS:
        print(f"\n===== {step} " + "=" * (60 - len(step)))
        r = subprocess.run([sys.executable, os.path.join(HERE, step)], env=env)
        if r.returncode != 0:
            sys.exit(f"\n{step} failed (exit {r.returncode}); stopping.")
    print("\n" + "=" * 66)
    print("Refresh complete. If the server is running, just reload:")
    print("  http://127.0.0.1:8080/viewer.html      (tables)")
    print("  http://127.0.0.1:8080/dashboard.html   (charts)")
    print("Server not running? start it with:")
    print('  python -m http.server 8080 --bind 0.0.0.0')

if __name__ == "__main__":
    main()
