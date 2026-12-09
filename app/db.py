"""Simple MySQL helper using PyMySQL (plain SQL, no ORM)."""
import pymysql
from flask import current_app, g
from pymysql.cursors import DictCursor


def connect(config):
    return pymysql.connect(
        host=config["DB_HOST"],
        port=config["DB_PORT"],
        user=config["DB_USER"],
        password=config["DB_PASSWORD"],
        database=config["DB_NAME"],
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config)
    return g.db


def close_db(_error=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query(sql, params=()):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def query_one(sql, params=()):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute(sql, params=()):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return cur.lastrowid


def commit():
    get_db().commit()


def rollback():
    if "db" in g:
        g.db.rollback()


def friendly_error(err):
    """Turn MySQL trigger/constraint errors into readable messages."""
    code = err.args[0] if err.args else None
    msg = str(err.args[1]) if len(err.args) > 1 else str(err)
    if code == 1644:          # SIGNAL from one of our triggers
        return msg
    if code == 1062:          # UNIQUE or PRIMARY KEY duplicate
        return "That record already exists (duplicate entry)."
    if code == 3819:          # CHECK constraint
        return "Invalid value rejected by database constraint."
    if code in (1451, 1452):  # FOREIGN KEY
        return "Related record does not match or cannot be deleted."
    return None
