# Task API

A small to-do **CRUD REST API** built with FastAPI for the **FlyRank Internship – Backend Track**.
You can create, read, update and delete tasks (`{ "id", "title", "done" }`) over HTTP.

- **W2 A1:** built the API with tasks kept in a Python list in memory.
- **W3 A2:** moved the tasks into a **SQLite** file (`tasks.db`), so they survived a server restart.
- **W3 A3 (this version):** the tasks live in **PostgreSQL**, running in Docker. The API and the database start together with one command. The endpoints, request bodies, responses and status codes did not change.

## Run it (one command)

Requires Docker.

```bash
cp .env.example .env      # then set POSTGRES_PASSWORD
docker compose up --build
```

The API runs at <http://localhost:8000> (Swagger UI at <http://localhost:8000/docs>). There is no manual database setup: on first start the app creates the `tasks` table and seeds 3 example tasks, only if the table is empty.

Stop everything with `docker compose down`. Your tasks are kept (see [Persistence](#persistence)).

### Running the app outside Docker (optional)

Start only the database in a container, then run the app with uvicorn:

```bash
docker run --name taskdb -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=tasks \
  -p 5432:5432 -v taskdata:/var/lib/postgresql/data -d postgres:17

python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open a SQL prompt inside the database: `docker exec -it taskdb psql -U postgres -d tasks`

## Configuration

| Variable            | Used by        | Purpose                                                                                                         |
| ------------------- | -------------- | --------------------------------------------------------------------------------------------------------------- |
| `POSTGRES_PASSWORD` | `compose.yaml` | Password of the Postgres container. Compose also builds the app's connection string from it.                    |
| `DATABASE_URL`      | `db.py`        | Connection string, used only when you run the app outside Docker (`uvicorn main:app`) against `localhost:5432`. |

`.env` is git-ignored, and `.env.example` lists the keys with placeholder values. No credentials are written in the code or in `compose.yaml`.

## How the code is organised

| File             | Job                                                                                   |
| ---------------- | ------------------------------------------------------------------------------------- |
| `main.py`        | The API: routes, validation, error format. Unchanged since A1 apart from comments.    |
| `db.py`          | The storage layer: every SQL query (Postgres via `psycopg`) lives here.               |
| `Dockerfile`     | Builds the app's image: Python base, install requirements, run uvicorn on port 8000.  |
| `compose.yaml`   | Starts two services together: `api` (built from the Dockerfile) and `db` (Postgres). |
| `.env.example`   | The configuration keys to copy into your own `.env`.                                  |
| `smoke_test.sh`  | Calls every endpoint with curl and checks the status codes.                           |

The schema is one table:

```sql
CREATE TABLE IF NOT EXISTS tasks (
    id    SERIAL  PRIMARY KEY,           -- Postgres assigns the id
    title TEXT    NOT NULL,
    done  BOOLEAN NOT NULL DEFAULT FALSE -- a real boolean (SQLite stored 0/1)
);
CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks (done);
```

- **Seed only once:** on startup the app runs `SELECT COUNT(*) FROM tasks` and inserts the 3 examples only when the count is 0, so restarting never duplicates them.
- **Parameterized queries:** every value from the user is passed as a `%s` placeholder, for example `SELECT * FROM tasks WHERE id = %s`. Nothing the user sends is glued into the SQL text, so a title like `Robert'); DROP TABLE tasks;--` is saved as plain text.
- **Transactions:** seeding and `/reset` run inside one transaction, so they either finish completely or not at all.
- **Index:** the index on `done` lets `?done=true|false` jump straight to the matching rows instead of reading the whole table.

### What changed from SQLite to Postgres

Only `db.py` changed. The differences:

- Placeholders are `%s` (psycopg) instead of `?` (sqlite3).
- `done` is a real `BOOLEAN`, so there is no more converting between `0/1` and `false/true`.
- New rows come back with `INSERT ... RETURNING *` instead of `cursor.lastrowid`.
- Search uses `ILIKE`, because `LIKE` is case-sensitive in Postgres (it wasn't in SQLite), and `?search=MILK` must still find "Buy milk".
- `/reset` uses `TRUNCATE tasks RESTART IDENTITY`: in Postgres a plain `DELETE` keeps the id counter going, so the re-seeded tasks would no longer be ids 1–3.

## Endpoints

| Method | Path                      | Description                                | SQL behind it                                                    | Success | Errors   |
| ------ | ------------------------- | ------------------------------------------ | ---------------------------------------------------------------- | ------- | -------- |
| GET    | `/`                       | API info                                   | –                                                                | 200     | –        |
| GET    | `/health`                 | Health check                               | –                                                                | 200     | –        |
| GET    | `/tasks`                  | List all tasks                             | `SELECT * FROM tasks ORDER BY id`                                | 200     | –        |
| GET    | `/tasks?done=true\|false` | Only done / only open tasks                | `... WHERE done = %s`                                            | 200     | 400      |
| GET    | `/tasks?search=milk`      | Title contains the word (case-insensitive) | `... WHERE title ILIKE %s`                                       | 200     | –        |
| GET    | `/tasks/{id}`             | Get one task                               | `SELECT * FROM tasks WHERE id = %s`                              | 200     | 400, 404 |
| POST   | `/tasks`                  | Create a task from `{"title": "..."}`      | `INSERT INTO tasks (title, done) VALUES (%s, %s) RETURNING *`    | 201     | 400      |
| PUT    | `/tasks/{id}`             | Update `title` and/or `done`               | `UPDATE tasks SET title = %s, done = %s WHERE id = %s RETURNING *` | 200   | 400, 404 |
| DELETE | `/tasks/{id}`             | Delete a task (empty body)                 | `DELETE FROM tasks WHERE id = %s`                                | 204     | 400, 404 |
| GET    | `/stats`                  | `{"total", "done", "open"}`                | `SELECT COUNT(*), COUNT(*) FILTER (WHERE done) FROM tasks`       | 200     | –        |
| POST   | `/reset`                  | Restore the 3 example tasks                | `TRUNCATE tasks RESTART IDENTITY` + seed, one transaction        | 200     | –        |

Every error is JSON in the form `{ "error": "<message>" }`. Validation problems (missing or empty title, wrong types, empty body) return **400**, not FastAPI's default 422.

```
$ curl -i http://localhost:8000/tasks/999
HTTP/1.1 404 Not Found
date: Thu, 17 Dec 2026 12:29:38 GMT
server: uvicorn
content-length: 30
content-type: application/json

{"error":"Task 999 not found"}
```

## Proof the API didn't change

`smoke_test.sh` sends the same requests I used in A1 and checks each status code (200, 201, 204, 400, 404):

```bash
docker compose up -d      # or: uvicorn main:app
bash smoke_test.sh        # 16 passed, 0 failed
```

The same unchanged script passes against all three versions: the in-memory list, the SQLite file and Postgres in Docker. A client can't tell where the data is kept, only that the API keeps its promise. That is why storage is "just an implementation detail".

## Persistence

Postgres keeps its data in the named volume `taskdata`, which lives outside the container:

1. `POST /tasks` with `{"title": "Survive restart"}` → 201.
2. `docker compose down` (both containers are removed) and `docker compose up -d`.
3. `GET /tasks` → "Survive restart" is still there.

`docker compose down -v` deletes the volume as well, and the next start begins again with the 3 example tasks.

The `tasks` table inside the Postgres container:

![Tasks table in Postgres](docs/postgres.png)

## Notes

- Inside the compose network the app reaches the database at host `db` (the service name), not `localhost`.
- `compose.yaml` uses a `pg_isready` healthcheck with `depends_on: condition: service_healthy`, so the app only starts once Postgres accepts connections. Plain `depends_on` only waits for the container to start, and the app connects to the database as soon as it boots.
- The image is pinned to `postgres:17`: from Postgres 18 the official image expects the volume at `/var/lib/postgresql` and refuses to start with a mount at `/var/lib/postgresql/data`.
- `.dockerignore` keeps `venv/`, `.env` and `.git/` out of the app image.
