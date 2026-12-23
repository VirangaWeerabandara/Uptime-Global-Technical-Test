# Task Management API

[![CI](https://github.com/VirangaWeerabandara/Uptime-Global-Technical-Test/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/VirangaWeerabandara/Uptime-Global-Technical-Test/actions/workflows/ci.yml)

A REST API for managing users and tasks, and assigning tasks to users. Built with FastAPI, PostgreSQL, SQLAlchemy 2.0 and Alembic.

**Contents:** [Quick start](#quick-start) · [Environment variables](#environment-variables) · [Endpoints](#endpoints) · [Example requests](#example-requests) · [Data model](#data-model) · [Migrations](#migrations) · [Tests](#tests) · [Continuous integration](#continuous-integration) · [Design decisions](#design-decisions) · [Assumptions](#assumptions) · [Future improvements](#future-improvements) · [Project structure](#project-structure)

## Quick start

There are two ways to run the API. Both serve it at http://127.0.0.1:8000, with interactive docs at http://127.0.0.1:8000/docs. Run every command from the project root; the commands are for macOS and Linux.

Both start by creating your `.env` file from the example:

```bash
cp .env.example .env   # local development values; change the password if you like
```

### Option 1: everything in Docker Compose

Needs only Docker with Docker Compose. One command builds the API image, starts PostgreSQL, applies the migrations and starts the API:

```bash
docker compose up --build
```

Add `-d --wait` to run it in the background and return once the API is healthy. Other useful commands:

```bash
docker compose logs -f api   # follow the API logs
docker compose down          # stop everything; data is kept
docker compose down -v       # stop everything and delete the database
```

Compose runs three services, in order:

1. `db`: PostgreSQL 18. Compose waits until its health check passes.
2. `migrate`: runs `alembic upgrade head` once, then exits.
3. `api`: starts only after `migrate` succeeds, and has its own health check on `/health`.

Code changes need a rebuild: run `docker compose up --build` again. For live reload while developing, use Option 2.

### Option 2: run the API with Python

Needs Python 3.13 (see `.python-version`) and Docker Compose for the database only. Use this to develop, run the tests and get live reload:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
docker compose up -d --wait db   # starts only PostgreSQL and waits until it is healthy
alembic upgrade head             # applies database migrations
uvicorn app.main:app --reload    # starts the API
```

Naming the `db` service starts only PostgreSQL. A plain `docker compose up` would also start the API container on port 8000, which would clash with `uvicorn`. If it is running, stop it with `docker compose stop api`.

`requirements.txt` holds the runtime dependencies, which are all the Docker image installs. `requirements-dev.txt` adds the test and lint tools. Both pin exact versions of the packages they list.

### Database

In both options, `docker-compose.yml` runs one PostgreSQL 18 container with two databases:

- `taskdb` (`POSTGRES_DB`) for the running app
- `taskdb_test` (`<POSTGRES_DB>_test`) for the test suite, created by [`docker/postgres/init/01-create-test-database.sh`](docker/postgres/init/01-create-test-database.sh)

The container is published on host port 5433, so it does not clash with a PostgreSQL server already installed on 5432.

### Troubleshooting

- **`ports are not available` when starting Docker Compose:** another program is using port 5433 or 8000.
  - For 5433, set `POSTGRES_PORT` in `.env` to a free port, and change the port in `DATABASE_URL` and `TEST_DATABASE_URL` to match.
  - For 8000, set `API_PORT` in `.env`. That changes only the API container's host port; with `uvicorn`, use `--port` instead.
- **The API container exits, or `migrate` fails:** run `docker compose logs migrate api` to see why.
- **`database "taskdb_test" does not exist` when running tests:** the init script runs only when the data volume is first created, so an older volume may not have the test database. Recreate the volume (this deletes all local data):

  ```bash
  docker compose down -v
  docker compose up -d --wait db
  alembic upgrade head
  ```

## Environment variables

Settings are read from environment variables, or from a `.env` file in the project root. See [`.env.example`](.env.example).

| Variable            | Required   | Used by        | Description                                                                 |
| ------------------- | ---------- | -------------- | --------------------------------------------------------------------------- |
| `APP_NAME`          | No         | App            | Title shown in the OpenAPI docs. Default `Task Management API`.             |
| `DATABASE_URL`      | Yes        | App, Alembic   | SQLAlchemy URL, e.g. `postgresql+psycopg://user:password@localhost:5433/taskdb`. Held as a secret, so the password never appears in logs or error output. Used when running with Python. In Docker Compose, the `api` and `migrate` services build their own from the `POSTGRES_*` values, pointing at `db:5432`. |
| `TEST_DATABASE_URL` | For tests  | Test suite     | Test database URL. Its database name must end in `_test`, because tests delete data in it. |
| `POSTGRES_USER`     | For Docker | Docker Compose | Database user created in the container.                                     |
| `POSTGRES_PASSWORD` | For Docker | Docker Compose | Password for that user. Local development only. It goes into a URL, so avoid `@`, `:`, `/` and `#`. |
| `POSTGRES_DB`       | For Docker | Docker Compose | Main database name. The test database is this name plus `_test`.            |
| `POSTGRES_PORT`     | No         | Docker Compose | Host port for PostgreSQL. Default `5433`.                                   |
| `API_PORT`          | No         | Docker Compose | Host port for the API container. Default `8000`.                            |

The app fails to start if `DATABASE_URL` is missing, rather than guessing a database.

## Endpoints

All request and response bodies are JSON. Resource endpoints are under `/api/v1`; `/health` is not.

| Method | Path                          | Description                          | Success |
| ------ | ----------------------------- | ------------------------------------ | ------- |
| GET    | `/health`                     | Liveness check                       | 200     |
| POST   | `/api/v1/users`               | Create a user                        | 201     |
| GET    | `/api/v1/users`               | List users (`limit`, `offset`)       | 200     |
| GET    | `/api/v1/users/{id}`          | Get one user                         | 200     |
| PATCH  | `/api/v1/users/{id}`          | Update the fields sent               | 200     |
| DELETE | `/api/v1/users/{id}`          | Delete a user                        | 204     |
| POST   | `/api/v1/tasks`               | Create a task                        | 201     |
| GET    | `/api/v1/tasks`               | List tasks, with filters             | 200     |
| GET    | `/api/v1/tasks/{id}`          | Get one task                         | 200     |
| PATCH  | `/api/v1/tasks/{id}`          | Update the fields sent               | 200     |
| DELETE | `/api/v1/tasks/{id}`          | Delete a task                        | 204     |
| PUT    | `/api/v1/tasks/{id}/assignee` | Assign or unassign a task            | 200     |

`/health` returns `{"status": "ok"}` and reports only that the process is up. It does not check the database.

### Users

A user has `id`, `name`, `email` and `created_at`.

- `name` is required on create. Surrounding whitespace is trimmed, and the result must be 1 to 100 characters.
- `email` is required on create and must be a valid address of at most 254 characters. It is stored in lowercase.
- Emails are unique regardless of letter case. A duplicate returns `409`, including when two requests race, because the database's unique constraint decides.
- `id` and `created_at` are set by the server. Sending them, or any other unknown field, returns `422`.
- `PATCH` changes only the fields in the body; `{}` changes nothing. `null` is rejected for `name` and `email`.
- `DELETE` keeps the user's tasks and unassigns them (`assigned_user_id` becomes `null`). The database does this through `ON DELETE SET NULL`, in the same statement as the delete.

### Tasks

A task has `id`, `title`, `description`, `status`, `priority`, `assigned_user_id`, `due_date`, `created_at` and `updated_at`.

| Field              | On create                                            | On `PATCH`                             |
| ------------------ | ---------------------------------------------------- | -------------------------------------- |
| `title`            | Required. Trimmed, 1 to 200 characters.              | Same rules. `null` is rejected.        |
| `description`      | Optional, up to 5000 characters.                     | `null` clears it.                      |
| `status`           | `PENDING` (default), `IN_PROGRESS` or `COMPLETED`.   | `null` is rejected.                    |
| `priority`         | `LOW`, `MEDIUM` (default) or `HIGH`.                 | `null` is rejected.                    |
| `assigned_user_id` | Optional. Must be an existing user's ID.             | `null` unassigns.                      |
| `due_date`         | Optional `YYYY-MM-DD` string, today or later in UTC. | Same rule when sent. `null` clears it. |

- Enum values are case-sensitive: `"pending"` returns `422`.
- An unknown `assigned_user_id` returns `404` (`{"detail": "User 999 not found"}`) and nothing is written. The database's foreign key decides, so a user deleted at the same moment cannot slip through.
- `assigned_user_id` must be a JSON integer. `true` or `"1"` returns `422`, rather than being read as user 1.
- `due_date` must be a string. A number returns `422`, rather than being read as a Unix timestamp.
- The past-date check only runs on a `due_date` that is sent, so an overdue task can still be edited, for example to mark it `COMPLETED`.
- `PATCH` changes only the fields in the body. `{}`, or a body that only repeats the current values, changes nothing, including `updated_at`.
- `updated_at` is maintained by a database trigger, so it changes whenever a value changes, including when deleting a user unassigns their tasks.
- `id`, `created_at` and `updated_at` are set by the server. Sending them, or any other unknown field, returns `422`.

### Assigning a task

`PUT /api/v1/tasks/{id}/assignee` with `{"user_id": 1}` sets the assignee and returns the updated task. `{"user_id": null}` unassigns.

- `user_id` is required: `{}` returns `422`. It must be a JSON integer, the same rule as `assigned_user_id`.
- A missing task returns `404` (`Task 999 not found`). A missing user returns `404` (`User 999 not found`) and leaves the task unchanged.
- It uses the same user check as `assigned_user_id` in create and `PATCH`, so the two ways of assigning behave identically.
- It works on overdue tasks, because it does not touch `due_date`.

### Filtering tasks

`GET /api/v1/tasks` accepts these optional query parameters. Filters combine with AND, apply before `limit` and `offset`, and results stay ordered by `id`.

| Parameter          | Values                                  |
| ------------------ | --------------------------------------- |
| `status`           | `PENDING`, `IN_PROGRESS` or `COMPLETED` |
| `priority`         | `LOW`, `MEDIUM` or `HIGH`               |
| `assigned_user_id` | A user ID from 1 to 2147483647          |

- Values are case-sensitive: `status=pending` returns `422`, as does any value not listed.
- A filter that matches nothing returns `200` with `[]`. That includes an `assigned_user_id` that does not exist: it is a search, not a lookup.
- An unrecognised query parameter returns `422`, for example `?stauts=PENDING`. Ignoring it, FastAPI's default, would silently return every task.

### Pagination

List endpoints return a JSON array, ordered by `id` so pages are stable. Both reject query parameters they do not recognise with `422`.

| Parameter | Default | Allowed   |
| --------- | ------- | --------- |
| `limit`   | 20      | 1 to 100  |
| `offset`  | 0       | 0 or more |

### Errors

| Status | When                                                                     | Body                                                                     |
| ------ | ------------------------------------------------------------------------ | ------------------------------------------------------------------------ |
| 404    | The user or task does not exist, including an unknown `assigned_user_id` | `{"detail": "User 999 not found"}` or `{"detail": "Task 999 not found"}` |
| 409    | The email is already used by another user                                | `{"detail": "A user with this email already exists"}`                    |
| 422    | Invalid body, unknown field, invalid or unknown query parameter, invalid ID | FastAPI's validation format: `{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}` |
| 500    | An unexpected server error                                               | `{"detail": "Internal server error"}`, with no internal details. The server log still records the full traceback. |

IDs in the path must be integers from 1 to 2147483647, the range of the database's `integer` column.

A request that races with another request deleting the same user or task gets `404`, never a server error. If the row is deleted after a `PATCH` or assignment has read it, the update matches no row and the API reports the row as not found. `DELETE` is a single statement, so of two simultaneous deletes, one gets `204` and the other `404`.

The interactive docs at `/docs` list every status code each endpoint can return, including `404` and `409` with their `{"detail": "..."}` body.

## Example requests

A walkthrough against a freshly migrated, empty database, so the IDs below match. The responses are real output, formatted for reading; your timestamps will differ.

Create two users. The second create of Ada uses different letter case and is still a duplicate:

```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/users \
  -H 'Content-Type: application/json' \
  -d '{"name": "Ada Lovelace", "email": "ada@example.com"}'
# 201 {"id": 1, "name": "Ada Lovelace", "email": "ada@example.com", "created_at": "2026-12-22T12:54:18.692103Z"}

curl -i -X POST http://127.0.0.1:8000/api/v1/users \
  -H 'Content-Type: application/json' \
  -d '{"name": "Grace", "email": "grace@example.com"}'
# 201 {"id": 2, "name": "Grace", "email": "grace@example.com", "created_at": "2026-12-22T12:54:18.706622Z"}

curl -i -X POST http://127.0.0.1:8000/api/v1/users \
  -H 'Content-Type: application/json' \
  -d '{"name": "Ada again", "email": "ADA@Example.com"}'
# 409 {"detail": "A user with this email already exists"}
```

Create a task with only a title, which takes the defaults, and one with every field:

```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H 'Content-Type: application/json' \
  -d '{"title": "Write report"}'
```

```json
201
{
  "id": 1,
  "title": "Write report",
  "description": null,
  "status": "PENDING",
  "priority": "MEDIUM",
  "assigned_user_id": null,
  "due_date": null,
  "created_at": "2026-12-22T12:54:18.728780Z",
  "updated_at": "2026-12-22T12:54:18.728780Z"
}
```

```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H 'Content-Type: application/json' \
  -d '{"title": "Ship v1", "description": "First public release", "status": "IN_PROGRESS",
       "priority": "HIGH", "assigned_user_id": 1, "due_date": "2030-01-31"}'
# 201 {"id": 2, "title": "Ship v1", ..., "assigned_user_id": 1, "due_date": "2030-01-31", ...}
```

Rejected creates: a past due date, and a user that does not exist:

```bash
curl -i -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H 'Content-Type: application/json' \
  -d '{"title": "Too late", "due_date": "2000-01-01"}'
# 422 {"detail": [{"type": "value_error", "loc": ["body", "due_date"],
#                  "msg": "Value error, must be today or later (UTC)", "input": "2000-01-01", "ctx": {"error": {}}}]}

curl -i -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H 'Content-Type: application/json' \
  -d '{"title": "Orphan", "assigned_user_id": 99}'
# 404 {"detail": "User 99 not found"}
```

Assign task 1 to Grace, then update two of its fields. `updated_at` moves forward each time:

```bash
curl -i -X PUT http://127.0.0.1:8000/api/v1/tasks/1/assignee \
  -H 'Content-Type: application/json' \
  -d '{"user_id": 2}'
# 200 {"id": 1, ..., "assigned_user_id": 2, ..., "updated_at": "2026-12-22T12:54:18.768046Z"}

curl -i -X PATCH http://127.0.0.1:8000/api/v1/tasks/1 \
  -H 'Content-Type: application/json' \
  -d '{"status": "IN_PROGRESS", "priority": "HIGH"}'
# 200 {"id": 1, ..., "status": "IN_PROGRESS", "priority": "HIGH", "assigned_user_id": 2, ..., "updated_at": "2026-12-22T12:54:18.783852Z"}
```

Filter and paginate (quote the URL so the shell does not treat `&` as a command separator):

```bash
curl -i 'http://127.0.0.1:8000/api/v1/tasks?status=IN_PROGRESS&priority=HIGH'
# 200 [{"id": 1, "title": "Write report", ...}, {"id": 2, "title": "Ship v1", ...}]

curl -i 'http://127.0.0.1:8000/api/v1/tasks?assigned_user_id=2'
# 200 [{"id": 1, "title": "Write report", ...}]

curl -i 'http://127.0.0.1:8000/api/v1/users?limit=1&offset=1'
# 200 [{"id": 2, "name": "Grace", "email": "grace@example.com", "created_at": "2026-12-22T12:54:18.706622Z"}]
```

Delete Ada. Her task stays, is unassigned, and its `updated_at` moves forward:

```bash
curl -i -X DELETE http://127.0.0.1:8000/api/v1/users/1
# 204, no body

curl -i http://127.0.0.1:8000/api/v1/tasks/2
# 200 {"id": 2, "title": "Ship v1", ..., "assigned_user_id": null, ..., "updated_at": "2026-12-22T12:54:18.821286Z"}
```

Rename a user, then delete a task:

```bash
curl -i -X PATCH http://127.0.0.1:8000/api/v1/users/2 \
  -H 'Content-Type: application/json' \
  -d '{"name": "Grace Hopper"}'
# 200 {"id": 2, "name": "Grace Hopper", "email": "grace@example.com", "created_at": "2026-12-22T12:54:18.706622Z"}

curl -i -X DELETE http://127.0.0.1:8000/api/v1/tasks/1
# 204, no body

curl -i http://127.0.0.1:8000/api/v1/tasks/1
# 404 {"detail": "Task 1 not found"}
```

To start again from an empty database, run `docker compose down -v`. Then, with Option 1, run `docker compose up -d --build --wait`; with Option 2, run `docker compose up -d --wait db` and `alembic upgrade head`.

## Data model

### `users`

| Column       | Type                       | Rules                                                                   |
| ------------ | -------------------------- | ----------------------------------------------------------------------- |
| `id`         | `integer`                  | Primary key, generated by the database (identity column).              |
| `name`       | `varchar(100)`             | Required. Cannot be empty or only spaces (`ck_users_name_not_blank`).   |
| `email`      | `varchar(254)`             | Required. Unique (`uq_users_email`). Must be stored lowercase (`ck_users_email_lowercase`), so uniqueness is case-insensitive. |
| `created_at` | `timestamp with time zone` | Required. Set by the database to `now()` on insert.                    |

### `tasks`

| Column             | Type                       | Rules                                                                   |
| ------------------ | -------------------------- | ----------------------------------------------------------------------- |
| `id`               | `integer`                  | Primary key, generated by the database (identity column).              |
| `title`            | `varchar(200)`             | Required. Cannot be empty or only spaces (`ck_tasks_title_not_blank`).  |
| `description`      | `text`                     | Optional.                                                               |
| `status`           | `task_status` enum         | `PENDING`, `IN_PROGRESS` or `COMPLETED`. Defaults to `PENDING`.         |
| `priority`         | `task_priority` enum       | `LOW`, `MEDIUM` or `HIGH`. Defaults to `MEDIUM`.                        |
| `assigned_user_id` | `integer`                  | Optional. References `users.id` (`fk_tasks_assigned_user_id_users`) with `ON DELETE SET NULL`: deleting a user keeps their tasks and unassigns them. |
| `due_date`         | `date`                     | Optional. A calendar date with no time.                                 |
| `created_at`       | `timestamp with time zone` | Required. Set by the database to `now()` on insert.                    |
| `updated_at`       | `timestamp with time zone` | Required. Set to `now()` on insert. On update, the `tasks_set_updated_at` trigger sets it to `now()` whenever a value actually changes. |

Indexes: `ix_tasks_assigned_user_id` (PostgreSQL does not index foreign keys automatically, and deleting a user must find their tasks; it also serves the `assigned_user_id` filter), plus `ix_tasks_status` and `ix_tasks_priority` for the other filters.

The trigger lives in the database rather than in the ORM, so it covers every write. That includes the rows `ON DELETE SET NULL` changes, which never pass through the application. Its `WHEN (OLD.* IS DISTINCT FROM NEW.*)` condition skips updates that change nothing. It also overrides any `updated_at` a client tries to set.

These rules are enforced by PostgreSQL itself, not only by the application. Constraint names follow the naming convention in [`app/db/base.py`](app/db/base.py).

## Migrations

Migrations live in [`migrations/`](migrations/) and are managed with Alembic. The database URL comes from `DATABASE_URL`, not from `alembic.ini`.

```bash
alembic upgrade head                          # apply all migrations
alembic downgrade -1                          # undo the latest migration
alembic current                               # show the applied revision
alembic check                                 # fail if the models have changes with no migration
alembic revision --autogenerate -m "message"  # create a migration from model changes
```

New migration files are linted and formatted with Ruff automatically. Review every autogenerated migration before committing it, because autogenerate misses some changes:

- A renamed column appears as a drop plus an add, which would lose data.
- PostgreSQL enum types: `drop_table` does not drop them, so downgrades must drop them explicitly (see the tasks migration). Adding a value to an enum is not detected at all and needs a hand-written migration (`ALTER TYPE ... ADD VALUE`). A test compares the database enum values with the Python enums to catch this.
- Functions and triggers are invisible to `alembic check`. The `updated_at` trigger migration is hand-written, and tests check its behaviour and that downgrading removes it.

## Tests

The tests run with Python, as in Option 2. They need PostgreSQL running (`docker compose up -d --wait db`) and `TEST_DATABASE_URL` set. They never use `DATABASE_URL`'s database.

```bash
pytest --cov                 # full run with coverage report; fails below 90%
pytest                       # quick run without coverage
```

The test session applies all migrations to the test database before the first test runs. Tests commit their changes for real, and every table is emptied (`TRUNCATE ... RESTART IDENTITY CASCADE`) after each test that uses the database, so tests are independent and leave no data behind. API tests go through FastAPI's `TestClient` to the real PostgreSQL test database; nothing is mocked.

The migration tests also:

- check that the models and migrations match, like `alembic check`
- downgrade to an empty schema (no tables except `alembic_version`, no enum types, no functions), then upgrade, downgrade and re-upgrade every migration one at a time, all inside a transaction that is rolled back, and check that the trigger exists afterwards

Tests are organised as:

- `tests/api/`: HTTP tests for every endpoint, including requests that lose a race with a delete, a check that the OpenAPI schema lists each endpoint's status codes, and a check that unexpected errors return JSON
- `tests/db/`: tests against the PostgreSQL test database: connection, constraints and enum values, defaults, foreign keys, indexes, triggers, test isolation and migrations
- `tests/unit/`: tests that need no database, including request schema validation

Warnings are treated as errors, so deprecated API usage fails the test run.

### Linting, formatting and type checking

```bash
ruff check .                 # lint
ruff format --check .        # check formatting
ruff format .                # apply formatting
mypy                         # type-check app/ and migrations/ in strict mode
```

mypy reads its settings from `pyproject.toml` and uses the Pydantic plugin. Tests are not type-checked.

## Continuous integration

GitHub Actions runs [`.github/workflows/ci.yml`](.github/workflows/ci.yml) on every push to `dev` and `main`, and on pull requests targeting `dev` or `main`. It has two jobs, which run in parallel. The database credentials in both are throwaway values that exist only inside the job.

**Lint and test** uses the Python version from `.python-version` and a PostgreSQL 18 service container with a health check. Its steps run in this order:

```bash
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
mypy
createdb taskdb_test         # inside the service container
alembic upgrade head
alembic check
pytest --cov
```

**Docker Compose stack** checks that Option 1 works. It builds the image, starts all three services with `docker compose up --detach --build --wait`, then calls `/health` and creates a user through the containerised API. If it fails, it prints the container logs.

Any failing step fails the workflow, including coverage below 90%. When a newer commit is pushed, older runs are cancelled on `dev` and pull requests, but never on `main`. The job token can only read the repository, and each job times out after 10 minutes.

## Design decisions

- **The database is the source of truth for rules that must never be broken.** Unique lowercase emails, non-blank names and titles, valid enum values, the user foreign key and `updated_at` are all enforced by PostgreSQL. The API validates the same rules first to give clear `422` messages, but the constraints still hold for any other writer.
- **Conflicts are detected by the write, not by a check before it.** A duplicate email (`409`) and an unknown assignee (`404`) are recognised from the specific constraint the write violated (`uq_users_email`, `fk_tasks_assigned_user_id_users`). A separate "does it exist?" query would cost an extra round trip and could be invalidated by a concurrent request before the write. Any other integrity error is not hidden and surfaces as a server error. A test sends eight simultaneous requests with the same email and expects exactly one `201`.
- **A row deleted mid-request is a `404`, not a crash.** Updates catch SQLAlchemy's "0 rows matched" error and report the row as not found. Deletes are one `DELETE ... WHERE id = ...` statement instead of a lookup followed by a delete, so the database decides which of two simultaneous deletes wins. The tests make the race deterministic: another transaction deletes the row and commits only once PostgreSQL shows the request waiting for that row's lock.
- **Unknown query parameters are rejected.** List parameters are Pydantic models with `extra="forbid"`, the same rule as request bodies, so a misspelt filter returns `422` rather than unfiltered results.
- **Separate Create, Update and Response schemas that reject unknown fields.** Clients cannot set `id` or timestamps, and a typo in a field name returns `422` instead of being silently ignored.
- **`PATCH` applies only the fields sent.** `exclude_unset` separates "not sent" from "sent as `null`". A validator rejects `null` for columns that cannot be null, and allows it where it means "clear" (`description`, `assigned_user_id`, `due_date`).
- **Strict parsing where lax parsing would be surprising.** Pydantic would otherwise read `true` as user ID 1, and a number as a Unix-timestamp date.
- **Native PostgreSQL enums** for `status` and `priority`, with values matching the Python `StrEnum`s exactly. Their migration costs (dropping types on downgrade, hand-written `ADD VALUE`) are covered by tests.
- **`ON DELETE SET NULL` plus a trigger for `updated_at`.** Deleting a user unassigns their tasks in one statement, and the trigger keeps `updated_at` correct for those rows too.
- **`due_date` is a calendar date checked against the UTC date**, so the result does not depend on the server's time zone. It is checked only when sent, so overdue tasks remain editable.
- **Offset pagination with a fixed order by `id`.** It is simple and stable for this scale, and returns a plain JSON array.
- **Thin layers, no generic abstractions.** Routes (`app/api`), schemas (`app/schemas`), models (`app/models`) and database functions (`app/crud`) are separate modules of plain functions. There are no repository or service classes.
- **Synchronous SQLAlchemy.** Routes are plain `def` functions, which FastAPI runs in a thread pool, so a slow query does not block the event loop.
- **Migrations run as their own one-off Compose service.** `api` waits for `migrate` to finish successfully, so the API never serves requests against an old schema, and a failed migration stops the start-up visibly. Running migrations inside the API's start command would repeat them on every restart, and in every copy if the API were scaled out.
- **A small, unprivileged image.** The Dockerfile installs only `requirements.txt`, copies only `app/`, `migrations/` and `alembic.ini`, and runs as a non-root user. The Python version matches `.python-version` exactly. Dependencies are installed before the code is copied, so a code change does not reinstall them. `.dockerignore` keeps `.env`, tests and local caches out of the image, and the database URL is passed in at run time.
- **Tests against real PostgreSQL, built by the real migrations.** Constraint, enum, trigger and foreign-key behaviour cannot be trusted on SQLite or mocks. Building the test schema with `alembic upgrade head` means the migrations are tested on every run.

## Assumptions

- No authentication or authorisation: it was not requested, so every endpoint is open (see [Future improvements](#future-improvements)).
- Emails are compared case-insensitively, including the local part before the `@`. Mail standards allow case-sensitive local parts, but real mail providers treat them as case-insensitive.
- Names and task titles do not need to be unique.
- A due date of today, in UTC, is allowed; only dates before today are rejected.
- Sending a past `due_date` in `PATCH` is rejected, even if it equals the task's current value.
- Filtering by an `assigned_user_id` that does not exist is a valid search with no results, not an error.
- Each filter takes one value. "Status is PENDING or IN_PROGRESS" is not supported.
- IDs are PostgreSQL `integer` values, which is ample for this application.
- Lengths: names up to 100 characters, titles up to 200, descriptions up to 5000, emails up to 254.

## Future improvements

- **Authentication and authorisation**, for example OAuth 2 or JWT bearer tokens, with rules about who can see, edit and assign which tasks.
- **Pagination metadata**: a total count (in the body or an `X-Total-Count` header), or keyset (cursor) pagination for large tables.
- **Richer querying**: multiple values per filter, sorting, text search on titles, due-date ranges, and a filter for unassigned tasks.
- **Concurrency control for updates**: `ETag` and `If-Match` headers, so two clients editing the same task cannot silently overwrite each other.
- **API polish**: a `Location` header on `201` responses, and a standard error format such as RFC 9457 problem details.
- **Operations**: a readiness endpoint that checks the database, structured logging with request IDs, and a production setup for the container (several Uvicorn workers, secrets from a secret store instead of `.env`).
- **Supply chain and code quality**: a full lock file (for example pip-tools or uv) for every transitive dependency, Dependabot, and pre-commit hooks.

## Project structure

```
.github/workflows/ci.yml   # CI pipeline
app/
  main.py                  # app factory, router registration and the JSON 500 handler
  core/config.py           # settings loaded from environment variables
  db/base.py               # declarative base, constraint naming convention, ID limit
  db/session.py            # engine and per-request session dependency
  models/                  # SQLAlchemy models: user.py, task.py
  schemas/                 # Pydantic request, response and error models, shared validators
  crud/                    # database queries and writes, one module per resource
  api/
    health.py              # GET /health
    v1/                    # /api/v1 routers: users.py, tasks.py
    dependencies.py        # shared FastAPI dependencies (database session)
    params.py              # path ID and list query parameters (pagination, task filters)
    responses.py           # OpenAPI entries for the 404 and 409 errors routes raise
migrations/                # Alembic environment
  versions/                # migration scripts
docker/postgres/init/      # scripts run when the database volume is created
docker-compose.yml         # PostgreSQL, the migrate step and the API
Dockerfile                 # API image
.dockerignore              # keeps .env, tests and caches out of the image
tests/
  conftest.py              # test database, migrations, cleanup, client and data fixtures
  alembic_helpers.py       # runs Alembic commands on a test connection
  api/                     # endpoint tests
  db/                      # database tests
  unit/                    # tests that need no database
```
