# SlamIQ | Men's Grand Slam tennis

Lennert Lemahieu · Databases for Data Science · New College of Florida

Does a left-handed player win more often? Does the relationship between height, age or handedness and winning look the same across Slams once opponents' ATP rankings are considered? SlamIQ lets a coach or analyst explore those questions and replay a historical draw using the observed win rates.

## Run the application

Download or clone this repository. From the folder containing `app.py`, run:

```shell
python -m venv .venv
```

On Windows:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

On macOS or Linux use `.venv/bin/python` in place of the Windows Python path. Open the local URL Streamlit prints. The included CSV exports build a local SQLite database automatically. Every analytics filter executes SQL against that database. For the original hosted installation, a local `.env` supplies `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and `DB_PASSWORD` for the populated Supabase PostgreSQL schema `final_project`. The sidebar and dashboard identify the app location and database mode. No credentials are needed for the portable version.

## Try these two views

1. In **Research comparisons**, choose **Within ranking groups**, compare by tournament and highlight Wimbledon. The percentages include their numerator and denominator. Change the sidebar year to see how the sample changes.
2. In **Grand Slam Simulator**, choose **Wimbledon 2022**, use other editions of the same tournament as reference and simulate. Read the linked draw from left to right. Select a match to inspect both players' odds and each factor's contribution. Follow the winners into the next round. A check marks the simulated winner.

## From source records to a relational model

The [ATP match archive](https://github.com/Aneeshers/tennis-sackmann-archive) provides Jeff Sackmann's match records, tournament and surface, outcome, round, age and entry ranking. Player records provide height, playing hand and names. The second source, [DataHub's ATP profiles](https://datahub.io/core/atp-world-tour-tennis-data), adds historical weight. A unique normalized name plus birth date links 173 singles entrants to positive recorded weights. Ambiguous or missing matches are excluded from the weight comparison. In the app this profile enrichment joins by player ID after the live query.

The R preparation scripts document the initial 2024 load and extension to other seasons. They split each winner/loser row into two player appearances, build a match key from edition and match number, and reconcile existing player IDs before import. The portable release packages those staged exports in `match_data.zip`. `build_database.py` loads a fresh database with foreign keys enabled, verifies two appearances and one winner per match and replaces its output only after validation succeeds. To rebuild manually, unzip the archive into a directory and run `python build_database.py path/to/extracted-directory`. To reproduce the weight lookup from the original downloaded sources, run `python prepare_weights.py path/to/raw-data`.

| Relation | One row represents | Integrity and use |
| --- | --- | --- |
| grand_slams | One tournament edition | Edition ID identifies date and surface. |
| matches | One match | Match ID identifies the edition, round and score. |
| players | One player | Player ID identifies the profile across tournaments. |
| match_players | One player in one match | Composite primary key prevents duplicate appearances. Foreign keys enforce membership. Ranking and age describe that appearance. |

The model targets third normal form by storing edition and player attributes once. The many-to-many relationship between players and matches becomes a separate relation. A self-join on match ID retrieves the opposing rank. A dense-rank window over a player's tournament dates and edition IDs counts earlier editions played in the dataset, even when a later filter hides those editions. The app displays the query under **Database schema and example SQL**.

The [individual database comparison](database-selection.xlsx) records the alternatives considered. PostgreSQL suits repeated joins, integrity checks and shared access. SQL Server could implement the same model but would change the tooling. MongoDB could embed the two competitors in each match but would duplicate profiles or need lookups. Amazon RDS could host PostgreSQL with different provisioning overhead. BigQuery suits much larger analytical scans. At this scale SQLite also supports the joins and window functions, and makes the instructor's copy portable. Supabase remains the shared hosted option.

## What the results show

The dataset contains **25 editions, 3,175 matches and 6,350 appearances**. Wimbledon was cancelled in 2020, and the 2026 data ends after Roland Garros. Win percentage is wins divided by appearances with a known characteristic. Ranking-stratified comparisons also require two known, unequal positive ranks.

- At Wimbledon, higher-ranked players aged 20–22 won 80/102 appearances (78.4%), compared with 112/157 (71.3%) for ages 26–28. Among lower-ranked players the ordering reversed: 23/81 (28.4%) versus 60/185 (32.4%).
- The 195–199 cm group had a higher Wimbledon win rate than the 185–189 cm group in both strata: 77/106 versus 148/210 when higher-ranked and 21/59 versus 55/172 when lower-ranked.
- Wimbledon left-handers and right-handers had similar rates within each stratum: 51/74 versus 388/561 when higher-ranked, and 32/102 versus 163/531 when lower-ranked.

Relative ranking separates favorites and underdogs but does not adjust for the size of the ranking gap. Repeat appearances, historical profile measurements and small groups limit interpretation. Wimbledon is the only grass Slam in this sample. The app therefore cannot isolate a grass effect from a Wimbledon effect.

## How the replay uses the research

The simulator reconstructs the actual bracket from recorded round connections. It holds the chosen edition out of its tournament or surface reference group. For each match, both players start at 50%. Each of four factors contributes one eighth of the difference between their historical group win rates. Missing or equal group rates contribute zero adjustment. Every match draws a winner from those odds, so upsets are possible. One replay supplies the visible bracket and 500 replays supply estimated title frequencies. Equal weighting is an explicit design choice. These retrospective odds may use later editions and are not calibrated forecasts. No set scores are generated.
