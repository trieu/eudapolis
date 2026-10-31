"""Database engine and request-scoped session helpers."""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://eudapolis:eudapolis-dev-only@127.0.0.1:5601/eudapolis"
)
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    """Yield a database session and close it after the request."""
    with SessionLocal() as db:
        yield db
