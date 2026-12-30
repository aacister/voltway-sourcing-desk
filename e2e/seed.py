"""Rebuilds the database that DATABASE_URL names, for the end-to-end tests. Creates no sign-ins."""

from backend.database import create_database, database_url
from backend.seed import rebuild

if __name__ == "__main__":
    rebuild(create_database(database_url()))
