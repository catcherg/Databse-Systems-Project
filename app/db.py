"""Database access: one MySQL connection per web request, plain SQL.

Every request works inside ONE transaction. A view calls commit() when
all of its statements have succeeded; if anything fails first, the
connection is closed without a commit and MySQL rolls everything back.
"""
import pymysql
from flask import current_app, g, session
from pymysql.cursors import DictCursor

from .config import local_utc_offset


def connect(config):
    connection = pymysql.connect(
        host=config["DB_HOST"], port=config["DB_PORT"], user=config["DB_USER"],
        password=config["DB_PASSWORD"], database=config["DB_NAME"],
        charset="utf8mb4", cursorclass=DictCursor, autocommit=False)
    with connection.cursor() as cursor:
        # READ COMMITTED: every statement sees the latest committed data,
        # which is what lock checks and financial totals need.
        cursor.execute("SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED")
        cursor.execute("SET time_zone = %s", (local_utc_offset(),))
    return connection


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config)
        set_audit_user(session.get("user_id"))
    return g.db


def set_audit_user(user_id):
    """Tell the audit triggers who is making the changes on this connection."""
    with get_db().cursor() as cursor:
        cursor.execute("SET @app_user_id = %s", (user_id,))


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()          # anything not committed is rolled back


def query(sql, params=()):
    """Run a SELECT and return a list of dict rows."""
    with get_db().cursor() as cursor:
        cursor.execute(sql, params)
        return list(cursor.fetchall())


def query_one(sql, params=()):
    """Run a SELECT and return the first row (or None)."""
    with get_db().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()


def execute(sql, params=()):
    """Run INSERT/UPDATE/DELETE; return the new AUTO_INCREMENT id (if any)."""
    with get_db().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.lastrowid


def execute_count(sql, params=()):
    """Run INSERT/UPDATE/DELETE; return the number of affected rows."""
    with get_db().cursor() as cursor:
        return cursor.execute(sql, params)


def commit():
    get_db().commit()


def rollback():
    if "db" in g:
        g.db.rollback()


def friendly_db_error(error):
    """Turn a MySQL error raised by a constraint or trigger into a message
    for the user. Returns None for errors that are real bugs."""
    code = error.args[0] if error.args else None
    text = str(error.args[1]) if len(error.args) > 1 else ""
    if code == 1644:                 # SIGNAL from a trigger / procedure
        return text
    if code == 3819:                 # CHECK constraint
        return "The database rejected this value (%s)." % text
    if code == 1062:                 # UNIQUE key
        return "This value already exists and must be unique (%s)." % text
    if code in (1451, 1452):         # FOREIGN KEY
        return "This record is linked to other records, so the change is not allowed."
    if code == 1406:
        return "One of the values is too long."
    if code in (1205, 1213):         # lock wait timeout / deadlock
        return "Another user was saving at the same moment. Please try again."
    return None
