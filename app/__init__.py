"""Flask application factory for the simplified Medical Center web app."""
import os
from datetime import date, datetime, timedelta

import pymysql
from flask import Flask, flash, redirect, render_template, request, url_for

from . import db
from .config import Config


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    os.makedirs(app.config["OUTBOX_DIR"], exist_ok=True)

    app.teardown_appcontext(db.close_db)

    from . import routes
    routes.register(app)

    @app.template_filter("eur")
    def eur(val):
        if val is None:
            return "-"
        num = float(val)
        return ("-€{:,.2f}".format(-num)) if num < 0 else "€{:,.2f}".format(num)

    @app.template_filter("hm")
    def hm(val):
        if val is None:
            return ""
        if isinstance(val, timedelta):
            total = int(val.total_seconds())
            return "%02d:%02d" % ((total // 3600) % 24, (total % 3600) // 60)
        return val.strftime("%H:%M") if hasattr(val, "strftime") else str(val)[:5]

    @app.context_processor
    def inject_globals():
        return {"today": date.today().isoformat(), "now": datetime.now()}

    @app.errorhandler(pymysql.MySQLError)
    def handle_mysql_error(err):
        db.rollback()
        code = err.args[0] if err.args else None
        if code in (1045, 1698, 2002, 2003, 1049, 1146):
            return render_template(
                "error.html",
                title="Database Connection Problem",
                message="Could not connect to MySQL database '%s'. Make sure MySQL is running, "
                        "check .env, and run setup_db.py (or schema.sql + seed.sql)." % app.config["DB_NAME"],
                detail=str(err),
            ), 503
        msg = db.friendly_error(err)
        if msg and request.method == "POST":
            flash(msg, "error")
            return redirect(request.referrer or url_for("dashboard"))
        return render_template("error.html", title="Database Error", message=msg or str(err)), 500

    return app
