import os
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

import pandas as pd
import psycopg
import streamlit as st
from dotenv import load_dotenv

from build_database import TABLES, build

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
HOSTED = bool(os.getenv("DB_HOST"))


@st.cache_resource
def portable_database():
    workspace = tempfile.TemporaryDirectory(prefix="slamiq-")
    folder = Path(workspace.name)
    with zipfile.ZipFile(ROOT / "match_data.zip") as archive:
        for table, (initial, _) in TABLES.items():
            for name in (initial + ".csv", "supabase_import/" + table + "_new.csv"):
                path = folder / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(archive.read(name))
    build(folder, folder / "tennis.sqlite")
    return workspace


def run_query(query, parameters=None):
    if HOSTED:
        with psycopg.connect(
            host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"), dbname=os.getenv("DB_NAME"),
            user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"), sslmode="require",
            connect_timeout=8,
        ) as connection:
            with connection.execute(query, parameters) as cursor:
                return pd.DataFrame(cursor.fetchall(), columns=[c.name for c in cursor.description])
    db = Path(portable_database().name) / "tennis.sqlite"
    sql = query.replace("final_project.", "").replace("%s", "?").replace(
        "EXTRACT(YEAR FROM g.start_date)", "CAST(strftime('%Y', g.start_date) AS INTEGER)"
    )
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as connection:
        return pd.read_sql_query(sql, connection, params=parameters)
