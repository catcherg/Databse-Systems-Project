"""Load database/schema.sql and database/seed.sql into MySQL:  python3 setup_db.py"""
import getpass
import os
import shutil
import sys

import pymysql

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_DIR = os.path.join(BASE_DIR, "database")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")


def load_env():
    path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def split_sql(text):
    delimiter = ";"
    buf = []
    for raw in text.splitlines():
        line = raw.rstrip()
        s = line.strip()
        if not buf and (not s or s.startswith("--")):
            continue
        if s.upper().startswith("DELIMITER "):
            delimiter = s.split(None, 1)[1]
            continue
        if s.endswith(delimiter):
            buf.append(line[:line.rfind(delimiter)])
            stmt = "\n".join(buf).strip()
            buf = []
            if stmt:
                yield stmt
        else:
            buf.append(line)
    if buf:
        stmt = "\n".join(buf).strip()
        if stmt:
            yield stmt


def run_sql_file(conn, path):
    with open(path, encoding="utf-8") as f:
        stmts = list(split_sql(f.read()))
    with conn.cursor() as cur:
        for stmt in stmts:
            cur.execute(stmt)
    conn.commit()
    return len(stmts)


def save_password(pw):
    env_path = os.path.join(BASE_DIR, ".env")
    lines = open(env_path, encoding="utf-8").read().splitlines() if os.path.exists(env_path) else []
    for i, line in enumerate(lines):
        if line.startswith("DB_PASSWORD="):
            lines[i] = "DB_PASSWORD=" + pw
            break
    else:
        lines.append("DB_PASSWORD=" + pw)
    with open(env_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.environ["DB_PASSWORD"] = pw


def main():
    load_env()
    host = os.environ.get("DB_HOST", "127.0.0.1")
    port = int(os.environ.get("DB_PORT", "3306"))
    user = os.environ.get("DB_USER", "root")

    for attempt in range(3):
        pw = os.environ.get("DB_PASSWORD", "")
        try:
            conn = pymysql.connect(host=host, port=port, user=user, password=pw, charset="utf8mb4")
            break
        except pymysql.err.OperationalError as err:
            if err.args[0] in (1045, 1698) and sys.stdin.isatty() and attempt < 2:
                save_password(getpass.getpass("MySQL password for '%s': " % user))
                continue
            print("Could not connect to MySQL:", err, file=sys.stderr)
            sys.exit(1)

    n1 = run_sql_file(conn, os.path.join(DATABASE_DIR, "schema.sql"))
    n2 = run_sql_file(conn, os.path.join(DATABASE_DIR, "seed.sql"))
    conn.close()

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    demo_dir = os.path.join(DATABASE_DIR, "sample_files", "for_demo")
    for src, dst in [("sample_xray.png", "xray_teeth.png"), ("sample_foot_photo.png", "foot_photo.png")]:
        sp = os.path.join(demo_dir, src)
        if os.path.exists(sp):
            shutil.copyfile(sp, os.path.join(UPLOAD_DIR, dst))

    print("Loaded schema.sql (%d statements) and seed.sql (%d statements)." % (n1, n2))
    print("Start the app with:  python3 app.py")


if __name__ == "__main__":
    main()
