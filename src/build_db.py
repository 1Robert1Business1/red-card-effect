"""Run the SQL files in order and write data/matches.duckdb."""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "matches.duckdb"


def build(raw_files, db_path):
    con = duckdb.connect(str(db_path))
    escaped = str(raw_files).replace("'", "''")
    con.execute(f"SET VARIABLE raw_files = '{escaped}'")
    for script in sorted((ROOT / "sql").glob("*.sql")):
        con.execute(script.read_text(encoding="utf-8"))
    return con


def main():
    if not any((ROOT / "data" / "raw").glob("*.json")):
        raise SystemExit("No match files in data/raw. Run: python src/download.py")
    DB.unlink(missing_ok=True)
    con = build((ROOT / "data" / "raw" / "*.json").as_posix(), DB)
    for reason, matches in con.sql("SELECT status, count(*) FROM match_checks GROUP BY 1 ORDER BY 2 DESC").fetchall():
        print(f"{matches:>7,}  {reason}")
    con.close()


if __name__ == "__main__":
    main()
