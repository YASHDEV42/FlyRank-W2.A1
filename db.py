# db.py - the storage layer: every SQL query of the Task API lives here (now on PostgreSQL)
import os

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

# Read DATABASE_URL from .env (a real environment variable, e.g. from docker compose, wins)
load_dotenv()
DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set - copy .env.example to .env")

EXAMPLE_TASKS = [
    ("Learn FastAPI", False),
    ("Write the README", False),
    ("Buy milk", True),
]


def connect():
    # row_factory=dict_row: rows come back as dicts, e.g. {"id": 1, "title": "...", "done": False}
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def seed(conn):
    # Insert the 3 example tasks (Postgres has a real BOOLEAN, so True/False go in as-is)
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO tasks (title, done) VALUES (%s, %s)", EXAMPLE_TASKS)


def init_db():
    # Create the table if it is missing, and seed it only when it is empty
    with connect() as conn:  # "with" = one transaction: commit at the end (rollback on error), then close
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id    SERIAL  PRIMARY KEY,
                title TEXT    NOT NULL,
                done  BOOLEAN NOT NULL DEFAULT FALSE
            )
            """
        )
        # Index on "done": lets ?done=true|false find matching rows without scanning the whole table
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks (done)")
        count = conn.execute("SELECT COUNT(*) AS n FROM tasks").fetchone()["n"]
        if count == 0:
            seed(conn)


def list_tasks(done=None, search=None):
    # Build one SELECT; every user value goes in as a %s parameter, never glued into the SQL
    sql = "SELECT * FROM tasks"
    conditions, params = [], []
    if done is not None:
        conditions.append("done = %s")
        params.append(done)
    if search:
        # ILIKE = case-insensitive LIKE (Postgres LIKE is case-sensitive); escape % and _ so they match literally
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append("title ILIKE %s ESCAPE '\\'")
        params.append(f"%{escaped}%")
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY id"
    with connect() as conn:
        return conn.execute(sql, params).fetchall()


def get_task(task_id):
    # One task as a dict, or None if no row has this id
    with connect() as conn:
        return conn.execute("SELECT * FROM tasks WHERE id = %s", (task_id,)).fetchone()


def create_task(title):
    # INSERT a new task; RETURNING * hands back the new row, id included
    with connect() as conn:
        return conn.execute(
            "INSERT INTO tasks (title, done) VALUES (%s, %s) RETURNING *", (title, False)
        ).fetchone()


def update_task(task_id, changes):
    # Merge the sent fields into the current task, then UPDATE the row; None if no such id
    task = get_task(task_id)
    if task is None:
        return None
    task.update(changes)
    with connect() as conn:
        return conn.execute(
            "UPDATE tasks SET title = %s, done = %s WHERE id = %s RETURNING *",
            (task["title"], task["done"], task_id),
        ).fetchone()


def delete_task(task_id):
    # DELETE the row; True if a row was removed, False if the id didn't exist
    with connect() as conn:
        return conn.execute("DELETE FROM tasks WHERE id = %s", (task_id,)).rowcount > 0


def stats():
    # Counting happens in SQL, not in a Python loop
    with connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE done) AS done FROM tasks"
        ).fetchone()
    return {"total": row["total"], "done": row["done"], "open": row["total"] - row["done"]}


def reset():
    # Delete everything and re-seed in ONE transaction, so it can't half-finish.
    # RESTART IDENTITY sets the id counter back to 1 (a plain DELETE would keep counting up)
    with connect() as conn:
        conn.execute("TRUNCATE tasks RESTART IDENTITY")
        seed(conn)
    return list_tasks()
