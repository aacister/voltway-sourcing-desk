"""Rebuilds the database that DATABASE_URL names, for the end-to-end tests. Creates no sign-ins."""

from backend.database import create_database, database_url
from backend.seed import rebuild
from backend.tests.held_out import HELD_OUT

if __name__ == "__main__":
    rebuild(create_database(database_url()), HELD_OUT)
