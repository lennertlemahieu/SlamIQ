"""Rebuild the portable relational database from the project's staged CSV exports."""
import csv
import sqlite3
import sys
import tempfile
from pathlib import Path


TABLES = {
    "players": ("players_2024", "player_id INTEGER PRIMARY KEY, player_name TEXT NOT NULL, birth_date TEXT, hand TEXT, height_cm REAL"),
    "grand_slams": ("grand_slams_2024", "tournament_id TEXT PRIMARY KEY, tournament_name TEXT NOT NULL, surface TEXT, start_date TEXT NOT NULL"),
    "matches": ("matches_to_load_2024", "match_id TEXT PRIMARY KEY, tournament_id TEXT NOT NULL REFERENCES grand_slams, round TEXT, score TEXT"),
    "match_players": ("match_players_2024", "match_id TEXT NOT NULL REFERENCES matches, player_id INTEGER NOT NULL REFERENCES players, pre_match_ranking INTEGER, age REAL, won INTEGER NOT NULL CHECK(won IN (0,1)), PRIMARY KEY(match_id,player_id), UNIQUE(match_id,won)"),
}


def build(data, destination):
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        db = Path(temporary) / "tennis.sqlite"
        conn = sqlite3.connect(db)
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            for table, (initial, definition) in TABLES.items():
                conn.execute(f"CREATE TABLE {table} ({definition})")
                columns = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
                for source in [data / (initial + ".csv"), data / "supabase_import" / (table + "_new.csv")]:
                    with source.open(encoding="utf-8-sig", newline="") as stream:
                        reader = csv.DictReader(stream)
                        for row in reader:
                            values = [None if row[c] in ("", "NA") else row[c] for c in columns]
                            if table == "match_players":
                                values[-1] = {"TRUE": 1, "FALSE": 0}[values[-1].upper()]
                            conn.execute(f"INSERT INTO {table} VALUES ({','.join('?' for _ in values)})", values)
            bad = conn.execute("SELECT match_id FROM matches LEFT JOIN match_players USING(match_id) GROUP BY match_id HAVING count(player_id) <> 2 OR sum(won) <> 1").fetchone()
            if bad:
                raise ValueError(f"Incomplete match: {bad[0]}")
            conn.commit()
        finally:
            conn.close()
        db.replace(destination)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(__file__).with_name("tennis.sqlite"))
