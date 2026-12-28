"""Run the SQL files in order and write data/matches.duckdb."""

import glob
from pathlib import Path

import duckdb

import download

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "matches.duckdb"


def build(raw_folder, db_path):
    con = duckdb.connect(str(db_path))
    # The folder's own path may hold a quote or square brackets, so escape both.
    raw_files = f"{glob.escape(Path(raw_folder).as_posix())}/*.json".replace("'", "''")
    con.execute(f"SET VARIABLE raw_files = '{raw_files}'")
    for script in sorted((ROOT / "sql").glob("*.sql")):
        con.execute(script.read_text(encoding="utf-8"))
    return con


def main():
    if missing := download.missing():
        raise SystemExit(f"{len(missing)} match files are missing from data/raw. Run: python src/download.py")
    DB.unlink(missing_ok=True)
    con = build(download.RAW, DB)
    for reason, matches in con.sql("SELECT status, count(*) FROM match_checks GROUP BY 1 ORDER BY 2 DESC").fetchall():
        print(f"{matches:>7,}  {reason}")
    con.close()


if __name__ == "__main__":
    main()
