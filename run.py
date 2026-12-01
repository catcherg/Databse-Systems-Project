"""Start the Medical Center Management System:  python run.py"""
import os

import pymysql

from app import create_app, db

app = create_app()


def check_database():
    """Tell the person starting the app straight away if MySQL is not usable."""
    try:
        connection = db.connect(app.config)
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) AS n FROM app_user")
        connection.close()
    except pymysql.MySQLError as error:
        title, message = db.connection_problem(error, app.config) or (
            "The database reported a problem", str(error))
        print("\nWARNING - %s.\n%s\n" % (title, message))

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    check_database()
    print("Medical Center Management System running at http://127.0.0.1:%d" % port)
    # threaded=True lets two browsers work at the same time (needed to show
    # the record lock); the reloader is off so the reminder job starts once.
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
