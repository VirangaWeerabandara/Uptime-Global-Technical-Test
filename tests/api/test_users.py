import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Task, User
from tests.conftest import RaceWithDelete

USERS_URL = "/api/v1/users"
CreateUser = Callable[..., User]
CreateTask = Callable[..., Task]


def fetch_user(db_session: Session, user_id: int) -> User | None:
    # The API writes through its own sessions; drop cached objects first.
    db_session.expire_all()
    return db_session.get(User, user_id)


def stored_user_json(db_session: Session, user_id: int) -> dict[str, object]:
    stored = fetch_user(db_session, user_id)
    assert stored is not None
    return user_json(stored)


def user_count(db_session: Session) -> int:
    return db_session.scalar(select(func.count()).select_from(User))


def email_of_length(length: int) -> str:
    """A valid address of exactly `length` characters (64-character local part)."""
    local = "a" * 64
    labels = ["b" * 63, "b" * 63]
    last = "c" * (length - len(local) - 1 - 2 * 64 - len(".com"))
    email = f"{local}@{'.'.join([*labels, last])}.com"
    assert len(email) == length
    return email


def user_json(user: User) -> dict[str, object]:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "created_at": user.created_at.isoformat().replace("+00:00", "Z"),
    }


class TestCreateUser:
    def test_creates_user(self, client: TestClient, db_session: Session) -> None:
        response = client.post(
            USERS_URL, json={"name": "Ada Lovelace", "email": "ada@example.com"}
        )

        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Ada Lovelace"
        assert body["email"] == "ada@example.com"
        assert isinstance(body["id"], int)
        assert datetime.fromisoformat(body["created_at"]).utcoffset() is not None
        assert set(body) == {"id", "name", "email", "created_at"}

        stored = fetch_user(db_session, body["id"])
        assert stored is not None
        assert (stored.name, stored.email) == ("Ada Lovelace", "ada@example.com")

    def test_trims_name_and_lowercases_email(
        self, client: TestClient, db_session: Session
    ) -> None:
        response = client.post(
            USERS_URL, json={"name": "  Ada  ", "email": "Ada.Lovelace@Example.COM"}
        )

        assert response.status_code == 201
        assert response.json()["name"] == "Ada"
        assert response.json()["email"] == "ada.lovelace@example.com"
        stored = fetch_user(db_session, response.json()["id"])
        assert stored is not None
        assert stored.email == "ada.lovelace@example.com"

    def test_duplicate_email_returns_409(
        self, client: TestClient, db_session: Session, create_user: CreateUser
    ) -> None:
        create_user(email="ada@example.com")

        response = client.post(
            USERS_URL, json={"name": "Ada Again", "email": "ada@example.com"}
        )

        assert response.status_code == 409
        assert response.json() == {"detail": "A user with this email already exists"}
        assert user_count(db_session) == 1

    def test_duplicate_email_in_different_case_returns_409(
        self, client: TestClient, db_session: Session, create_user: CreateUser
    ) -> None:
        create_user(email="ada@example.com")

        response = client.post(
            USERS_URL, json={"name": "Ada Again", "email": "ADA@Example.com"}
        )

        assert response.status_code == 409
        assert user_count(db_session) == 1

    def test_concurrent_duplicate_emails_create_only_one_user(
        self, client: TestClient, db_session: Session
    ) -> None:
        attempts = 8
        start = threading.Barrier(attempts)

        def post_user(attempt: int) -> int:
            start.wait()
            response = client.post(
                USERS_URL,
                json={"name": f"Racer {attempt}", "email": "race@example.com"},
            )
            return response.status_code

        with ThreadPoolExecutor(max_workers=attempts) as pool:
            status_codes = list(pool.map(post_user, range(attempts)))

        assert sorted(status_codes) == [201] + [409] * (attempts - 1)
        assert user_count(db_session) == 1

    @pytest.mark.parametrize(
        "email", ["not-an-email", "ada@", "@example.com", "ada@example", ""]
    )
    def test_invalid_email_returns_422(
        self, client: TestClient, db_session: Session, email: str
    ) -> None:
        response = client.post(USERS_URL, json={"name": "Ada", "email": email})

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "email"]
        assert user_count(db_session) == 0

    def test_email_of_maximum_length_is_accepted(
        self, client: TestClient, db_session: Session
    ) -> None:
        email = email_of_length(254)

        response = client.post(USERS_URL, json={"name": "Ada", "email": email})

        assert response.status_code == 201
        body = response.json()
        assert body["email"] == email
        assert stored_user_json(db_session, body["id"]) == body

    def test_too_long_email_returns_422(
        self, client: TestClient, db_session: Session
    ) -> None:
        response = client.post(
            USERS_URL, json={"name": "Ada", "email": email_of_length(255)}
        )

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "email"]
        assert user_count(db_session) == 0

    @pytest.mark.parametrize("name", ["", "   ", "\t\n"])
    def test_blank_name_returns_422(
        self, client: TestClient, db_session: Session, name: str
    ) -> None:
        response = client.post(
            USERS_URL, json={"name": name, "email": "ada@example.com"}
        )

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "name"]
        assert user_count(db_session) == 0

    def test_too_long_name_returns_422(
        self, client: TestClient, db_session: Session
    ) -> None:
        response = client.post(
            USERS_URL, json={"name": "a" * 101, "email": "ada@example.com"}
        )

        assert response.status_code == 422
        assert user_count(db_session) == 0

    @pytest.mark.parametrize("missing", ["name", "email"])
    def test_missing_field_returns_422(
        self, client: TestClient, db_session: Session, missing: str
    ) -> None:
        payload = {"name": "Ada", "email": "ada@example.com"}
        del payload[missing]

        response = client.post(USERS_URL, json=payload)

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", missing]
        assert user_count(db_session) == 0

    @pytest.mark.parametrize(
        "extra",
        [{"id": 99}, {"created_at": "2020-01-01T00:00:00Z"}, {"role": "admin"}],
    )
    def test_unknown_field_returns_422(
        self, client: TestClient, db_session: Session, extra: dict[str, object]
    ) -> None:
        payload = {"name": "Ada", "email": "ada@example.com", **extra}

        response = client.post(USERS_URL, json=payload)

        assert response.status_code == 422
        assert response.json()["detail"][0]["type"] == "extra_forbidden"
        assert user_count(db_session) == 0


class TestListUsers:
    def test_returns_users_ordered_by_id(
        self, client: TestClient, create_user: CreateUser
    ) -> None:
        users = [create_user() for _ in range(3)]

        response = client.get(USERS_URL)

        assert response.status_code == 200
        assert response.json() == [user_json(user) for user in users]

    def test_returns_empty_list(self, client: TestClient) -> None:
        response = client.get(USERS_URL)

        assert response.status_code == 200
        assert response.json() == []

    def test_applies_limit_and_offset(
        self, client: TestClient, create_user: CreateUser
    ) -> None:
        users = [create_user() for _ in range(5)]

        response = client.get(USERS_URL, params={"limit": 2, "offset": 1})

        assert response.status_code == 200
        assert [user["id"] for user in response.json()] == [
            users[1].id,
            users[2].id,
        ]

    def test_default_limit_is_20(
        self, client: TestClient, create_user: CreateUser
    ) -> None:
        for _ in range(21):
            create_user()

        response = client.get(USERS_URL)

        assert response.status_code == 200
        assert len(response.json()) == 20

    def test_offset_past_the_end_returns_empty_list(
        self, client: TestClient, create_user: CreateUser
    ) -> None:
        create_user()

        response = client.get(USERS_URL, params={"offset": 5})

        assert response.status_code == 200
        assert response.json() == []

    @pytest.mark.parametrize(
        "params",
        [
            {"limit": 0},
            {"limit": 101},
            {"limit": -1},
            {"limit": "abc"},
            {"offset": -1},
            {"offset": "abc"},
        ],
    )
    def test_invalid_pagination_returns_422(
        self, client: TestClient, params: dict[str, object]
    ) -> None:
        response = client.get(USERS_URL, params=params)

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["query", *params]

    @pytest.mark.parametrize(
        "params", [{"limt": 1}, {"page": 2}, {"status": "PENDING"}]
    )
    def test_unknown_query_parameter_returns_422(
        self, client: TestClient, create_user: CreateUser, params: dict[str, object]
    ) -> None:
        create_user()

        response = client.get(USERS_URL, params=params)

        assert response.status_code == 422
        error = response.json()["detail"][0]
        assert error["type"] == "extra_forbidden"
        assert error["loc"] == ["query", *params]


class TestGetUser:
    def test_returns_user(self, client: TestClient, create_user: CreateUser) -> None:
        user = create_user(name="Ada", email="ada@example.com")

        response = client.get(f"{USERS_URL}/{user.id}")

        assert response.status_code == 200
        assert response.json() == user_json(user)

    def test_missing_user_returns_404(self, client: TestClient) -> None:
        response = client.get(f"{USERS_URL}/999")

        assert response.status_code == 404
        assert response.json() == {"detail": "User 999 not found"}

    @pytest.mark.parametrize("user_id", ["abc", "0", "-1", str(2**31)])
    def test_invalid_id_returns_422(self, client: TestClient, user_id: str) -> None:
        response = client.get(f"{USERS_URL}/{user_id}")

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["path", "user_id"]


class TestUpdateUser:
    def test_updates_only_the_sent_fields(
        self, client: TestClient, db_session: Session, create_user: CreateUser
    ) -> None:
        user = create_user(name="Ada", email="ada@example.com")
        before = user_json(user)

        response = client.patch(
            f"{USERS_URL}/{user.id}", json={"name": "  Ada Lovelace  "}
        )

        assert response.status_code == 200
        assert response.json() == {**before, "name": "Ada Lovelace"}
        stored = fetch_user(db_session, user.id)
        assert stored is not None
        assert user_json(stored) == {**before, "name": "Ada Lovelace"}

    def test_updates_email_and_lowercases_it(
        self, client: TestClient, db_session: Session, create_user: CreateUser
    ) -> None:
        user = create_user(name="Ada", email="ada@example.com")

        response = client.patch(
            f"{USERS_URL}/{user.id}", json={"email": "Lovelace@Example.com"}
        )

        assert response.status_code == 200
        assert response.json()["email"] == "lovelace@example.com"
        assert response.json()["name"] == "Ada"
        stored = fetch_user(db_session, user.id)
        assert stored is not None
        assert stored.email == "lovelace@example.com"

    def test_empty_body_changes_nothing(
        self, client: TestClient, db_session: Session, create_user: CreateUser
    ) -> None:
        user = create_user()
        before = user_json(user)

        response = client.patch(f"{USERS_URL}/{user.id}", json={})

        assert response.status_code == 200
        assert response.json() == before
        stored = fetch_user(db_session, user.id)
        assert stored is not None
        assert user_json(stored) == before

    def test_keeping_own_email_is_allowed(
        self, client: TestClient, db_session: Session, create_user: CreateUser
    ) -> None:
        user = create_user(email="ada@example.com")
        before = user_json(user)

        response = client.patch(
            f"{USERS_URL}/{user.id}", json={"email": "ADA@example.com"}
        )

        assert response.status_code == 200
        assert response.json() == before
        assert stored_user_json(db_session, user.id) == before

    def test_user_deleted_during_the_update_returns_404(
        self,
        client: TestClient,
        db_session: Session,
        create_user: CreateUser,
        race_with_delete: RaceWithDelete,
    ) -> None:
        user = create_user()

        response = race_with_delete(
            User,
            user.id,
            lambda: client.patch(f"{USERS_URL}/{user.id}", json={"name": "New"}),
        )

        assert response.status_code == 404
        assert response.json() == {"detail": f"User {user.id} not found"}
        assert fetch_user(db_session, user.id) is None

    def test_missing_user_returns_404(self, client: TestClient) -> None:
        response = client.patch(f"{USERS_URL}/999", json={"name": "Ada"})

        assert response.status_code == 404
        assert response.json() == {"detail": "User 999 not found"}

    def test_duplicate_email_returns_409(
        self, client: TestClient, db_session: Session, create_user: CreateUser
    ) -> None:
        create_user(email="taken@example.com")
        user = create_user(email="ada@example.com")

        response = client.patch(
            f"{USERS_URL}/{user.id}", json={"email": "Taken@example.com"}
        )

        assert response.status_code == 409
        assert response.json() == {"detail": "A user with this email already exists"}
        stored = fetch_user(db_session, user.id)
        assert stored is not None
        assert stored.email == "ada@example.com"

    @pytest.mark.parametrize(
        ("payload", "field"),
        [
            ({"name": ""}, "name"),
            ({"name": "   "}, "name"),
            ({"name": None}, "name"),
            ({"name": "a" * 101}, "name"),
            ({"email": "not-an-email"}, "email"),
            ({"email": None}, "email"),
            ({"id": 5}, "id"),
            ({"created_at": "2020-01-01T00:00:00Z"}, "created_at"),
        ],
    )
    def test_invalid_data_returns_422(
        self,
        client: TestClient,
        db_session: Session,
        create_user: CreateUser,
        payload: dict[str, object],
        field: str,
    ) -> None:
        user = create_user(name="Ada", email="ada@example.com")
        before = user_json(user)

        response = client.patch(f"{USERS_URL}/{user.id}", json=payload)

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", field]
        stored = fetch_user(db_session, user.id)
        assert stored is not None
        assert user_json(stored) == before


class TestDeleteUser:
    def test_deletes_user(
        self, client: TestClient, db_session: Session, create_user: CreateUser
    ) -> None:
        user = create_user()
        user_id = user.id

        response = client.delete(f"{USERS_URL}/{user_id}")

        assert response.status_code == 204
        assert response.content == b""
        assert fetch_user(db_session, user_id) is None

    def test_keeps_assigned_tasks_and_unassigns_them(
        self,
        client: TestClient,
        db_session: Session,
        create_user: CreateUser,
        create_task: CreateTask,
    ) -> None:
        user = create_user()
        other_user = create_user()
        tasks = [create_task(assigned_user_id=user.id) for _ in range(2)]
        other_task = create_task(assigned_user_id=other_user.id)
        updated_before = {task.id: task.updated_at for task in tasks}

        response = client.delete(f"{USERS_URL}/{user.id}")

        assert response.status_code == 204
        for task in tasks:
            task_response = client.get(f"/api/v1/tasks/{task.id}")
            assert task_response.status_code == 200
            assert task_response.json()["assigned_user_id"] is None
            # Being unassigned is a change, so updated_at moves too.
            updated_after = datetime.fromisoformat(task_response.json()["updated_at"])
            assert updated_after > updated_before[task.id]
        db_session.expire_all()
        assert [db_session.get(Task, task.id).assigned_user_id for task in tasks] == [
            None,
            None,
        ]
        assert db_session.get(Task, other_task.id).assigned_user_id == other_user.id

    def test_missing_user_returns_404(self, client: TestClient) -> None:
        response = client.delete(f"{USERS_URL}/999")

        assert response.status_code == 404
        assert response.json() == {"detail": "User 999 not found"}

    def test_user_deleted_concurrently_returns_404(
        self,
        client: TestClient,
        db_session: Session,
        create_user: CreateUser,
        race_with_delete: RaceWithDelete,
    ) -> None:
        user = create_user()

        response = race_with_delete(
            User, user.id, lambda: client.delete(f"{USERS_URL}/{user.id}")
        )

        assert response.status_code == 404
        assert response.json() == {"detail": f"User {user.id} not found"}
        assert fetch_user(db_session, user.id) is None

    def test_deleting_twice_returns_404(
        self, client: TestClient, create_user: CreateUser
    ) -> None:
        user = create_user()
        client.delete(f"{USERS_URL}/{user.id}")

        response = client.delete(f"{USERS_URL}/{user.id}")

        assert response.status_code == 404
