"""Declarative base for all SQLAlchemy models.

Every model in src/tradingtool/models/ subclasses Base. The base is
imported by alembic/env.py to drive autogeneration.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
