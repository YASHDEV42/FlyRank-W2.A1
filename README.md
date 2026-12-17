# Task API

A small to-do **CRUD REST API** built with FastAPI for the **FlyRank Internship – Backend Track**.
You can create, read, update and delete tasks (`{ "id", "title", "done" }`) over HTTP.

- **W2 A1:** built the API with tasks kept in a Python list in memory.
- **W3 A2 (this version):** the tasks are now stored in a **SQLite** database (`tasks.db`), so they survive a server restart. The endpoints, request bodies, responses and status codes did not change.

## Install and run

Requires Python 3.10+.

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

The server runs at <http://localhost:8000>. There is no database setup step: on first start the app creates `tasks.db`, the `tasks` table and the 3 example tasks by itself.

## Why SQLite?

- **One file, zero setup.** SQLite is not a separate server. The whole database is the file `tasks.db`, and Python's built-in `sqlite3` module talks to it, so nothing extra has to be installed.
- **Data survives restarts.** The tasks are written to disk instead of living in RAM.
- **Right size for this project.** One small app with one writer is exactly what SQLite is good at. A bigger app with many servers writing at once would move to something like PostgreSQL, and the endpoints would still not change.

## Where the database lives

- `tasks.db` is created next to `main.py` the first time the app starts (set the `TASKS_DB` environment variable to use another path).
- It is listed in `.gitignore`, so it is never committed and every fresh clone starts with the 3 example tasks.
- To start over, stop the server, delete `tasks.db` and start the server again (or call `POST /reset`).

## How the code is organised

| File            | Job                                                                  |
| --------------- | -------------------------------------------------------------------- |
| `main.py`       | The API: routes, validation, error format. Almost unchanged from A1. |
| `db.py`         | The storage layer: every SQL query lives here.                       |
| `smoke_test.sh` | Calls every endpoint with curl and checks the status codes.          |

The schema is one table:

```sql
CREATE TABLE IF NOT EXISTS tasks (
    id    INTEGER PRIMARY KEY,      -- SQLite assigns the id
    title TEXT    NOT NULL,
    done  INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1))   -- false/true stored as 0/1
);
CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks (done);
```

- **Seed only once:** on startup the app runs `SELECT COUNT(*) FROM tasks` and inserts the 3 examples only when the count is 0, so restarting never duplicates them.
- **Parameterized queries:** every value from the user is passed as a `?` placeholder, for example `SELECT * FROM tasks WHERE id = ?`. Nothing the user sends is glued into the SQL text, so a title like `Robert'); DROP TABLE tasks;--` is saved as plain text.
- **Transactions:** seeding and `/reset` run inside one transaction, so they either finish completely or not at all. A crash halfway can't leave the table with only some of the example tasks.
- **Index:** the index on `done` lets `?done=true|false` jump straight to the matching rows instead of reading the whole table. With 3 tasks you won't notice it; with a million rows you would.

## Endpoints

| Method | Path                      | Description                                | SQL behind it                                       | Success | Errors   |
| ------ | ------------------------- | ------------------------------------------ | --------------------------------------------------- | ------- | -------- |
| GET    | `/`                       | API info                                   | –                                                   | 200     | –        |
| GET    | `/health`                 | Health check                               | –                                                   | 200     | –        |
| GET    | `/tasks`                  | List all tasks                             | `SELECT * FROM tasks ORDER BY id`                   | 200     | –        |
| GET    | `/tasks?done=true\|false` | Only done / only open tasks                | `... WHERE done = ?`                                | 200     | 400      |
| GET    | `/tasks?search=milk`      | Title contains the word (case-insensitive) | `... WHERE title LIKE ?`                            | 200     | –        |
| GET    | `/tasks/{id}`             | Get one task                               | `SELECT * FROM tasks WHERE id = ?`                  | 200     | 400, 404 |
| POST   | `/tasks`                  | Create a task from `{"title": "..."}`      | `INSERT INTO tasks (title, done) VALUES (?, ?)`     | 201     | 400      |
| PUT    | `/tasks/{id}`             | Update `title` and/or `done`               | `UPDATE tasks SET title = ?, done = ? WHERE id = ?` | 200     | 400, 404 |
| DELETE | `/tasks/{id}`             | Delete a task (empty body)                 | `DELETE FROM tasks WHERE id = ?`                    | 204     | 400, 404 |
| GET    | `/stats`                  | `{"total", "done", "open"}`                | `SELECT COUNT(*), SUM(done) FROM tasks`             | 200     | –        |
| POST   | `/reset`                  | Restore the 3 example tasks                | `DELETE FROM tasks` + seed, one transaction         | 200     | –        |

Every error is JSON in the form `{ "error": "<message>" }`, for example `{"error": "Task 99 not found"}`.
Validation problems (missing or empty title, wrong types, empty body) return **400**, not FastAPI's default 422.

## Proof the API didn't change

`smoke_test.sh` sends the same requests I used in A1 and checks each status code (200, 201, 204, 400, 404):

```bash
uvicorn main:app          # in one terminal
bash smoke_test.sh        # in another
```

The same requests pass against the in-memory version and the SQLite version. That is the proof that storage is "just an implementation detail": a client can't tell where the data is kept, only that the API keeps its promise.

## Persistence check

1. `POST /tasks` with `{"title": "Survive a restart"}` → 201, id 4.
2. Stop the server (Ctrl+C) and start it again.
3. `GET /tasks` → task 4 is still there, and there are still exactly 3 example tasks (the seed did not run again).

In A1 the same steps lost task 4, because the list lived only in RAM.

## The database file

`tasks.db` opened in DBeaver (a free database viewer, works like DB Browser for SQLite). The `tasks` table holds the 3 seeded tasks plus "Survive a restart", which I created through the API and which was still there after restarting the server.

![tasks.db open in DBeaver](docs/db-browser.png)

## Exploring SQLite by hand (Stage 4)

I opened `tasks.db` in a SQL editor and ran these queries directly:

```sql
SELECT * FROM tasks;                  -- 4 rows: the 3 examples + "Read SQLBolt"
SELECT * FROM tasks WHERE done = 1;   -- 1 row: (3, 'Buy milk', 1)
SELECT COUNT(*) FROM tasks;           -- 4
UPDATE tasks SET done = 1;            -- 4 rows changed
DELETE FROM tasks WHERE done = 1;     -- 4 rows deleted
```

`SELECT * FROM tasks WHERE done = 1;` returned only "Buy milk", the one task already marked as done.
After the `DELETE`, `GET /tasks` returned `[]` straight away, without restarting the server, because the API and the SQL tool read the same file. There is no syncing: `tasks.db` is the one source of truth.

## Swagger UI

Interactive docs are built in at <http://localhost:8000/docs>. Use "Try it out" to call any endpoint from the browser.

## Database (W3 A3: Postgres in Docker)

Start Postgres in a container (data kept in the `taskdata` volume):

```bash
docker run --name taskdb -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=tasks \
  -p 5432:5432 -v taskdata:/var/lib/postgresql/data -d postgres:17
```

Open a SQL prompt inside it: `docker exec -it taskdb psql -U postgres -d tasks`

> Pinned to `postgres:17`: from Postgres 18 the official image expects the volume at
> `/var/lib/postgresql` and refuses to start with a mount at `/var/lib/postgresql/data`.
