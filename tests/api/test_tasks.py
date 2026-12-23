from collections.abc import Callable
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Task, TaskPriority, TaskStatus, User
from app.schemas.task import utc_today
from tests.conftest import RaceWithDelete

TASKS_URL = "/api/v1/tasks"
CreateUser = Callable[..., User]
CreateTask = Callable[..., Task]

PAST_DATE = "2000-01-01"


def fetch_task(db_session: Session, task_id: int) -> Task | None:
    # The API writes through its own sessions; drop cached objects first.
    db_session.expire_all()
    return db_session.get(Task, task_id)


def stored_task_json(db_session: Session, task_id: int) -> dict[str, object]:
    stored = fetch_task(db_session, task_id)
    assert stored is not None
    return task_json(stored)


def task_count(db_session: Session) -> int:
    return db_session.scalar(select(func.count()).select_from(Task))


def iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def task_json(task: Task) -> dict[str, object]:
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "status": task.status.value,
        "priority": task.priority.value,
        "assigned_user_id": task.assigned_user_id,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "created_at": iso(task.created_at),
        "updated_at": iso(task.updated_at),
    }


def future_date(days: int = 30) -> str:
    return (utc_today() + timedelta(days=days)).isoformat()


class TestCreateTask:
    def test_creates_task_with_defaults(
        self, client: TestClient, db_session: Session
    ) -> None:
        response = client.post(TASKS_URL, json={"title": "Write report"})

        assert response.status_code == 201
        body = response.json()
        assert body == {
            "id": body["id"],
            "title": "Write report",
            "description": None,
            "status": "PENDING",
            "priority": "MEDIUM",
            "assigned_user_id": None,
            "due_date": None,
            "created_at": body["created_at"],
            "updated_at": body["created_at"],
        }
        assert datetime.fromisoformat(body["created_at"]).utcoffset() is not None

        stored = fetch_task(db_session, body["id"])
        assert stored is not None
        assert task_json(stored) == body

    def test_creates_task_with_all_fields(
        self, client: TestClient, db_session: Session, create_user: CreateUser
    ) -> None:
        user = create_user()
        payload = {
            "title": "Write report",
            "description": "Quarterly numbers",
            "status": "IN_PROGRESS",
            "priority": "HIGH",
            "assigned_user_id": user.id,
            "due_date": future_date(),
        }

        response = client.post(TASKS_URL, json=payload)

        assert response.status_code == 201
        body = response.json()
        assert {key: body[key] for key in payload} == payload
        stored = fetch_task(db_session, body["id"])
        assert stored is not None
        assert task_json(stored) == body

    def test_trims_title(self, client: TestClient, db_session: Session) -> None:
        response = client.post(TASKS_URL, json={"title": "  Write report \n"})

        assert response.status_code == 201
        body = response.json()
        assert body["title"] == "Write report"
        assert stored_task_json(db_session, body["id"]) == body

    def test_accepts_due_date_of_today_in_utc(
        self,
        client: TestClient,
        db_session: Session,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr("app.schemas.task.utc_today", lambda: date(2030, 6, 15))

        response = client.post(
            TASKS_URL, json={"title": "Write report", "due_date": "2030-06-15"}
        )

        assert response.status_code == 201
        body = response.json()
        assert body["due_date"] == "2030-06-15"
        assert stored_task_json(db_session, body["id"]) == body

    def test_rejects_due_date_before_today_in_utc(
        self,
        client: TestClient,
        db_session: Session,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr("app.schemas.task.utc_today", lambda: date(2030, 6, 15))

        response = client.post(
            TASKS_URL, json={"title": "Write report", "due_date": "2030-06-14"}
        )

        assert response.status_code == 422
        error = response.json()["detail"][0]
        assert error["loc"] == ["body", "due_date"]
        assert "today or later" in error["msg"]
        assert task_count(db_session) == 0

    def test_past_due_date_returns_422(
        self, client: TestClient, db_session: Session
    ) -> None:
        response = client.post(
            TASKS_URL, json={"title": "Write report", "due_date": PAST_DATE}
        )

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "due_date"]
        assert task_count(db_session) == 0

    def test_unknown_user_returns_404(
        self, client: TestClient, db_session: Session
    ) -> None:
        response = client.post(
            TASKS_URL, json={"title": "Write report", "assigned_user_id": 999}
        )

        assert response.status_code == 404
        assert response.json() == {"detail": "User 999 not found"}
        assert task_count(db_session) == 0

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("status", "DONE"),
            ("status", "pending"),
            ("status", None),
            ("priority", "URGENT"),
            ("priority", "high"),
            ("priority", None),
        ],
    )
    def test_invalid_status_or_priority_returns_422(
        self, client: TestClient, db_session: Session, field: str, value: str | None
    ) -> None:
        response = client.post(TASKS_URL, json={"title": "Write report", field: value})

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", field]
        assert task_count(db_session) == 0

    @pytest.mark.parametrize("title", ["", "   ", "\t\n"])
    def test_blank_title_returns_422(
        self, client: TestClient, db_session: Session, title: str
    ) -> None:
        response = client.post(TASKS_URL, json={"title": title})

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "title"]
        assert task_count(db_session) == 0

    @pytest.mark.parametrize(
        ("payload", "field"),
        [
            ({}, "title"),
            ({"title": None}, "title"),
            ({"title": "a" * 201}, "title"),
            ({"title": "Write report", "description": "a" * 5001}, "description"),
        ],
    )
    def test_missing_or_too_long_text_returns_422(
        self,
        client: TestClient,
        db_session: Session,
        payload: dict[str, object],
        field: str,
    ) -> None:
        response = client.post(TASKS_URL, json=payload)

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", field]
        assert task_count(db_session) == 0

    @pytest.mark.parametrize(
        "due_date",
        # 1893456000 is 2030-01-01 as a Unix timestamp: numbers must not be read as
        # dates even when the date they decode to would be valid.
        ["31/12/2030", "2030-02-30", "", 1893456000, "2030-12-31T10:00:00"],
    )
    def test_invalid_due_date_returns_422(
        self, client: TestClient, db_session: Session, due_date: object
    ) -> None:
        response = client.post(
            TASKS_URL, json={"title": "Write report", "due_date": due_date}
        )

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "due_date"]
        assert task_count(db_session) == 0

    @pytest.mark.parametrize("user_id", [0, -1, 2**31, "1", True, 1.5])
    def test_invalid_assigned_user_id_returns_422(
        self, client: TestClient, db_session: Session, user_id: object
    ) -> None:
        response = client.post(
            TASKS_URL, json={"title": "Write report", "assigned_user_id": user_id}
        )

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "assigned_user_id"]
        assert task_count(db_session) == 0

    @pytest.mark.parametrize(
        "extra",
        [
            {"id": 99},
            {"created_at": "2020-01-01T00:00:00Z"},
            {"updated_at": "2020-01-01T00:00:00Z"},
            {"assignee": 1},
        ],
    )
    def test_unknown_field_returns_422(
        self, client: TestClient, db_session: Session, extra: dict[str, object]
    ) -> None:
        response = client.post(TASKS_URL, json={"title": "Write report", **extra})

        assert response.status_code == 422
        assert response.json()["detail"][0]["type"] == "extra_forbidden"
        assert task_count(db_session) == 0


class TestListTasks:
    def test_returns_tasks_ordered_by_id(
        self, client: TestClient, create_task: CreateTask
    ) -> None:
        tasks = [create_task() for _ in range(3)]

        response = client.get(TASKS_URL)

        assert response.status_code == 200
        assert response.json() == [task_json(task) for task in tasks]

    def test_returns_empty_list(self, client: TestClient) -> None:
        response = client.get(TASKS_URL)

        assert response.status_code == 200
        assert response.json() == []

    def test_applies_limit_and_offset(
        self, client: TestClient, create_task: CreateTask
    ) -> None:
        tasks = [create_task() for _ in range(5)]

        response = client.get(TASKS_URL, params={"limit": 2, "offset": 3})

        assert response.status_code == 200
        assert [task["id"] for task in response.json()] == [tasks[3].id, tasks[4].id]

    def test_default_limit_is_20(
        self, client: TestClient, create_task: CreateTask
    ) -> None:
        for _ in range(21):
            create_task()

        response = client.get(TASKS_URL)

        assert response.status_code == 200
        assert len(response.json()) == 20

    @pytest.mark.parametrize(
        "params",
        [{"limit": 0}, {"limit": 101}, {"limit": "abc"}, {"offset": -1}],
    )
    def test_invalid_pagination_returns_422(
        self, client: TestClient, params: dict[str, object]
    ) -> None:
        response = client.get(TASKS_URL, params=params)

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["query", *params]


@pytest.fixture
def filter_data(create_task: CreateTask, create_user: CreateUser) -> dict[str, int]:
    """Five tasks covering every filter, keyed by name, plus the two user ids."""
    ann, ben = create_user(name="Ann"), create_user(name="Ben")
    rows = {
        "t1": (TaskStatus.PENDING, TaskPriority.LOW, ann.id),
        "t2": (TaskStatus.PENDING, TaskPriority.HIGH, ben.id),
        "t3": (TaskStatus.IN_PROGRESS, TaskPriority.HIGH, ann.id),
        "t4": (TaskStatus.COMPLETED, TaskPriority.MEDIUM, None),
        "t5": (TaskStatus.PENDING, TaskPriority.HIGH, ann.id),
    }
    ids = {
        name: create_task(
            title=name, status=status, priority=priority, assigned_user_id=user_id
        ).id
        for name, (status, priority, user_id) in rows.items()
    }
    return {**ids, "ann": ann.id, "ben": ben.id}


class TestFilterTasks:
    def titles(self, response_json: list[dict[str, object]]) -> list[object]:
        return [task["title"] for task in response_json]

    @pytest.mark.usefixtures("filter_data")
    @pytest.mark.parametrize(
        ("status", "expected"),
        [
            ("PENDING", ["t1", "t2", "t5"]),
            ("IN_PROGRESS", ["t3"]),
            ("COMPLETED", ["t4"]),
        ],
    )
    def test_filters_by_status(
        self,
        client: TestClient,
        status: str,
        expected: list[str],
    ) -> None:
        response = client.get(TASKS_URL, params={"status": status})

        assert response.status_code == 200
        assert self.titles(response.json()) == expected
        assert {task["status"] for task in response.json()} == {status}

    @pytest.mark.usefixtures("filter_data")
    @pytest.mark.parametrize(
        ("priority", "expected"),
        [("LOW", ["t1"]), ("MEDIUM", ["t4"]), ("HIGH", ["t2", "t3", "t5"])],
    )
    def test_filters_by_priority(
        self,
        client: TestClient,
        priority: str,
        expected: list[str],
    ) -> None:
        response = client.get(TASKS_URL, params={"priority": priority})

        assert response.status_code == 200
        assert self.titles(response.json()) == expected

    @pytest.mark.parametrize(
        ("user", "expected"), [("ann", ["t1", "t3", "t5"]), ("ben", ["t2"])]
    )
    def test_filters_by_assigned_user(
        self,
        client: TestClient,
        filter_data: dict[str, int],
        user: str,
        expected: list[str],
    ) -> None:
        response = client.get(TASKS_URL, params={"assigned_user_id": filter_data[user]})

        assert response.status_code == 200
        assert self.titles(response.json()) == expected
        assert {task["assigned_user_id"] for task in response.json()} == {
            filter_data[user]
        }

    @pytest.mark.usefixtures("filter_data")
    def test_combines_status_and_priority(self, client: TestClient) -> None:
        response = client.get(
            TASKS_URL, params={"status": "PENDING", "priority": "HIGH"}
        )

        assert response.status_code == 200
        assert self.titles(response.json()) == ["t2", "t5"]

    def test_combines_status_and_assigned_user(
        self, client: TestClient, filter_data: dict[str, int]
    ) -> None:
        response = client.get(
            TASKS_URL,
            params={"status": "PENDING", "assigned_user_id": filter_data["ann"]},
        )

        assert response.status_code == 200
        assert self.titles(response.json()) == ["t1", "t5"]

    def test_combines_all_three_filters(
        self, client: TestClient, filter_data: dict[str, int]
    ) -> None:
        response = client.get(
            TASKS_URL,
            params={
                "status": "PENDING",
                "priority": "HIGH",
                "assigned_user_id": filter_data["ann"],
            },
        )

        assert response.status_code == 200
        assert self.titles(response.json()) == ["t5"]
        assert response.json()[0]["id"] == filter_data["t5"]

    @pytest.mark.usefixtures("filter_data")
    def test_filters_apply_before_pagination(self, client: TestClient) -> None:
        response = client.get(
            TASKS_URL, params={"status": "PENDING", "limit": 2, "offset": 1}
        )

        assert response.status_code == 200
        assert self.titles(response.json()) == ["t2", "t5"]

    def test_no_matches_returns_empty_list(
        self, client: TestClient, filter_data: dict[str, int]
    ) -> None:
        response = client.get(
            TASKS_URL,
            params={"status": "COMPLETED", "assigned_user_id": filter_data["ann"]},
        )

        assert response.status_code == 200
        assert response.json() == []

    @pytest.mark.usefixtures("filter_data")
    def test_unknown_assigned_user_returns_empty_list(self, client: TestClient) -> None:
        response = client.get(TASKS_URL, params={"assigned_user_id": 999})

        assert response.status_code == 200
        assert response.json() == []

    @pytest.mark.usefixtures("filter_data")
    def test_without_filters_returns_every_task(self, client: TestClient) -> None:
        response = client.get(TASKS_URL)

        assert response.status_code == 200
        assert self.titles(response.json()) == ["t1", "t2", "t3", "t4", "t5"]

    @pytest.mark.parametrize(
        "params",
        [
            {"status": "DONE"},
            {"status": "pending"},
            {"status": ""},
            {"priority": "URGENT"},
            {"priority": "high"},
            {"assigned_user_id": "abc"},
            {"assigned_user_id": 0},
            {"assigned_user_id": 2**31},
        ],
    )
    def test_invalid_filter_returns_422(
        self, client: TestClient, params: dict[str, object]
    ) -> None:
        response = client.get(TASKS_URL, params=params)

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["query", *params]

    @pytest.mark.usefixtures("filter_data")
    @pytest.mark.parametrize(
        "params",
        [
            {"stauts": "PENDING"},
            {"Status": "PENDING"},
            {"assigned_user": 1},
            {"page": 2},
        ],
    )
    def test_unknown_query_parameter_returns_422(
        self, client: TestClient, params: dict[str, object]
    ) -> None:
        # Ignoring a misspelt filter would return every task instead.
        response = client.get(TASKS_URL, params=params)

        assert response.status_code == 422
        error = response.json()["detail"][0]
        assert error["type"] == "extra_forbidden"
        assert error["loc"] == ["query", *params]

    @pytest.mark.usefixtures("filter_data")
    def test_unknown_query_parameter_is_rejected_alongside_valid_ones(
        self, client: TestClient
    ) -> None:
        response = client.get(
            TASKS_URL, params={"status": "PENDING", "prioirty": "HIGH"}
        )

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["query", "prioirty"]


class TestGetTask:
    def test_returns_task(
        self, client: TestClient, create_task: CreateTask, create_user: CreateUser
    ) -> None:
        task = create_task(
            description="Details",
            status=TaskStatus.IN_PROGRESS,
            priority=TaskPriority.LOW,
            assigned_user_id=create_user().id,
            due_date=date(2030, 1, 31),
        )

        response = client.get(f"{TASKS_URL}/{task.id}")

        assert response.status_code == 200
        assert response.json() == task_json(task)

    def test_missing_task_returns_404(self, client: TestClient) -> None:
        response = client.get(f"{TASKS_URL}/999")

        assert response.status_code == 404
        assert response.json() == {"detail": "Task 999 not found"}

    @pytest.mark.parametrize("task_id", ["abc", "0", str(2**31)])
    def test_invalid_id_returns_422(self, client: TestClient, task_id: str) -> None:
        response = client.get(f"{TASKS_URL}/{task_id}")

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["path", "task_id"]


class TestUpdateTask:
    def test_updates_only_the_sent_fields(
        self, client: TestClient, db_session: Session, create_task: CreateTask
    ) -> None:
        task = create_task(title="Write report", description="Draft")
        before = task_json(task)

        response = client.patch(
            f"{TASKS_URL}/{task.id}", json={"status": "IN_PROGRESS", "priority": "HIGH"}
        )

        assert response.status_code == 200
        body = response.json()
        expected = {**before, "status": "IN_PROGRESS", "priority": "HIGH"}
        assert {**body, "updated_at": None} == {**expected, "updated_at": None}
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert task_json(stored) == body

    def test_changes_updated_at_but_not_created_at(
        self, client: TestClient, db_session: Session, create_task: CreateTask
    ) -> None:
        task = create_task()
        before = task_json(task)

        response = client.patch(f"{TASKS_URL}/{task.id}", json={"title": "Renamed"})

        assert response.status_code == 200
        body = response.json()
        assert body["created_at"] == before["created_at"]
        assert datetime.fromisoformat(body["updated_at"]) > datetime.fromisoformat(
            str(before["updated_at"])
        )
        assert stored_task_json(db_session, task.id) == body

    def test_overdue_task_stays_editable(
        self, client: TestClient, db_session: Session, create_task: CreateTask
    ) -> None:
        task = create_task(due_date=date(2000, 1, 1))

        response = client.patch(
            f"{TASKS_URL}/{task.id}", json={"status": "COMPLETED", "title": "Done"}
        )

        assert response.status_code == 200
        assert response.json()["due_date"] == PAST_DATE
        assert response.json()["status"] == "COMPLETED"
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert stored.status is TaskStatus.COMPLETED

    def test_sending_a_past_due_date_returns_422(
        self, client: TestClient, db_session: Session, create_task: CreateTask
    ) -> None:
        task = create_task()

        response = client.patch(f"{TASKS_URL}/{task.id}", json={"due_date": PAST_DATE})

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "due_date"]
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert stored.due_date is None

    def test_null_clears_nullable_fields(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
    ) -> None:
        task = create_task(
            description="Details",
            assigned_user_id=create_user().id,
            due_date=date(2030, 1, 31),
        )

        response = client.patch(
            f"{TASKS_URL}/{task.id}",
            json={"description": None, "assigned_user_id": None, "due_date": None},
        )

        assert response.status_code == 200
        body = response.json()
        assert (body["description"], body["assigned_user_id"], body["due_date"]) == (
            None,
            None,
            None,
        )
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert (stored.description, stored.assigned_user_id, stored.due_date) == (
            None,
            None,
            None,
        )

    def test_assigns_a_user(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
    ) -> None:
        task = create_task()
        user = create_user()

        response = client.patch(
            f"{TASKS_URL}/{task.id}", json={"assigned_user_id": user.id}
        )

        assert response.status_code == 200
        assert response.json()["assigned_user_id"] == user.id
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert stored.assigned_user_id == user.id

    def test_empty_body_changes_nothing(
        self, client: TestClient, db_session: Session, create_task: CreateTask
    ) -> None:
        task = create_task()
        before = task_json(task)

        response = client.patch(f"{TASKS_URL}/{task.id}", json={})

        assert response.status_code == 200
        assert response.json() == before
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert task_json(stored) == before

    def test_repeating_current_values_does_not_change_updated_at(
        self, client: TestClient, db_session: Session, create_task: CreateTask
    ) -> None:
        task = create_task(title="Write report", priority=TaskPriority.HIGH)
        before = task_json(task)

        response = client.patch(
            f"{TASKS_URL}/{task.id}",
            json={"title": "Write report", "priority": "HIGH", "status": "PENDING"},
        )

        assert response.status_code == 200
        assert response.json() == before
        assert stored_task_json(db_session, task.id) == before

    def test_task_deleted_during_the_update_returns_404(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        race_with_delete: RaceWithDelete,
    ) -> None:
        task = create_task()

        response = race_with_delete(
            Task,
            task.id,
            lambda: client.patch(f"{TASKS_URL}/{task.id}", json={"title": "New"}),
        )

        assert response.status_code == 404
        assert response.json() == {"detail": f"Task {task.id} not found"}
        assert fetch_task(db_session, task.id) is None

    def test_missing_task_returns_404(self, client: TestClient) -> None:
        response = client.patch(f"{TASKS_URL}/999", json={"title": "Renamed"})

        assert response.status_code == 404
        assert response.json() == {"detail": "Task 999 not found"}

    def test_unknown_user_returns_404(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
    ) -> None:
        user = create_user()
        task = create_task(title="Write report", assigned_user_id=user.id)
        before = task_json(task)

        response = client.patch(
            f"{TASKS_URL}/{task.id}",
            json={"title": "Renamed", "assigned_user_id": 999},
        )

        assert response.status_code == 404
        assert response.json() == {"detail": "User 999 not found"}
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert task_json(stored) == before

    @pytest.mark.parametrize(
        ("payload", "field"),
        [
            ({"title": None}, "title"),
            ({"title": "  "}, "title"),
            ({"status": "DONE"}, "status"),
            ({"status": None}, "status"),
            ({"priority": "URGENT"}, "priority"),
            ({"priority": None}, "priority"),
            ({"assigned_user_id": "1"}, "assigned_user_id"),
            ({"due_date": "not-a-date"}, "due_date"),
            ({"id": 5}, "id"),
            ({"updated_at": "2020-01-01T00:00:00Z"}, "updated_at"),
        ],
    )
    def test_invalid_data_returns_422(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        payload: dict[str, object],
        field: str,
    ) -> None:
        task = create_task()
        before = task_json(task)

        response = client.patch(f"{TASKS_URL}/{task.id}", json=payload)

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", field]
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert task_json(stored) == before


class TestAssignTask:
    def assignee_url(self, task_id: int) -> str:
        return f"{TASKS_URL}/{task_id}/assignee"

    def test_assigns_a_user(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
    ) -> None:
        task = create_task(title="Write report", priority=TaskPriority.HIGH)
        user = create_user()
        before = task_json(task)

        response = client.put(self.assignee_url(task.id), json={"user_id": user.id})

        assert response.status_code == 200
        body = response.json()
        assert {**body, "updated_at": None} == {
            **before,
            "assigned_user_id": user.id,
            "updated_at": None,
        }
        assert datetime.fromisoformat(body["updated_at"]) > datetime.fromisoformat(
            str(before["updated_at"])
        )
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert stored.assigned_user_id == user.id

    def test_reassigns_to_another_user(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
    ) -> None:
        first, second = create_user(), create_user()
        task = create_task(assigned_user_id=first.id)

        response = client.put(self.assignee_url(task.id), json={"user_id": second.id})

        assert response.status_code == 200
        assert response.json()["assigned_user_id"] == second.id
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert stored.assigned_user_id == second.id

    def test_unassigns_with_null(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
    ) -> None:
        user = create_user()
        task = create_task(assigned_user_id=user.id)

        response = client.put(self.assignee_url(task.id), json={"user_id": None})

        assert response.status_code == 200
        assert response.json()["assigned_user_id"] is None
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert stored.assigned_user_id is None
        db_session.expire_all()
        assert db_session.get(User, user.id) is not None

    def test_unassigning_an_unassigned_task_is_allowed(
        self, client: TestClient, db_session: Session, create_task: CreateTask
    ) -> None:
        task = create_task()
        before = task_json(task)

        response = client.put(self.assignee_url(task.id), json={"user_id": None})

        assert response.status_code == 200
        assert response.json() == before
        assert stored_task_json(db_session, task.id) == before

    def test_overdue_task_can_be_assigned(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
    ) -> None:
        task = create_task(due_date=date(2000, 1, 1))
        user = create_user()

        response = client.put(self.assignee_url(task.id), json={"user_id": user.id})

        assert response.status_code == 200
        body = response.json()
        assert body["assigned_user_id"] == user.id
        assert body["due_date"] == PAST_DATE
        assert stored_task_json(db_session, task.id) == body

    def test_missing_task_returns_404(
        self, client: TestClient, create_user: CreateUser
    ) -> None:
        user = create_user()

        response = client.put(self.assignee_url(999), json={"user_id": user.id})

        assert response.status_code == 404
        assert response.json() == {"detail": "Task 999 not found"}

    def test_task_deleted_during_assignment_returns_404(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
        race_with_delete: RaceWithDelete,
    ) -> None:
        task = create_task()
        user = create_user()

        response = race_with_delete(
            Task,
            task.id,
            lambda: client.put(self.assignee_url(task.id), json={"user_id": user.id}),
        )

        assert response.status_code == 404
        assert response.json() == {"detail": f"Task {task.id} not found"}
        assert fetch_task(db_session, task.id) is None

    def test_user_deleted_during_assignment_returns_404(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
        race_with_delete: RaceWithDelete,
    ) -> None:
        task = create_task()
        before = task_json(task)
        user = create_user()

        response = race_with_delete(
            User,
            user.id,
            lambda: client.put(self.assignee_url(task.id), json={"user_id": user.id}),
        )

        assert response.status_code == 404
        assert response.json() == {"detail": f"User {user.id} not found"}
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert task_json(stored) == before

    def test_missing_user_returns_404(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
    ) -> None:
        user = create_user()
        task = create_task(assigned_user_id=user.id)
        before = task_json(task)

        response = client.put(self.assignee_url(task.id), json={"user_id": 999})

        assert response.status_code == 404
        assert response.json() == {"detail": "User 999 not found"}
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert task_json(stored) == before

    def test_missing_user_id_returns_422(
        self, client: TestClient, db_session: Session, create_task: CreateTask
    ) -> None:
        task = create_task()
        before = task_json(task)

        response = client.put(self.assignee_url(task.id), json={})

        assert response.status_code == 422
        error = response.json()["detail"][0]
        assert (error["loc"], error["type"]) == (["body", "user_id"], "missing")
        stored = fetch_task(db_session, task.id)
        assert stored is not None
        assert task_json(stored) == before

    def test_missing_body_returns_422(
        self, client: TestClient, db_session: Session, create_task: CreateTask
    ) -> None:
        task = create_task()
        before = task_json(task)

        response = client.put(self.assignee_url(task.id))

        assert response.status_code == 422
        assert stored_task_json(db_session, task.id) == before

    @pytest.mark.parametrize("user_id", ["1", True, 1.5, 0, -1, 2**31])
    def test_invalid_user_id_returns_422(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        user_id: object,
    ) -> None:
        task = create_task()
        before = task_json(task)

        response = client.put(self.assignee_url(task.id), json={"user_id": user_id})

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "user_id"]
        assert stored_task_json(db_session, task.id) == before

    def test_unknown_field_returns_422(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
    ) -> None:
        task = create_task()
        before = task_json(task)
        user = create_user()

        response = client.put(
            self.assignee_url(task.id), json={"user_id": user.id, "status": "COMPLETED"}
        )

        assert response.status_code == 422
        assert response.json()["detail"][0]["type"] == "extra_forbidden"
        assert stored_task_json(db_session, task.id) == before


class TestDeleteTask:
    def test_deletes_task(
        self, client: TestClient, db_session: Session, create_task: CreateTask
    ) -> None:
        task = create_task()
        task_id = task.id

        response = client.delete(f"{TASKS_URL}/{task_id}")

        assert response.status_code == 204
        assert response.content == b""
        assert fetch_task(db_session, task_id) is None

    def test_keeps_the_assigned_user(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        create_user: CreateUser,
    ) -> None:
        user = create_user()
        task = create_task(assigned_user_id=user.id)

        response = client.delete(f"{TASKS_URL}/{task.id}")

        assert response.status_code == 204
        db_session.expire_all()
        assert db_session.get(User, user.id) is not None

    def test_missing_task_returns_404(self, client: TestClient) -> None:
        response = client.delete(f"{TASKS_URL}/999")

        assert response.status_code == 404
        assert response.json() == {"detail": "Task 999 not found"}

    def test_task_deleted_concurrently_returns_404(
        self,
        client: TestClient,
        db_session: Session,
        create_task: CreateTask,
        race_with_delete: RaceWithDelete,
    ) -> None:
        task = create_task()

        response = race_with_delete(
            Task, task.id, lambda: client.delete(f"{TASKS_URL}/{task.id}")
        )

        assert response.status_code == 404
        assert response.json() == {"detail": f"Task {task.id} not found"}
        assert fetch_task(db_session, task.id) is None
