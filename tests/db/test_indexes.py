from sqlalchemy import Engine, inspect


def test_task_foreign_key_and_filter_columns_are_indexed(engine: Engine) -> None:
    indexes = {
        index["name"]: index["column_names"]
        for index in inspect(engine).get_indexes("tasks")
    }

    assert indexes == {
        "ix_tasks_assigned_user_id": ["assigned_user_id"],
        "ix_tasks_priority": ["priority"],
        "ix_tasks_status": ["status"],
    }
