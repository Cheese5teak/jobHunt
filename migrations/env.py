from alembic import context

from app.database import create_db_engine
from app.settings import Settings


def migrate() -> None:
    engine = create_db_engine(Settings())
    try:
        with engine.connect() as connection:
            context.configure(connection=connection)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


migrate()
