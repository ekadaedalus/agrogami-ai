"""Run each storage test on SQLite and, when AGROGAMI_TEST_POSTGRES_URL is set, on PostgreSQL too.

Every PostgreSQL test gets its own new schema, dropped afterwards. Existing tables are never touched.
"""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from agrogami.storage import Store


@pytest.fixture
def postgres_url():
    configured = os.environ.get("AGROGAMI_TEST_POSTGRES_URL")
    if not configured:
        pytest.skip("not run on PostgreSQL: AGROGAMI_TEST_POSTGRES_URL is not set")
    url = make_url(configured).set(drivername="postgresql+psycopg")
    schema = f"agrogami_test_{uuid4().hex}"
    admin = create_engine(url)
    with admin.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {schema}"))
    yield url.update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(hide_password=False)
    with admin.begin() as connection:
        connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
    admin.dispose()


@pytest.fixture(params=["sqlite", "postgresql"])
def database_url(request, tmp_path):
    if request.param == "postgresql":
        return request.getfixturevalue("postgres_url")
    return f"sqlite:///{(tmp_path / 'storage.db').as_posix()}"


@pytest.fixture
def store(database_url):
    value = Store(database_url)
    yield value
    value.engine.dispose()
