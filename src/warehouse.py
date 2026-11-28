"""
Revlytics — build the PostgreSQL analytics warehouse.

    python src/warehouse.py

Steps (all SQL lives in sql/):
  1. create the database if it does not exist (UTF-8)
  2. sql/01_schema.sql          raw schema: the 9 Olist tables
  3. sql/02_load_raw.sql        \\copy the 9 CSVs from data/raw/
  4. sql/03_analytics_model.sql analytics schema: star schema built in SQL

Connection settings use the standard libpq variables — PGHOST, PGPORT, PGUSER,
PGDATABASE (default "revlytics") and PGPASSWORD — read from the environment or
from a local, git-ignored .env file (copy .env.example). The password can also
be kept in pgpass (%APPDATA%\\postgresql\\pgpass.conf on Windows, ~/.pgpass
elsewhere). psql runs with -w, so it never prompts.
"""

import glob
import os
import re
import shutil
import subprocess
import sys
import time

from config import ROOT

SQL_STEPS = ["01_schema.sql", "02_load_raw.sql", "03_analytics_model.sql"]


def load_env(path=ROOT / ".env"):
    """Load KEY=VALUE pairs from .env without overriding real environment variables."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip("'\""))
    os.environ.setdefault("PGDATABASE", "revlytics")


def find_psql():
    if os.environ.get("PSQL"):
        return os.environ["PSQL"]
    if shutil.which("psql"):
        return shutil.which("psql")
    candidates = glob.glob(r"C:\Program Files\PostgreSQL\*\bin\psql.exe")
    if candidates:
        return max(candidates, key=lambda p: int(re.search(r"PostgreSQL\\(\d+)", p).group(1)))
    sys.exit("psql not found: install the PostgreSQL client or set PSQL=/path/to/psql")


def psql_command(database=None):
    cmd = [find_psql(), "-X", "-q", "-w", "-v", "ON_ERROR_STOP=1"]
    return cmd + (["-d", database] if database else [])


def ensure_database(name):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        sys.exit(f"Invalid database name: {name!r}")
    check = subprocess.run(
        psql_command("postgres") + ["-tAc", f"SELECT 1 FROM pg_database WHERE datname = '{name}'"],
        capture_output=True, text=True)
    if check.returncode != 0:
        sys.exit(f"Cannot connect to PostgreSQL:\n{check.stderr.strip()}\n"
                 "Set PGHOST/PGPORT/PGUSER/PGPASSWORD (see .env.example).")
    if check.stdout.strip() != "1":
        subprocess.run(psql_command("postgres") + [
            "-c", f"CREATE DATABASE {name} ENCODING 'UTF8' TEMPLATE template0"], check=True)
        print(f"[DB] created database {name}")


def main():
    load_env()
    db = os.environ["PGDATABASE"]
    print(f"[DB] {os.environ.get('PGUSER', '<default user>')}@"
          f"{os.environ.get('PGHOST', 'localhost')}:{os.environ.get('PGPORT', '5432')}/{db}")
    ensure_database(db)
    for step in SQL_STEPS:
        start = time.time()
        # cwd = repo root so the relative \copy paths in 02_load_raw.sql resolve
        subprocess.run(psql_command() + ["-f", str(ROOT / "sql" / step)], cwd=ROOT, check=True)
        print(f"[SQL] {step:26s} {time.time() - start:6.1f}s")
    print("[OK] Warehouse ready. Reconcile with: python src/validate_kpis.py --sql")


if __name__ == "__main__":
    main()
