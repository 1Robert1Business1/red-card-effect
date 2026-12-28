"""Download the match files this project uses.

Source: https://github.com/schochastics/football-data (ODC-BY 1.0).
The commit is pinned, so everyone gets the same data.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

COMMIT = "6ba5e7e8f8657b6ccdeb0e89778765423f8d5aaf"
BASE = f"https://raw.githubusercontent.com/schochastics/football-data/{COMMIT}/data/goals_time2"
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"

FROM_2009 = [
    "england_premier-league", "deutschland_bundesliga", "spanien_la-liga",
    "italien_serie-a", "frankreich_ligue-1",
]
FROM_2014 = [
    "belgien_jupiler-league", "danemark_superliga", "niederlande_eredivisie",
    "osterreich_bundesliga", "polen_ekstraklasa", "portugal_liga-portugal",
    "schweiz_super-league",
]
LAST_SEASON = 2024  # the 2024-25 season


def file_names():
    starts = [(name, 2009) for name in FROM_2009] + [(name, 2014) for name in FROM_2014]
    return [f"{name}-{y}-{y + 1}.json" for name, first in starts for y in range(first, LAST_SEASON + 1)]


def missing():
    return [name for name in file_names() if not (RAW / name).exists()]


def fetch(name):
    target = RAW / name
    if target.exists():
        return
    with urlopen(f"{BASE}/{name}", timeout=60) as response:
        body = response.read()
    json.loads(body)  # a cut-off download fails here instead of being saved
    part = target.with_suffix(".part")
    part.write_bytes(body)
    part.replace(target)  # the real name only ever holds a complete file


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    names = file_names()
    with ThreadPoolExecutor(8) as pool:
        for done, _ in enumerate(pool.map(fetch, names), start=1):
            print(f"\r{done}/{len(names)} files", end="", flush=True)
    print()


if __name__ == "__main__":
    main()
