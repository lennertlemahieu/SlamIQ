import os
import streamlit as st
import psycopg
from dotenv import load_dotenv
import pandas as pd
import plotly.express as px


load_dotenv()

st.set_page_config(
    page_title="SlamIQ | Tennis Analytics",
    page_icon="🎾",
    layout="wide"
)

st.markdown("""
    <div style="padding: 15px 0 25px 0;">
        <p style="color: #C8F542; font-size: 13px;
                  letter-spacing: 4px; font-weight: 600;">
            GRAND SLAM ANALYTICS
        </p>
        <h1 style="font-size: 65px; margin: 0;">
            Slam<span style="color: #C8F542;">IQ</span>
        </h1>
        <p style="font-size: 22px; color: #CBD5E1;">
            The Data Behind Grand Slam Success
        </p>
        <p style="font-size: 15px; color: #94A3B8;">
            Men's Singles | 2020–2026
        </p>
    </div>
""", unsafe_allow_html=True)

# Sidebar filters
with st.sidebar:

    st.header("SlamIQ")
    st.caption("GRAND SLAM ANALYTICS")


    st.divider()
    st.subheader("Explore the data")

    selected_year = st.selectbox(
        "Year",
        ["All years"] + list(range(2020, 2027))
    )

    selected_tournament = st.selectbox(
        "Tournament",
        [
            "All Grand Slams",
            "Australian Open",
            "Roland Garros",
            "Wimbledon",
            "US Open"
        ]
    )

    selected_surface = st.selectbox(
        "Court surface",
        ["All surfaces", "Hard", "Clay", "Grass"]
    )

    st.divider()
    st.caption("🟢 Live Supabase database")
# Build dynamic SQL filters
conditions = []
params = []

if selected_year != "All years":
    conditions.append("EXTRACT(YEAR FROM g.start_date) = %s")
    params.append(selected_year)

if selected_tournament != "All Grand Slams":
    conditions.append("g.tournament_name = %s")
    params.append(selected_tournament)

if selected_surface != "All surfaces":
    conditions.append("LOWER(g.surface) = %s")
    params.append(selected_surface.lower())

where_clause = ""

if conditions:
    where_clause = "WHERE " + " AND ".join(conditions)

# Connect to Supabase
with psycopg.connect(
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    sslmode="require"
) as conn:

    with conn.cursor() as cur:

        cur.execute(f"""
            SELECT
                COUNT(DISTINCT g.tournament_id),
                COUNT(DISTINCT m.match_id),
                COUNT(DISTINCT mp.player_id),
                COUNT(mp.player_id)
            FROM final_project.grand_slams g
            JOIN final_project.matches m
                ON g.tournament_id = m.tournament_id
            JOIN final_project.match_players mp
                ON m.match_id = mp.match_id
            {where_clause};
        """, params)

        tournaments, matches, players, observations = cur.fetchone()

# Display database statistics
col1, col2, col3, col4 = st.columns(4)

col1.metric("Grand Slams", f"{tournaments:,}", border=True)
col2.metric("Matches", f"{matches:,}", border=True)
col3.metric("Unique Players", f"{players:,}", border=True)
col4.metric("Player Appearances", f"{observations:,}", border=True)

st.success("Live connection to Supabase established.")

st.caption(
    "2026 data includes the Australian Open and Roland Garros only."
)

# Reusable database query function
def run_query(query, parameters=None):

    with psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        sslmode="require"
    ) as conn:

        with conn.cursor() as cur:
            cur.execute(query, parameters)
            rows = cur.fetchall()
            columns = [col.name for col in cur.description]

    return pd.DataFrame(rows, columns=columns)

tab_height, tab_age, tab_hand, tab_ranking = st.tabs([
    "📏 Height",
    "📅 Age",
    "🎾 Handedness",
    "🏆 Ranking"
])

with tab_height:
    st.divider()
    st.header("Does height matter?")

    height_query = f"""
        WITH height_data AS (
            SELECT
                CASE
                    WHEN p.height_cm < 180 THEN 'Under 180'
                    WHEN p.height_cm < 185 THEN '180-184'
                    WHEN p.height_cm < 190 THEN '185-189'
                    WHEN p.height_cm < 195 THEN '190-194'
                    WHEN p.height_cm < 200 THEN '195-199'
                    WHEN p.height_cm >= 200 THEN '200+'
                END AS height_group,
                mp.won
            FROM final_project.match_players mp
            JOIN final_project.players p
                ON mp.player_id = p.player_id
            JOIN final_project.matches m
                ON mp.match_id = m.match_id
            JOIN final_project.grand_slams g
                ON m.tournament_id = g.tournament_id
            {where_clause}
        )
        SELECT
            height_group,
            COUNT(*) AS appearances,
            COUNT(*) FILTER (WHERE won) AS wins,
            ROUND(
                100.0 * COUNT(*) FILTER (WHERE won)
                / COUNT(*), 2
            ) AS win_percentage
        FROM height_data
        WHERE height_group IS NOT NULL
        GROUP BY height_group;
    """

    height_df = run_query(height_query, params)

    height_df["win_percentage"] = (
        height_df["win_percentage"].astype(float)
    )

    height_order = [
        "Under 180",
        "180-184",
        "185-189",
        "190-194",
        "195-199",
        "200+"
    ]

    height_df["height_group"] = pd.Categorical(
        height_df["height_group"],
        categories=height_order,
        ordered=True
    )

    height_df = height_df.sort_values("height_group")

    if not height_df.empty:

        best_height = height_df.loc[
            height_df["win_percentage"].idxmax()
        ]

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Most successful height group",
            f"{best_height['height_group']} cm",
            border=True
        )

        c2.metric(
            "Highest win rate",
            f"{best_height['win_percentage']:.2f}%",
            border=True
        )

        c3.metric(
            "Player appearances analyzed",
            f"{height_df['appearances'].sum():,}",
            border=True
        )

        fig = px.bar(
            height_df,
            x="height_group",
            y="win_percentage",
            text="win_percentage",
            hover_data=["appearances", "wins"],
            category_orders={"height_group": height_order},
            labels={
                "height_group": "Height (cm)",
                "win_percentage": "Win percentage (%)"
            }
        )

        fig.update_traces(
            marker_color="#C8F542",
            texttemplate="%{text:.2f}%",
            textposition="outside"
        )

        fig.add_hline(
            y=50,
            line_dash="dash",
            line_color="white"
        )

        fig.update_layout(
            paper_bgcolor="#101827",
            plot_bgcolor="#101827",
            font_color="#F8FAFC",
            yaxis_range=[0, 110],
            height=450,
            showlegend=False
        )

        st.plotly_chart(fig, width="stretch")

        st.dataframe(
            height_df,
            width="stretch",
            hide_index=True
        )

    else:
        st.info("No data available for the selected filters.")

# Age analysis
with tab_age:
    st.divider()
    st.header("What is the peak age in tennis?")

    age_query = f"""
    WITH age_data AS (
        SELECT
            CASE
                WHEN mp.age < 20 THEN 'Under 20'
                WHEN mp.age < 23 THEN '20-22'
                WHEN mp.age < 26 THEN '23-25'
                WHEN mp.age < 29 THEN '26-28'
                WHEN mp.age < 32 THEN '29-31'
                WHEN mp.age < 35 THEN '32-34'
                WHEN mp.age >= 35 THEN '35+'
            END AS age_group,
            mp.won
        FROM final_project.match_players mp
        JOIN final_project.matches m
            ON mp.match_id = m.match_id
        JOIN final_project.grand_slams g
            ON m.tournament_id = g.tournament_id
        {where_clause}
    )
    SELECT
        age_group,
        COUNT(*) AS appearances,
        COUNT(*) FILTER (WHERE won) AS wins,
        ROUND(
            100.0 * COUNT(*) FILTER (WHERE won)
            / COUNT(*), 2
        ) AS win_percentage
    FROM age_data
    WHERE age_group IS NOT NULL
    GROUP BY age_group;
"""

    age_df = run_query(age_query, params)

    age_df["win_percentage"] = (
        age_df["win_percentage"].astype(float)
    )

    age_order = [
        "Under 20",
        "20-22",
        "23-25",
        "26-28",
        "29-31",
        "32-34",
        "35+"
    ]

    age_df["age_group"] = pd.Categorical(
        age_df["age_group"],
        categories=age_order,
        ordered=True
    )

    age_df = age_df.sort_values("age_group")

    if not age_df.empty:

        best_age = age_df.loc[
            age_df["win_percentage"].idxmax()
        ]

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Most successful age group",
            str(best_age["age_group"]),
            border=True
        )

        c2.metric(
            "Highest win rate",
            f"{best_age['win_percentage']:.2f}%",
            border=True
        )

        c3.metric(
            "Player appearances analyzed",
            f"{age_df['appearances'].sum():,}",
            border=True
        )

        fig = px.bar(
            age_df,
            x="age_group",
            y="win_percentage",
            text="win_percentage",
            hover_data=["appearances", "wins"],
            category_orders={"age_group": age_order},
            labels={
                "age_group": "Age group (years)",
                "win_percentage": "Win percentage (%)"
            }
        )

        fig.update_traces(
            marker_color="#C8F542",
            texttemplate="%{text:.2f}%",
            textposition="outside"
        )

        fig.add_hline(
            y=50,
            line_dash="dash",
            line_color="white"
        )

        fig.update_layout(
            paper_bgcolor="#101827",
            plot_bgcolor="#101827",
            font_color="#F8FAFC",
            yaxis_range=[0, 110],
            height=450,
            showlegend=False
        )

        st.plotly_chart(fig, width="stretch")

        st.dataframe(
            age_df,
            width="stretch",
            hide_index=True
        )

    else:
        st.info("No data available for the selected filters.")

# Handedness analysis
with tab_hand:
    st.divider()
    st.header("Do left-handed players have an advantage?")

    hand_query = f"""
    WITH hand_data AS (
        SELECT
            CASE
                WHEN p.hand = 'R' THEN 'Right-handed'
                WHEN p.hand = 'L' THEN 'Left-handed'
            END AS hand,
            mp.won
        FROM final_project.match_players mp
        JOIN final_project.players p
            ON mp.player_id = p.player_id
        JOIN final_project.matches m
            ON mp.match_id = m.match_id
        JOIN final_project.grand_slams g
            ON m.tournament_id = g.tournament_id
        {where_clause}
    )
    SELECT
        hand,
        COUNT(*) AS appearances,
        COUNT(*) FILTER (WHERE won) AS wins,
        ROUND(
            100.0 * COUNT(*) FILTER (WHERE won)
            / COUNT(*), 2
        ) AS win_percentage
    FROM hand_data
    WHERE hand IS NOT NULL
    GROUP BY hand;
"""

    hand_df = run_query(hand_query, params)

    hand_df["win_percentage"] = (
        hand_df["win_percentage"].astype(float)
    )

    if not hand_df.empty:

        fig = px.bar(
            hand_df,
            x="hand",
            y="win_percentage",
            color="hand",
            text="win_percentage",
            hover_data=["appearances", "wins"],
            color_discrete_map={
                "Right-handed": "#C8F542",
                "Left-handed": "#38BDF8"
            },
            labels={
                "hand": "Dominant hand",
                "win_percentage": "Win percentage (%)"
            }
        )

        fig.update_traces(
            texttemplate="%{text:.2f}%",
            textposition="outside"
        )

        fig.add_hline(
            y=50,
            line_dash="dash",
            line_color="white"
        )

        fig.update_layout(
            paper_bgcolor="#101827",
            plot_bgcolor="#101827",
            font_color="#F8FAFC",
            yaxis_range=[0, 110],
            height=400,
            showlegend=False
        )

        st.plotly_chart(fig, width="stretch")

        st.dataframe(
            hand_df,
            hide_index=True,
            width="stretch"
        )

    else:
        st.info("No data available for the selected filters.")


# Ranking analysis
with tab_ranking:
    st.divider()
    st.header("How important is player ranking?")

    ranking_query = f"""
        WITH ranking_data AS (
            SELECT
                CASE
                    WHEN mp.pre_match_ranking
                        < opponent.pre_match_ranking
                    THEN 'Higher-ranked'
                    WHEN mp.pre_match_ranking
                        > opponent.pre_match_ranking
                    THEN 'Lower-ranked'
                END AS ranking_status,
                mp.won
            FROM final_project.match_players mp
            JOIN final_project.match_players opponent
                ON mp.match_id = opponent.match_id
                AND mp.player_id <> opponent.player_id
            JOIN final_project.matches m
                ON mp.match_id = m.match_id
            JOIN final_project.grand_slams g
                ON m.tournament_id = g.tournament_id
            {where_clause}
        )
        SELECT
            ranking_status,
            COUNT(*) AS appearances,
            COUNT(*) FILTER (WHERE won) AS wins,
            ROUND(
                100.0 * COUNT(*) FILTER (WHERE won)
                / COUNT(*), 2
            ) AS win_percentage
        FROM ranking_data
        WHERE ranking_status IS NOT NULL
        GROUP BY ranking_status;
    """

    ranking_df = run_query(ranking_query, params)

    ranking_df["win_percentage"] = (
        ranking_df["win_percentage"].astype(float)
    )

    if not ranking_df.empty:

        fig = px.bar(
            ranking_df,
            x="ranking_status",
            y="win_percentage",
            color="ranking_status",
            text="win_percentage",
            hover_data=["appearances", "wins"],
            color_discrete_map={
                "Higher-ranked": "#C8F542",
                "Lower-ranked": "#F97316"
            },
            labels={
                "ranking_status": "Relative ranking",
                "win_percentage": "Win percentage (%)"
            }
        )

        fig.update_traces(
            texttemplate="%{text:.2f}%",
            textposition="outside"
        )

        fig.add_hline(
            y=50,
            line_dash="dash",
            line_color="white"
        )

        fig.update_layout(
            paper_bgcolor="#101827",
            plot_bgcolor="#101827",
            font_color="#F8FAFC",
            yaxis_range=[0, 110],
            height=400,
            showlegend=False
        )

        st.plotly_chart(fig, width="stretch")

        st.dataframe(
            ranking_df,
            hide_index=True,
            width="stretch"
        )

    else:
        st.info("No data available for the selected filters.")

# Research conclusions
st.divider()
st.header("Research Findings")

st.caption(
    "Based on the complete available dataset, "
    "independent of the selected sidebar filters."
)

col1, col2, col3 = st.columns(3)

with col1:
    st.subheader("Height")
    st.metric("195–199 cm", "60.86%")
    st.write(
        "Players between 195 and 199 cm recorded "
        "the highest overall win percentage."
    )

with col2:
    st.subheader("Age")
    st.metric("20–22 years", "55.12%")
    st.write(
        "Players aged 20–22 recorded the highest "
        "overall win percentage among the age groups."
    )

with col3:
    st.subheader("Handedness")
    st.metric("Right-handed", "50.50%")
    st.write(
        "Right-handed players recorded a higher "
        "overall win percentage than left-handed players."
    )

st.subheader("The importance of ranking")

st.write(
    "Higher-ranked players won 69.75% of matches "
    "with valid and unequal pre-match rankings. "
    "This highlights the importance of considering "
    "player ranking when analyzing physical characteristics."
)

with st.expander("Research Limitations"):
    st.markdown("""
    - The 2026 dataset only includes the Australian Open
      and Roland Garros.
    - Wimbledon was cancelled in 2020.
    - Some players have missing height, handedness
      or ranking information.
    - Players appear multiple times throughout the dataset,
      so observations are not independent.
    - Relative ranking does not fully account for
      differences in player ability.
    - Small sample sizes may affect some group comparisons.
    - The results show associations, not causation.
    """)

with st.expander("Data Sources and Methodology"):
    st.markdown("""
    **Data source:** ATP tennis match and player data
    from the Tennis Sackmann Archive.

    [View original dataset on GitHub](https://github.com/Aneeshers/tennis-sackmann-archive)

    **Scope:** Men's singles Grand Slam matches, 2020–2026.

    **Database:** PostgreSQL hosted on Supabase.

    **Data preparation:** R.

    **Application:** Python, Streamlit, Pandas and Plotly.

    **Methodology:** SQL aggregation, descriptive analysis,
    surface comparisons and relative ranking stratification.

    **Win percentage:** Number of wins divided by
    player appearances, multiplied by 100.
    """)

st.divider()

st.caption(
    "SlamIQ | Applied Data Science | "
    "New College of Florida | 2026"
)

