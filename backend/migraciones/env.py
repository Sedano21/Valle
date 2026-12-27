from alembic import context

import app.modelos  # noqa: F401  registra las tablas
from app.db import Base, engine

with engine.connect() as conexion:
    context.configure(connection=conexion, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
