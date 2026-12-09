"""Start the simplified Medical Center web app:  python3 run.py"""
import os

import pymysql

from app import create_app, db

app = create_app()


def check_database():
    try:
        conn = db.connect(app.config)
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM users")
        conn.close()
    except pymysql.MySQLError as err:
        print("\nWARNING — Could not reach MySQL database '%s': %s" % (app.config["DB_NAME"], err))
        print("Run `python3 setup_db.py` (or load schema.sql + seed.sql) and check .env.\n")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    check_database()
    print("Medical Center Management System running at http://127.0.0.1:%d" % port)
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
