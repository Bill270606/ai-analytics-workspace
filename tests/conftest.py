"""Shared test fixtures."""

import pytest

from db.connection import get_connection, init_db


@pytest.fixture
def db_path(tmp_path):
    """A fresh, empty database in a temporary folder for each test."""
    return init_db(tmp_path / "test.db")


@pytest.fixture
def conn(db_path):
    with get_connection(db_path) as connection:
        yield connection
