import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

with psycopg.connect(
    host=os.getenv("DB_HOST"),
    port=os.getenv("DB_PORT"),
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    sslmode="require",
    connect_timeout=10
) as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM final_project.matches;")
        result = cur.fetchone()

        print("Successfully connected to Supabase!")
        print("Total matches:", result[0])