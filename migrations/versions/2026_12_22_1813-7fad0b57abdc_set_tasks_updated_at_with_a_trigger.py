"""set tasks updated_at with a trigger

Revision ID: 7fad0b57abdc
Revises: 5d3f86931533
Create Date: 2026-12-22 18:13:05.401342

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7fad0b57abdc"
down_revision: str | Sequence[str] | None = "5d3f86931533"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Keeps updated_at correct for every write, including the rows changed by
    # ON DELETE SET NULL, which never pass through the ORM.
    op.execute(
        """
        CREATE FUNCTION set_updated_at() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            NEW.updated_at := now();
            RETURN NEW;
        END;
        $$
        """
    )
    # WHEN skips updates that change nothing, so updated_at only moves when a
    # value really changes.
    op.execute(
        """
        CREATE TRIGGER tasks_set_updated_at
        BEFORE UPDATE ON tasks
        FOR EACH ROW
        WHEN (OLD.* IS DISTINCT FROM NEW.*)
        EXECUTE FUNCTION set_updated_at()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER tasks_set_updated_at ON tasks")
    op.execute("DROP FUNCTION set_updated_at()")
