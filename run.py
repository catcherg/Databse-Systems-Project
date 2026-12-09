"""Shortcut to start the web app:  python3 run.py  (or python3 app.py)"""
import os
from app import app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    print("Running at http://127.0.0.1:%d" % port)
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
