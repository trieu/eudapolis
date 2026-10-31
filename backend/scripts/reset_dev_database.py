"""Recreate the explicitly selected local Compose development database."""

import argparse

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url


def reset_database(database_url, expected_database, expected_user):
    """Recreate the explicitly approved local PostgreSQL database."""
    url = make_url(database_url)
    if (url.drivername != "postgresql+psycopg" or url.host not in ("localhost", "127.0.0.1")
            or url.port != 5601 or url.query or not url.database or url.database in ("postgres", "template0", "template1")
            or url.database != expected_database or url.username != expected_user):
        raise ValueError("DATABASE_URL must target the local Compose database and its configured user on port 5601")
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            name = connection.dialect.identifier_preparer.quote(url.database)
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
            connection.exec_driver_sql(f"CREATE DATABASE {name}")
    finally:
        admin.dispose()


def main():
    """Parse reset arguments and rebuild the local database schema."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--user", required=True)
    args = parser.parse_args()
    load_dotenv(".env", override=False)
    from backend.utils.database import DATABASE_URL, engine
    from backend.models.base import Base

    print(f"Recreating development database {args.database!r} on 127.0.0.1:5601.", flush=True)
    reset_database(DATABASE_URL, args.database, args.user)
    Base.metadata.create_all(engine)
    engine.dispose()
    print("Empty development database schema created.", flush=True)


if __name__ == "__main__":
    main()
