from pathlib import Path

from alembic.config import Config
from sqlalchemy import Connection

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def alembic_config(connection: Connection) -> Config:
    """Alembic config that runs migrations on the given connection."""
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.attributes["connection"] = connection
    return config
