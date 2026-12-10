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
        # Index on "done": lets ?done=true|false find matching rows without scanning the whole table
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks (done)")
        count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        if count == 0:
            seed(conn)
    conn.close()


def to_dict(row):
    # A database row -> the JSON shape the API returns (0/1 becomes false/true)
    return {"id": row["id"], "title": row["title"], "done": bool(row["done"])}


def list_tasks(done=None, search=None):
    # Build one SELECT; every user value goes in as a ? parameter, never glued into the SQL
    sql = "SELECT * FROM tasks"
    conditions, params = [], []
    if done is not None:
        conditions.append("done = ?")
        params.append(int(done))
    if search:
        # LIKE is case-insensitive for ASCII; escape % and _ so they match literally
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append("title LIKE ? ESCAPE '\\'")
        params.append(f"%{escaped}%")
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY id"
    with connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [to_dict(r) for r in rows]


def get_task(task_id):
    # One task as a dict, or None if no row has this id
    with connect() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    conn.close()
    return to_dict(row) if row else None


def create_task(title):
    # INSERT a new task; the database hands out the id
    with connect() as conn:
        cursor = conn.execute("INSERT INTO tasks (title, done) VALUES (?, ?)", (title, 0))
        new_id = cursor.lastrowid
    conn.close()
    return get_task(new_id)


def update_task(task_id, changes):
    # Merge the sent fields into the current task, then UPDATE the row; None if no such id
    task = get_task(task_id)
    if task is None:
        return None
    task.update(changes)
    with connect() as conn:
        conn.execute(
            "UPDATE tasks SET title = ?, done = ? WHERE id = ?",
            (task["title"], int(task["done"]), task_id),
        )
    conn.close()
    return get_task(task_id)


def delete_task(task_id):
    # DELETE the row; True if a row was removed, False if the id didn't exist
    with connect() as conn:
        deleted = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,)).rowcount
    conn.close()
    return deleted > 0


def stats():
    # Counting happens in SQL, not in a Python loop
    with connect() as conn:
        total, done = conn.execute("SELECT COUNT(*), COALESCE(SUM(done), 0) FROM tasks").fetchone()
    conn.close()
    return {"total": total, "done": done, "open": total - done}


def reset():
    # Delete everything and re-seed in ONE transaction, so it can't half-finish
    with connect() as conn:
        conn.execute("DELETE FROM tasks")
        seed(conn)
    conn.close()
    return list_tasks()
