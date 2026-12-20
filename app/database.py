from pathlib import Path
import sqlite3

from sqlalchemy import Engine, create_engine, event

from app.settings import Settings


def _configure(connection: sqlite3.Connection, _record) -> None:
    connection.execute("PRAGMA foreign_keys=ON")


def create_db_engine(settings: Settings) -> Engine:
    url = settings.sqlite_url
    Path(url.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, hide_parameters=True)
    event.listen(engine, "connect", _configure)
    return engine
