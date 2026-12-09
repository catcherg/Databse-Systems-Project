"""Create the database, load schema.sql and seed.sql, copy the sample files.

    python setup_db.py      create (or reset) the database with the sample data

Connection settings come from .env (see .env.example). If MySQL refuses the
password, the script asks for it and saves it in .env.
"""
import getpass
import os
import shutil
import sys

import pymysql

from app.config import BASE_DIR, Config, local_utc_offset

DATABASE_DIR = os.path.join(BASE_DIR, "database")


def strip_trailing_comment(line):
    """Remove a '-- comment' at the end of a line, ignoring '--' inside quotes."""
    in_quote = False
    for index, char in enumerate(line):
        if char == "'":
            in_quote = not in_quote
        elif not in_quote and line.startswith("-- ", index):
            return line[:index]
    return line


def split_sql(text):
    """Split a .sql script into statements, honouring DELIMITER lines.

    The mysql command-line client understands DELIMITER; a Python driver
    does not, so we do the same job here. A statement ends when a line
    ends with the current delimiter.
    """
    delimiter = ";"
    buffer = []
    for raw in text.splitlines():
        line = strip_trailing_comment(raw).rstrip()
        stripped = line.strip()
        if not buffer and (not stripped or stripped.startswith("--")):
            continue
        if stripped.upper().startswith("DELIMITER "):
            delimiter = stripped.split(None, 1)[1]
            continue
        if stripped.endswith(delimiter):
            buffer.append(line[: line.rfind(delimiter)])
            statement = "\n".join(buffer).strip()
            buffer = []
            if statement:
                yield statement
        else:
            buffer.append(line)
    statement = "\n".join(buffer).strip()
    if statement:
        yield statement


def run_sql_file(connection, path):
    with open(path, encoding="utf-8") as handle:
        statements = list(split_sql(handle.read()))
    with connection.cursor() as cursor:
        for statement in statements:
            try:
                cursor.execute(statement)
            except pymysql.MySQLError:
                print("\nFailed statement:\n" + statement[:600], file=sys.stderr)
                raise
    connection.commit()
    return len(statements)


def copy_sample_files(upload_dir):
    """Copy demo X-ray and foot images to match seed.sql attachment paths."""
    source = os.path.join(DATABASE_DIR, "sample_files", "for_demo")
    os.makedirs(upload_dir, exist_ok=True)
    mapping = {
        "sample_xray.png": "xray_teeth.png",
        "sample_foot_photo.png": "foot_photo.png",
    }
    count = 0
    for src_name, dst_name in mapping.items():
        src_path = os.path.join(source, src_name)
        if os.path.exists(src_path):
            shutil.copyfile(src_path, os.path.join(upload_dir, dst_name))
            count += 1
    return count


def build_database(db_name=None, seed=True, upload_dir=None, verbose=True):
    db_name = db_name or Config.DB_NAME
    server = pymysql.connect(host=Config.DB_HOST, port=Config.DB_PORT, user=Config.DB_USER,
                             password=Config.DB_PASSWORD, charset="utf8mb4")
    with server.cursor() as cursor:
        cursor.execute("DROP DATABASE IF EXISTS `%s`" % db_name)
        cursor.execute("CREATE DATABASE `%s` CHARACTER SET utf8mb4 "
                       "COLLATE utf8mb4_unicode_ci" % db_name)
    server.close()

    connection = pymysql.connect(host=Config.DB_HOST, port=Config.DB_PORT, user=Config.DB_USER,
                                 password=Config.DB_PASSWORD, database=db_name,
                                 charset="utf8mb4")
    with connection.cursor() as cursor:
        cursor.execute("SET time_zone = %s", (local_utc_offset(),))
    try:
        count = run_sql_file(connection, os.path.join(DATABASE_DIR, "schema.sql"))
        if verbose:
            print("schema.sql  loaded (%d statements)" % count)
        if seed:
            count = run_sql_file(connection, os.path.join(DATABASE_DIR, "seed.sql"))
            if verbose:
                print("seed.sql    loaded (%d statements)" % count)
            copied = copy_sample_files(upload_dir or Config.UPLOAD_DIR)
            if verbose:
                print("sample attachments copied: %d" % copied)
    finally:
        connection.close()


def save_password(password, env_path=None):
    """Store the MySQL password in .env (created from .env.example if needed)."""
    env_path = env_path or os.path.join(BASE_DIR, ".env")
    if not os.path.exists(env_path):
        shutil.copyfile(os.path.join(BASE_DIR, ".env.example"), env_path)
    with open(env_path, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    for index, line in enumerate(lines):
        if line.startswith("DB_PASSWORD="):
            lines[index] = "DB_PASSWORD=" + password
            break
    else:
        lines.append("DB_PASSWORD=" + password)
    with open(env_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    Config.DB_PASSWORD = password


def main():
    for attempt in range(4):
        try:
            build_database()
            break
        except pymysql.err.OperationalError as error:
            refused = error.args[0] in (1045, 1698)
            if refused and sys.stdin.isatty() and attempt < 3:
                # MySQL has a password that .env does not know yet: ask for it once
                print("\nMySQL refused the login for user '%s' (the password in .env is "
                      "missing or wrong)." % Config.DB_USER)
                save_password(getpass.getpass(
                    "MySQL password for '%s' (not shown while you type): " % Config.DB_USER))
                continue
            print("\nCould not connect to MySQL: %s" % (error,), file=sys.stderr)
            print("Check that the MySQL server is running and that DB_USER / DB_PASSWORD "
                  "in .env are correct.", file=sys.stderr)
            sys.exit(1)
    print("\nDatabase '%s' is ready. Start the app with:  python3 run.py" % Config.DB_NAME)
    print("Demo logins (password demo1234): admin, reception, finance, brown, wilson, garcia")


if __name__ == "__main__":
    main()
