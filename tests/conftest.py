"""Test setup: every test module gets a freshly built copy of the database
(schema.sql + seed.sql) called <DB_NAME>_test, so the real data is untouched."""
import os
import sys

import pymysql
import pytest
from pymysql.cursors import DictCursor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app                      # noqa: E402
from app.config import Config, local_utc_offset  # noqa: E402
from setup_db import build_database             # noqa: E402

TEST_DB = Config.DB_NAME + "_test"
PASSWORD = "demo1234"


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    uploads = tmp_path_factory.mktemp("uploads")
    outbox = tmp_path_factory.mktemp("outbox")
    build_database(TEST_DB, upload_dir=str(uploads), verbose=False)
    return create_app({"TESTING": True, "DB_NAME": TEST_DB, "UPLOAD_DIR": str(uploads),
                       "OUTBOX_DIR": str(outbox), "REMINDER_INTERVAL_SECONDS": 0})


class Browser:
    """One signed-in user (its own cookie jar), like one browser window."""

    def __init__(self, app, username=None):
        self.client = app.test_client()
        if username:
            self.login(username)

    def token(self):
        with self.client.session_transaction() as session:
            token = session.get("csrf_token")
        if token is None:
            self.client.get("/login")
            with self.client.session_transaction() as session:
                token = session.get("csrf_token")
        return token

    def login(self, username, password=PASSWORD):
        return self.post("/login", {"username": username, "password": password})

    def get(self, url, follow=True):
        return self.client.get(url, follow_redirects=follow)

    def post(self, url, data=None, follow=True, **kwargs):
        data = dict(data or {})
        data["csrf_token"] = self.token()
        return self.client.post(url, data=data, follow_redirects=follow, **kwargs)

    def text(self, url):
        return self.get(url).get_data(as_text=True)


@pytest.fixture
def browser(app):
    return lambda username=None: Browser(app, username)


@pytest.fixture
def db(app):
    """Direct SQL access to the test database: db(sql, params) -> rows."""
    connection = pymysql.connect(host=Config.DB_HOST, port=Config.DB_PORT, user=Config.DB_USER,
                                 password=Config.DB_PASSWORD, database=TEST_DB,
                                 cursorclass=DictCursor, autocommit=True)

    with connection.cursor() as cursor:
        cursor.execute("SET time_zone = %s", (local_utc_offset(),))

    def run(sql, params=()):
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            return list(cursor.fetchall())

    yield run
    connection.close()
