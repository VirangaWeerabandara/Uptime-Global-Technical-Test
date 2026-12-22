# Task Management API

A REST API for managing users and tasks, built with FastAPI and PostgreSQL.

> **Status:** all features are implemented: user and task CRUD, task assignment, and task filtering.

## Requirements

- Python 3.13 (see `.python-version`)
- Docker with Docker Compose, used only to run PostgreSQL 18

## Setup

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # local development values; change the password if you like
docker compose up -d --wait   # starts PostgreSQL and waits until it is healthy
alembic upgrade head          # applies database migrations
```

`requirements.txt` holds the runtime dependencies and `requirements-dev.txt` adds the test and lint tools. All versions are pinned.

### Database

`docker-compose.yml` runs one PostgreSQL 18 container with two databases:

- `taskdb` (`POSTGRES_DB`) for the running app
- `taskdb_test` (`<POSTGRES_DB>_test`) for the test suite, created by [`docker/postgres/init/01-create-test-database.sh`](docker/postgres/init/01-create-test-database.sh)

The init script runs only when the data volume is first created. To start again from an empty database, remove the volume:

```bash
docker compose down -v        # deletes all local data
docker compose up -d --wait
```

The container is published on host port 5433, so it does not clash with a PostgreSQL server already installed on 5432. Change `POSTGRES_PORT`, and the port in both URLs, to use a different one.

## Environment variables

Settings are read from environment variables, or from a `.env` file in the project root. See [`.env.example`](.env.example).

| Variable            | Required | Used by        | Description                                                                 |
| ------------------- | -------- | -------------- | --------------------------------------------------------------------------- |
| `APP_NAME`          | No       | App            | Title shown in the OpenAPI docs. Default `Task Management API`.             |
| `DATABASE_URL`      | Yes      | App, Alembic   | SQLAlchemy URL, e.g. `postgresql+psycopg://user:password@localhost:5433/taskdb`. |
| `TEST_DATABASE_URL` | For tests | Test suite    | Test database URL. Its database name must end in `_test`, because tests delete data in it. |
| `POSTGRES_USER`     | For Docker | Docker Compose | Database user created in the container.                                   |
| `POSTGRES_PASSWORD` | For Docker | Docker Compose | Password for that user. Local development only.                           |
| `POSTGRES_DB`       | For Docker | Docker Compose | Main database name. The test database is this name plus `_test`.          |
| `POSTGRES_PORT`     | No       | Docker Compose | Host port for the container. Default `5433`.                                |

The app fails to start if `DATABASE_URL` is missing, rather than guessing a database.

## Running the API

```bash
uvicorn app.main:app --reload
```

The API listens on http://127.0.0.1:8000. Interactive docs are at http://127.0.0.1:8000/docs.

## Endpoints

All request and response bodies are JSON. Resource endpoints are under `/api/v1`; `/health` is not.

| Method | Path                  | Description                         | Success |
| ------ | --------------------- | ----------------------------------- | ------- |
| GET    | `/health`             | Liveness check                      | 200     |
| POST   | `/api/v1/users`       | Create a user                       | 201     |
| GET    | `/api/v1/users`       | List users (`limit`, `offset`)      | 200     |
| GET    | `/api/v1/users/{id}`  | Get one user                        | 200     |
| PATCH  | `/api/v1/users/{id}`  | Update the fields sent              | 200     |
| DELETE | `/api/v1/users/{id}`  | Delete a user                       | 204     |
| POST   | `/api/v1/tasks`       | Create a task                       | 201     |
| GET    | `/api/v1/tasks`       | List tasks, with filters (see below) | 200    |
| GET    | `/api/v1/tasks/{id}`  | Get one task                        | 200     |
| PATCH  | `/api/v1/tasks/{id}`  | Update the fields sent              | 200     |
| DELETE | `/api/v1/tasks/{id}`  | Delete a task                       | 204     |
| PUT    | `/api/v1/tasks/{id}/assignee` | Assign or unassign a task   | 200     |

`/health` returns `{"status": "ok"}` and reports only that the process is up. It does not check the database.

### Users

A user looks like this:

```json
{
  "id": 1,
  "name": "Ada Lovelace",
  "email": "ada@example.com",
  "created_at": "2026-12-22T10:39:20.202850Z"
}
```

Rules:

- `name` is required on create. Surrounding whitespace is trimmed, and the result must be 1 to 100 characters.
- `email` is required on create and must be a valid address of at most 254 characters. It is stored in lowercase.
- Emails are unique regardless of letter case. A duplicate returns `409`, including when two requests race, because the database's unique constraint decides.
- `id` and `created_at` are set by the server. Sending them, or any other unknown field, returns `422`.
- `PATCH` changes only the fields in the body; `{}` changes nothing. `null` is rejected for `name` and `email`.
- `DELETE` keeps the user's tasks and unassigns them (`assigned_user_id` becomes `null`). The database does this through `ON DELETE SET NULL`, in the same statement as the delete.

Examples:

```bash
# Create
curl -X POST http://127.0.0.1:8000/api/v1/users \
  -H 'Content-Type: application/json' \
  -d '{"name": "Ada Lovelace", "email": "ada@example.com"}'

# List, second page of 10
curl 'http://127.0.0.1:8000/api/v1/users?limit=10&offset=10'

# Get, update, delete
curl http://127.0.0.1:8000/api/v1/users/1
curl -X PATCH http://127.0.0.1:8000/api/v1/users/1 \
  -H 'Content-Type: application/json' \
  -d '{"name": "Ada King"}'
curl -X DELETE http://127.0.0.1:8000/api/v1/users/1
```

### Tasks

A task looks like this:

```json
{
  "id": 1,
  "title": "Write report",
  "description": "Quarterly numbers",
  "status": "IN_PROGRESS",
  "priority": "HIGH",
  "assigned_user_id": 3,
  "due_date": "2030-01-31",
  "created_at": "2026-12-22T11:51:17.252150Z",
  "updated_at": "2026-12-22T11:51:17.303229Z"
}
```

Rules:

| Field              | On create                                  | On `PATCH`                                   |
| ------------------ | ------------------------------------------ | -------------------------------------------- |
| `title`            | Required. Trimmed, 1 to 200 characters.    | Same rules. `null` is rejected.              |
| `description`      | Optional, up to 5000 characters.           | `null` clears it.                            |
| `status`           | `PENDING` (default), `IN_PROGRESS` or `COMPLETED`. | `null` is rejected.                  |
| `priority`         | `LOW`, `MEDIUM` (default) or `HIGH`.       | `null` is rejected.                          |
| `assigned_user_id` | Optional. Must be an existing user's ID.   | `null` unassigns.                            |
| `due_date`         | Optional `YYYY-MM-DD` string, today or later in UTC. | Same rule when sent. `null` clears it. |

- Enum values are case-sensitive: `"pending"` returns `422`.
- An unknown `assigned_user_id` returns `404` (`{"detail": "User 999 not found"}`) and nothing is written. The database's foreign key decides, so a user deleted at the same moment cannot slip through.
- `assigned_user_id` must be a JSON integer. `true` or `"1"` returns `422`, rather than being read as user 1.
- `due_date` must be a string. A number returns `422`, rather than being read as a Unix timestamp.
- The past-date check only runs on a `due_date` that is sent, so an overdue task can still be edited, for example to mark it `COMPLETED`.
- `PATCH` changes only the fields in the body. `updated_at` changes whenever a field's value changes. `{}`, or a body that only repeats the current values, changes nothing, including `updated_at`.
- `updated_at` is maintained by a database trigger, so it also changes when deleting a user unassigns their tasks.
- `id`, `created_at` and `updated_at` are set by the server. Sending them, or any other unknown field, returns `422`.

Examples:

```bash
# Create with defaults, then with every field
curl -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H 'Content-Type: application/json' \
  -d '{"title": "Write report"}'
curl -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H 'Content-Type: application/json' \
  -d '{"title": "Ship it", "description": "v1", "status": "IN_PROGRESS",
       "priority": "HIGH", "assigned_user_id": 1, "due_date": "2030-01-31"}'

# List, get, update, delete
curl 'http://127.0.0.1:8000/api/v1/tasks?limit=10&offset=0'
curl http://127.0.0.1:8000/api/v1/tasks/1
curl -X PATCH http://127.0.0.1:8000/api/v1/tasks/1 \
  -H 'Content-Type: application/json' \
  -d '{"status": "COMPLETED", "due_date": null}'
curl -X DELETE http://127.0.0.1:8000/api/v1/tasks/1
```

### Filtering tasks

`GET /api/v1/tasks` accepts these optional query parameters. Filters combine with AND, apply before `limit` and `offset`, and results stay ordered by `id`.

| Parameter          | Values                                 |
| ------------------ | -------------------------------------- |
| `status`           | `PENDING`, `IN_PROGRESS` or `COMPLETED` |
| `priority`         | `LOW`, `MEDIUM` or `HIGH`              |
| `assigned_user_id` | A user ID from 1 to 2147483647          |

```bash
# High-priority pending tasks assigned to user 1, first page of 10
curl 'http://127.0.0.1:8000/api/v1/tasks?status=PENDING&priority=HIGH&assigned_user_id=1&limit=10'
```

- Values are case-sensitive: `status=pending` returns `422`, as does any value not listed.
- A filter that matches nothing returns `200` with `[]`. That includes an `assigned_user_id` that does not exist: it is a search, not a lookup.
- Query parameters the API does not recognise are ignored, which is FastAPI's default.

### Assigning a task

`PUT /api/v1/tasks/{id}/assignee` sets the task's assignee and returns the updated task.

```bash
# Assign, or reassign, to user 1
curl -X PUT http://127.0.0.1:8000/api/v1/tasks/1/assignee \
  -H 'Content-Type: application/json' \
  -d '{"user_id": 1}'

# Unassign
curl -X PUT http://127.0.0.1:8000/api/v1/tasks/1/assignee \
  -H 'Content-Type: application/json' \
  -d '{"user_id": null}'
```

- `user_id` is required: `{}` returns `422`. `null` unassigns.
- `user_id` must be a JSON integer, the same rule as `assigned_user_id`.
- A missing task returns `404` (`Task 999 not found`). A missing user returns `404` (`User 999 not found`) and leaves the task unchanged.
- It uses the same user check as `assigned_user_id` in create and `PATCH`, so the two ways of assigning behave identically. Use whichever suits the client.
- It works on overdue tasks, because it does not touch `due_date`.

### Pagination

List endpoints return a JSON array, ordered by `id` so pages are stable.

| Parameter | Default | Allowed     |
| --------- | ------- | ----------- |
| `limit`   | 20      | 1 to 100    |
| `offset`  | 0       | 0 or more   |

### Errors

| Status | When                                                                 | Body                                                      |
| ------ | -------------------------------------------------------------------- | --------------------------------------------------------- |
| 404    | The user or task does not exist, including an unknown `assigned_user_id` | `{"detail": "User 999 not found"}` or `{"detail": "Task 999 not found"}` |
| 409    | The email is already used by another user                            | `{"detail": "A user with this email already exists"}`     |
| 422    | Invalid body, unknown field, invalid query parameter or invalid ID   | FastAPI's validation format: `{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}` |

IDs in the path must be integers from 1 to 2147483647, the range of the database's `integer` column.

## Data model

### `users`

| Column       | Type                       | Rules                                                         |
| ------------ | -------------------------- | ------------------------------------------------------------- |
| `id`         | `integer`                  | Primary key, generated by the database (identity column).    |
| `name`       | `varchar(100)`             | Required. Cannot be empty or only spaces (`ck_users_name_not_blank`). |
| `email`      | `varchar(254)`             | Required. Unique (`uq_users_email`). Must be stored lowercase (`ck_users_email_lowercase`), so uniqueness is case-insensitive. |
| `created_at` | `timestamp with time zone` | Required. Set by the database to `now()` on insert.          |

### `tasks`

| Column             | Type                       | Rules                                                                        |
| ------------------ | -------------------------- | ---------------------------------------------------------------------------- |
| `id`               | `integer`                  | Primary key, generated by the database (identity column).                   |
| `title`            | `varchar(200)`             | Required. Cannot be empty or only spaces (`ck_tasks_title_not_blank`).       |
| `description`      | `text`                     | Optional.                                                                    |
| `status`           | `task_status` enum         | `PENDING`, `IN_PROGRESS` or `COMPLETED`. Defaults to `PENDING`.              |
| `priority`         | `task_priority` enum       | `LOW`, `MEDIUM` or `HIGH`. Defaults to `MEDIUM`.                             |
| `assigned_user_id` | `integer`                  | Optional. References `users.id` (`fk_tasks_assigned_user_id_users`) with `ON DELETE SET NULL`: deleting a user keeps their tasks and unassigns them. |
| `due_date`         | `date`                     | Optional. A calendar date with no time.                                      |
| `created_at`       | `timestamp with time zone` | Required. Set by the database to `now()` on insert.                         |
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

The tests need PostgreSQL running (`docker compose up -d --wait`) and `TEST_DATABASE_URL` set. They never use `DATABASE_URL`'s database.

```bash
pytest --cov                 # full run with coverage report; fails below 90%
pytest                       # quick run without coverage
```

The test session applies all migrations to the test database before the first test runs. Tests commit their changes for real, and every table is emptied (`TRUNCATE ... RESTART IDENTITY CASCADE`) after each test that uses the database, so tests are independent and leave no data behind.

The migration tests also:

- check that the models and migrations match, like `alembic check`
- downgrade to an empty schema (no tables except `alembic_version`, no enum types, no functions), then upgrade, downgrade and re-upgrade every migration one at a time, all inside a transaction that is rolled back, and check that the trigger exists afterwards

Tests are organised as:

- `tests/api/`: HTTP tests through FastAPI's `TestClient`
- `tests/db/`: tests against the PostgreSQL test database: connection, constraints and enum values, defaults, foreign keys, indexes, triggers, test isolation and migrations
- `tests/unit/`: tests that need no database, including request schema validation

Warnings are treated as errors, so deprecated API usage fails the test run.

## Linting and formatting

```bash
ruff check .                 # lint
ruff format --check .        # check formatting
ruff format .                # apply formatting
```

## Continuous integration

GitHub Actions runs [`.github/workflows/ci.yml`](.github/workflows/ci.yml) on every push to `dev` and `main`, and on pull requests targeting `dev` or `main`. It uses the Python version from `.python-version` and a PostgreSQL 18 service container with a health check. The database credentials are throwaway values that exist only inside the CI job.

The steps run in this order:

```bash
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
createdb taskdb_test         # inside the service container
alembic upgrade head
alembic check
pytest --cov
```

Any failing step fails the workflow, including coverage below 90%. When a newer commit is pushed, older runs are cancelled on `dev` and pull requests, but never on `main`.

## Project structure

```
.github/workflows/ci.yml  # CI pipeline
app/
  main.py                 # app factory and router registration
  core/config.py          # settings loaded from environment variables
  db/base.py              # SQLAlchemy declarative base and constraint naming
  db/session.py           # engine and per-request session dependency
  models/                 # SQLAlchemy models
  api/
    health.py             # GET /health
    v1/                   # /api/v1 routers, one module per resource
    dependencies.py       # shared FastAPI dependencies (database session)
    params.py             # shared path and query parameters (IDs, pagination)
  crud/                   # database queries and writes, one module per resource
  schemas/                # Pydantic request and response models
migrations/               # Alembic environment
  versions/               # migration scripts
docker/postgres/init/     # scripts run when the database volume is created
docker-compose.yml        # local PostgreSQL
tests/
  conftest.py             # test database, migrations, cleanup, client and data fixtures
  alembic_helpers.py      # runs Alembic commands on a test connection
  api/                    # endpoint tests
  db/                     # database tests
  unit/                   # tests that need no database
```
