from alembic import context

from app.core.config import Settings
from app.db.models import Base
from app.db.session import configure_sessions


def run():
    if context.is_offline_mode():
        context.configure(dialect_name="postgresql", target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
        return

    factory = configure_sessions(Settings())
    if factory is None:
        raise RuntimeError("A PostgreSQL DATABASE_URL is required")
    engine = factory.kw["bind"]
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run()
