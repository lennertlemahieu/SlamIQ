from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st


QUERY = """
WITH history AS (
    SELECT mp.*, m.tournament_id,
           DENSE_RANK() OVER (
               PARTITION BY mp.player_id ORDER BY e.start_date, e.tournament_id
           ) - 1 AS experience
    FROM final_project.match_players mp
    JOIN final_project.matches m ON m.match_id = mp.match_id
    JOIN final_project.grand_slams e ON e.tournament_id = m.tournament_id
)
SELECT g.tournament_name AS tournament, g.surface, mp.player_id, mp.won,
       p.height_cm, p.hand, mp.age, mp.experience,
       CASE WHEN mp.pre_match_ranking <= 0 OR opp.pre_match_ranking <= 0 THEN NULL
            WHEN mp.pre_match_ranking < opp.pre_match_ranking THEN 'Higher-ranked'
            WHEN mp.pre_match_ranking > opp.pre_match_ranking THEN 'Lower-ranked'
       END AS rank_group
FROM history mp
JOIN final_project.match_players opp ON opp.match_id = mp.match_id AND opp.player_id <> mp.player_id
JOIN final_project.grand_slams g ON g.tournament_id = mp.tournament_id
JOIN final_project.players p ON p.player_id = mp.player_id
"""

BANDS = {
    "Height (cm)": ("height_cm", [180,185,190,195,200], ["Under 180","180–184","185–189","190–194","195–199","200+"]),
    "Age (years)": ("age", [20,23,26,29,32,35], ["Under 20","20–22","23–25","26–28","29–31","32–34","35+"]),
    "Weight (kg)": ("weight_kg", [75,80,85,90], ["Under 75","75–79","80–84","85–89","90+"]),
    "Previous Slams in dataset": ("experience", [1,5,10], ["0","1–4","5–9","10+"]),
}


def summarize(rows, factor, dimension, adjusted):
    rows = rows.copy()
    if factor == "Handedness":
        groups = rows.hand.map({"L":"Left-handed", "R":"Right-handed"})
    else:
        column, cuts, labels = BANDS[factor]
        groups = pd.cut(pd.to_numeric(rows[column]), [-float("inf"), *cuts, float("inf")],
                        labels=labels, right=False)
    rows["Group"] = groups
    rows["Ranking"] = rows.rank_group if adjusted else "All players"
    counts = (rows.groupby([dimension, "Group", "Ranking"], observed=True).won
              .agg(Wins="sum", Appearances="size").reset_index())
    counts["Win rate (%)"] = 100 * counts.Wins / counts.Appearances
    return counts


def render_findings(rows):
    st.subheader("Tournament findings")
    tournaments = sorted(rows.tournament.dropna().unique())
    default = tournaments.index("Wimbledon") if "Wimbledon" in tournaments else 0
    tournament = st.selectbox("Tournament to highlight", tournaments, index=default)
    matches = rows[rows.tournament.eq(tournament)]
    comparisons = [
        ("Height (cm)", "195–199", "185–189"),
        ("Age (years)", "20–22", "26–28"),
        ("Handedness", "Left-handed", "Right-handed"),
    ]
    st.caption("The same pairs are compared across tournaments. A comparison is marked as sparse "
               "when either group has fewer than 20 appearances.")
    for factor, first, second in comparisons:
        table = summarize(matches, factor, "tournament", True)
        directions = []
        st.markdown(f"**{factor} · {first} vs. {second}**")
        for rank in ("Higher-ranked", "Lower-ranked"):
            groups = table[table.Ranking.eq(rank)].set_index("Group")
            if first not in groups.index or second not in groups.index:
                st.caption(f"{rank}: no appearances in at least one comparison group.")
                continue
            a, b = groups.loc[first], groups.loc[second]
            difference = a["Win rate (%)"] - b["Win rate (%)"]
            sparse = min(a.Appearances, b.Appearances) < 20
            directions.append((difference, sparse))
            st.write(f"{rank} · {a['Win rate (%)']:.1f}% ({a.Wins:.0f}/{a.Appearances:.0f}) vs. "
                     f"{b['Win rate (%)']:.1f}% ({b.Wins:.0f}/{b.Appearances:.0f})"
                     + (" · sparse comparison" if sparse else ""))
        if len(directions) == 2:
            (high, sparse_high), (low, sparse_low) = directions
            if high * low > 0:
                message = f"{first if high > 0 else second} had the higher observed win rate in both ranking groups."
            elif high * low < 0:
                message = "The group with the higher observed win rate changed between the two ranking groups."
            else:
                message = "At least one ranking group had equal observed win rates."
            if sparse_high or sparse_low:
                message += " At least one comparison has limited data."
            st.caption(message)
    if tournament == "Wimbledon":
        st.caption("Wimbledon is the only grass Grand Slam in this dataset, so these matches cannot "
                   "distinguish a Wimbledon association from a grass-court association.")


def render_research(run_query, where_clause, params):
    st.header("How do player characteristics relate to winning?")
    left, right = st.columns(2)
    factor = left.selectbox("Player characteristic", ["Height (cm)", "Age (years)", "Handedness",
                                                     "Weight (kg)", "Previous Slams in dataset"])
    dimension = right.radio("Compare by", ["Tournament", "Surface"], horizontal=True)
    mode = st.radio("Ranking comparison", ["Within ranking groups", "All players together"], horizontal=True)
    adjusted = mode == "Within ranking groups"
    st.caption("Higher-ranked means the player had a better ATP ranking than their opponent in that match. "
               "Comparisons within these groups still include different ranking gaps.")
    rows = run_query(QUERY + where_clause, params)
    if factor == "Weight (kg)":
        weights = pd.read_csv(Path(__file__).with_name("profile_weights.csv"))
        rows = rows.merge(weights, on="player_id", how="left", validate="many_to_one")
        st.caption("Weight comes from archived DataHub ATP profiles matched by unique normalized full name "
                   "and birth date. These are historical profile measurements. "
                   f"{rows.loc[rows.weight_kg.notna(),'player_id'].nunique()} of "
                   f"{rows.player_id.nunique()} selected players have a matched weight.")
    if factor == "Previous Slams in dataset":
        st.caption("Counts earlier Grand Slam editions played since the dataset began in 2020, "
                   "including editions outside the active filters. Career totals can be higher.")
    table = summarize(rows, factor, dimension.lower(), adjusted).rename(columns={dimension.lower():dimension})
    st.caption(f"{int(table.Appearances.sum()):,} of {len(rows):,} selected player appearances included. "
               "Each appearance needs a known characteristic; the ranking comparison also requires two distinct known ranks.")
    if table.empty:
        st.info("No qualifying appearances for this selection.")
        return
    fig = px.bar(table, x="Group", y="Win rate (%)", color="Ranking", facet_col=dimension,
                 facet_col_wrap=2, barmode="group", hover_data=["Wins","Appearances"],
                 category_orders={"Group": BANDS[factor][2]} if factor in BANDS else {},
                 color_discrete_map={"Higher-ranked":"#9fca48","Lower-ranked":"#4ba9d5","All players":"#66b6a3"})
    fig.update_yaxes(range=[0,100])
    fig.add_hline(y=50, line_dash="dot")
    fig.for_each_annotation(lambda label: label.update(text=label.text.split("=", 1)[-1]))
    fig.update_layout(
        height=270 * ((table[dimension].nunique() + 1) // 2),
        font=dict(size=15), legend_title_text="ATP rank vs. opponent",
    )
    st.plotly_chart(fig, width="stretch")
    st.dataframe(table.round({"Win rate (%)":1}), hide_index=True, width="stretch")
    st.caption("Compare wins alongside appearances. A group with one win in one appearance also shows 100%.")
    render_findings(rows)
