from alembic import context

from backend.core import Base
from backend.storage import Settings,engine_for


def migrate(connection):
    context.configure(connection=connection,target_metadata=[Base.metadata,Settings.metadata],
                      render_as_batch=connection.dialect.name=="sqlite")
    with context.begin_transaction():
        context.run_migrations()


injected = context.config.attributes.get("connection")
if injected is not None:
    migrate(injected)
else:
    with engine_for("operations.sqlite").begin() as connection:
        migrate(connection)
