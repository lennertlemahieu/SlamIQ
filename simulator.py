"""Replay historical men's singles draws using a match probability model."""

from collections import Counter
from pathlib import Path
import json
import numpy as np
import pandas as pd
import psycopg
import streamlit as st


ROUNDS = {
    "R128": "First round",
    "R64": "Second round",
    "R32": "Third round",
    "R16": "Round of 16",
    "QF": "Quarterfinals",
    "SF": "Semifinals",
    "F": "Final",
}
FACTORS = ("Ranking", "Height", "Age", "Hand")
EDITION_COLUMNS = ["edition_id", "tournament", "start_date", "surface"]
MATCH_QUERY = """
    SELECT g.tournament_id AS edition_id,
           g.tournament_name AS tournament, g.start_date, g.surface,
           m.round AS round_code, m.score,
           w.player_id AS winner_id, pw.player_name AS winner_name,
           w.pre_match_ranking AS winner_rank, w.age AS winner_age,
           pw.height_cm AS winner_height, pw.hand AS winner_hand,
           l.player_id AS loser_id, pl.player_name AS loser_name,
           l.pre_match_ranking AS loser_rank, l.age AS loser_age,
           pl.height_cm AS loser_height, pl.hand AS loser_hand
    FROM final_project.grand_slams g
    JOIN final_project.matches m ON m.tournament_id = g.tournament_id
    JOIN final_project.match_players w ON w.match_id = m.match_id AND w.won
    JOIN final_project.match_players l ON l.match_id = m.match_id AND NOT l.won
    JOIN final_project.players pw ON pw.player_id = w.player_id
    JOIN final_project.players pl ON pl.player_id = l.player_id
    WHERE m.round IN ('R128', 'R64', 'R32', 'R16', 'QF', 'SF', 'F')
    ORDER BY g.start_date, g.tournament_id, m.match_id
"""


def restore_draw(matches):
    """Trace the recorded match connections from the final to the opening round."""
    rounds = [matches[matches["round_code"].eq(code)] for code in ROUNDS]
    if [len(rows) for rows in rounds] != [64, 32, 16, 8, 4, 2, 1]:
        raise ValueError("This edition requires a complete 128-player draw to replay.")

    first_round = rounds[0]
    entrants = pd.concat([
        first_round[[f"{side}_{field}" for field in
                     ("id", "name", "rank", "age", "height", "hand")]]
        .rename(columns=lambda col: col.removeprefix(f"{side}_"))
        for side in ("winner", "loser")
    ]).set_index("id")
    if not entrants.index.is_unique or entrants.index.hasnans:
        raise ValueError("This edition has missing or repeated first-round entrants.")

    previous_matches = []
    for rows in rounds[:-1]:
        if not rows["winner_id"].is_unique:
            raise ValueError("This edition has inconsistent recorded match winners.")
        previous_matches.append(rows.set_index("winner_id")["loser_id"].to_dict())

    def incoming_slots(player_id, round_index):
        if round_index < 0:
            return [player_id]
        if player_id not in previous_matches[round_index]:
            raise ValueError("This edition has gaps in its recorded draw.")
        opponent_id = previous_matches[round_index][player_id]
        return (incoming_slots(player_id, round_index - 1)
                + incoming_slots(opponent_id, round_index - 1))

    final = rounds[-1].iloc[0]
    slots = incoming_slots(final.winner_id, 5) + incoming_slots(final.loser_id, 5)
    if len(set(slots)) != 128 or set(slots) != set(entrants.index):
        raise ValueError("This edition has inconsistent draw connections.")
    return entrants.loc[slots], final.winner_name


def grouped_values(players, opponents):
    rank = pd.to_numeric(players["rank"], errors="coerce")
    rival = pd.to_numeric(opponents["rank"], errors="coerce")
    ranking = np.select([rank.lt(rival), rank.gt(rival)], ["Higher-ranked", "Lower-ranked"], default="")
    return pd.DataFrame({
        "Ranking": ranking,
        "Height": pd.cut(players["height"].astype(float), [0, 180, 185, 190, 195, 200, np.inf],
                         right=False, labels=["Under 180", "180–184", "185–189", "190–194", "195–199", "200+"]),
        "Age": pd.cut(players["age"].astype(float), [0, 20, 23, 26, 29, 32, 35, np.inf],
                      right=False, labels=["Under 20", "20–22", "23–25", "26–28", "29–31", "32–34", "35+"]),
        "Hand": players["hand"].map({"L": "Left", "R": "Right"}),
    })


def reference_rates(history):
    sides = [history.filter(regex=f"^{side}_").rename(columns=lambda col: col.split("_", 1)[1])
             for side in ("winner", "loser")]
    observations = pd.concat([
        grouped_values(players, sides[1-i]).assign(won=1-i)
        for i, players in enumerate(sides)
    ])
    rates = {}
    for factor in FACTORS:
        rows = observations[observations[factor].ne("")]
        summary = rows.groupby(factor, observed=True).won.agg(["sum", "count"])
        rates[factor] = {str(group): (int(row["sum"]), int(row["count"]))
                         for group, row in summary.iterrows()}
    return rates


def simulate(draw, rates, seed, trials=500):
    players = draw.reset_index(drop=True)
    size = len(players)
    # Compare all potential opponents once so all 500 runs use identical odds.
    first = players.iloc[np.repeat(np.arange(size), size)].reset_index(drop=True)
    second = players.iloc[np.tile(np.arange(size), size)].reset_index(drop=True)
    groups = grouped_values(first, second)
    probabilities = np.full((size, size), 0.5)
    shifts = {}
    for factor in FACTORS:
        lookup = {key: wins / total for key, (wins, total) in rates[factor].items()}
        observed = groups[factor].astype(object).map(lookup).to_numpy(dtype=float).reshape(size, size)
        # Center each factor at 50%, then average the four symmetric comparisons.
        shifts[factor] = np.nan_to_num((observed - observed.T) / 8, nan=0.0)
        probabilities += shifts[factor]

    def profile(index):
        row = players.iloc[index]
        rank = int(row["rank"]) if pd.notna(row["rank"]) else None
        return {"name": str(row["name"]), "rank": rank}

    def factor_detail(factor, a, b):
        group = groups[factor].iat[a * size + b]
        group = str(group) if pd.notna(group) and group else "Unknown / tied"
        record = rates[factor].get(group)
        return {"group": group, "record": record}

    rng = np.random.default_rng(seed)
    remaining = np.tile(np.arange(size), (trials, 1))
    rounds = []
    for _ in ROUNDS:
        a, b = remaining[:, ::2], remaining[:, 1::2]
        chance = probabilities[a, b]
        remaining = np.where(rng.random(a.shape) < chance, a, b)
        matches = []
        for left, right, winner in zip(a[0], b[0], remaining[0]):
            matches.append({
                "players": [profile(left), profile(right)],
                "p": float(probabilities[left, right]), "winner": int(winner == right),
                "factors": [{"name": factor, "left": factor_detail(factor, left, right),
                             "right": factor_detail(factor, right, left),
                             "shift": float(shifts[factor][left, right])} for factor in FACTORS],
            })
        rounds.append(matches)
    odds = pd.DataFrame([(players.iloc[i]["name"], n/trials)
                         for i, n in Counter(remaining[:, 0]).most_common()],
                        columns=["Player", "Estimated title chance"])
    return rounds, odds


@st.cache_data(ttl=600, show_spinner=False)
def load_matches(_run_query):
    return _run_query(MATCH_QUERY)


def render_simulator(run_query):
    st.header("Grand Slam Simulator")
    st.caption("Replay a men's singles Grand Slam with its original entrants and bracket.")

    try:
        with st.spinner("Loading historical Grand Slam draws…"):
            matches = load_matches(run_query)
    except psycopg.Error:
        st.error("Could not load the historical draws from Supabase. Try again shortly.")
        return

    editions = matches[EDITION_COLUMNS].drop_duplicates().sort_values(
        "start_date", ascending=False
    )
    if editions.empty:
        st.info("No historical Grand Slam draws are available.")
        return

    editions["year"] = pd.to_datetime(editions["start_date"]).dt.year
    editions = editions.set_index("edition_id", drop=False)
    labels = {
        edition_id: f"{row.tournament} {row.year}"
        for edition_id, row in editions.iterrows()
    }
    options = list(labels)
    default = next((i for i, item in enumerate(options)
                    if labels[item] == "Wimbledon 2022"), 0)
    with st.form("grand_slam_simulator"):
        edition_id = st.selectbox(
            "Grand Slam edition", options, index=default, format_func=labels.__getitem__
        )
        scope = st.radio("Use research findings from", ["This tournament", "This court surface"], horizontal=True)
        run = st.form_submit_button("Simulate tournament", type="primary")

    if run:
        st.session_state.pop("research_replay", None)
        edition = editions.loc[edition_id]
        try:
            draw, actual_champion = restore_draw(matches[matches["edition_id"].eq(edition_id)])
        except ValueError as error:
            st.warning(str(error))
            return

        field = "tournament" if scope == "This tournament" else "surface"
        history = matches[matches[field].eq(edition[field]) & matches.edition_id.ne(edition_id)]
        if history.empty:
            st.warning("No other editions match this reference group. Try the surface option.")
            return
        rounds, odds = simulate(draw, reference_rates(history), np.random.default_rng())
        years = sorted(pd.to_datetime(history.start_date).dt.year.unique())
        reference = f"{edition[field]} · {len(history):,} historical matches · " + ", ".join(map(str, years))
        data = {"edition": labels[edition_id], "surface": edition.surface, "rounds": rounds,
                "labels": list(ROUNDS.values()), "actual": str(actual_champion), "reference": reference}
        st.session_state["research_replay"] = data, odds

    if "research_replay" not in st.session_state:
        return
    data, odds = st.session_state["research_replay"]
    template = Path(__file__).with_name("draw_board.html").read_text(encoding="utf-8")
    payload = json.dumps(data, allow_nan=False).replace("<", "\\u003c")
    st.iframe(template.replace("__DRAW_DATA__", payload), height="content", alt="Interactive Grand Slam draw")
    with st.expander("Title chances across 500 simulations"):
        st.dataframe(odds, hide_index=True, width="stretch", column_config={
            "Estimated title chance": st.column_config.NumberColumn(format="percent"),
        })
    with st.expander("How the four research findings set the odds"):
        st.write("The reference group uses all available years for the chosen tournament or surface, "
                 "excluding the replayed edition. It counts recorded wins and appearances using the "
                 "same categories as the analytics charts. Later editions can contribute to this retrospective replay.")
        st.write("Start each player at 50%. For each factor, subtract the opponent group's win rate "
                 "from the player's group win rate and divide that difference by eight. Add the four "
                 "adjustments. This gives each factor equal weight and gives zero adjustment for equal "
                 "groups or missing rates. These are illustrative odds from descriptive findings.")
