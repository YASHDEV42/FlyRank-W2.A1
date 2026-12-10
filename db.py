# db.py - the storage layer: every SQL query of the Task API lives here
import os
import sqlite3

# tasks.db sits next to this file (override with the TASKS_DB environment variable)
DB_PATH = os.environ.get("TASKS_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tasks.db"))

EXAMPLE_TASKS = [
    ("Learn FastAPI", False),
    ("Write the README", False),
    ("Buy milk", True),
]


def connect():
    # Opening a SQLite file that doesn't exist yet creates it
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["title"]
    return conn


def seed(conn):
    # Insert the 3 example tasks (done is stored as 0 / 1)
    conn.executemany(
        "INSERT INTO tasks (title, done) VALUES (?, ?)",
        [(title, int(done)) for title, done in EXAMPLE_TASKS],
    )


def init_db():
    # Create the table if it is missing, and seed it only when it is empty
    with connect() as conn:  # "with" = one transaction: all-or-nothing, then commit
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id    INTEGER PRIMARY KEY,
                title TEXT    NOT NULL,
                done  INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1))
            )
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        if count == 0:
            seed(conn)
    conn.close()
