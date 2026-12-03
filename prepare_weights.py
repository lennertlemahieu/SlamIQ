"""Usage: python prepare_weights.py path/to/project/data"""
from pathlib import Path
import re
import sys
import unicodedata

import pandas as pd


def names(series):
    def normalize(value):
        text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
        return re.sub("[^a-z]", "", text.lower())
    return series.map(normalize)


def build(data):
    profiles = pd.read_csv(data / "atp_players.csv", encoding="utf-8-sig", low_memory=False)
    archived = pd.read_csv(data / "player_overviews_UNINDEXED.csv", low_memory=False)
    profiles["name"] = names(profiles.name_first + " " + profiles.name_last)
    profiles["birth"] = pd.to_datetime(profiles.dob, format="%Y%m%d", errors="coerce")
    archived["name"] = names(archived.first_name + " " + archived.last_name)
    archived["birth"] = pd.to_datetime(archived.birthdate, format="%Y.%m.%d", errors="coerce")
    keys = ["name", "birth"]
    matched = profiles.drop_duplicates(keys, keep=False).dropna(subset=keys).merge(
        archived.drop_duplicates(keys, keep=False).dropna(subset=keys), on=keys,
        suffixes=("", "_archive"), validate="one_to_one"
    )
    entrants = set()
    for path in sorted(data.glob("atp_matches_20*.csv")):
        matches = pd.read_csv(path, usecols=["tourney_level", "winner_id", "loser_id"])
        slam = matches[matches.tourney_level.eq("G")]
        entrants.update(slam.winner_id)
        entrants.update(slam.loser_id)
    weights = matched[matched.player_id.isin(entrants) & matched.weight_kg.gt(0)]
    return weights[["player_id", "weight_kg"]].sort_values("player_id")


if __name__ == "__main__":
    build(Path(sys.argv[1])).to_csv(Path(__file__).with_name("profile_weights.csv"), index=False)
