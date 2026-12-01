"""Start the Medical Center Management System:  python run.py"""
import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    print("Medical Center Management System running at http://127.0.0.1:%d" % port)
    # threaded=True lets two browsers work at the same time (needed to show
    # the record lock); the reloader is off so the reminder job starts once.
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
