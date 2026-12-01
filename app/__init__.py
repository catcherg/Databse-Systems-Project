"""Application factory for the Medical Center Management System."""
import json
import os
from datetime import date, datetime

import pymysql
from flask import Flask, flash, g, redirect, render_template, request, url_for

from . import db, locks, reminders, security, services
from .config import Config


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    os.makedirs(app.config["OUTBOX_DIR"], exist_ok=True)

    app.teardown_appcontext(db.close_db)
    app.before_request(security.load_current_user)

    from .blueprints import (admin, appointments, auth, cases, finance, main, patients,
                             reports)
    for module in (auth, main, patients, cases, appointments, finance, reports, admin):
        app.register_blueprint(module.bp)

    register_template_helpers(app)
    register_error_handlers(app)
    app.cli.add_command(reminders.send_reminders_command)

    if app.config["REMINDER_INTERVAL_SECONDS"] > 0 and not app.config["TESTING"]:
        reminders.start_background_job(app)
    return app


def register_template_helpers(app):
    # globals (not just context) so that macros can use them too
    app.jinja_env.globals.update(csrf_token=security.csrf_token, has_perm=security.has_perm)
    @app.context_processor
    def inject():
        return {
            "current_user": g.get("user"),
            "center_name": services.get_setting("center_name", "Medical Center")
                           if g.get("user") else "Medical Center",
            "today": date.today(),
            "now": datetime.now(),
        }

    @app.template_filter("money")
    def money(value):
        return services.fmt_money(value)

    @app.template_filter("dmy")
    def dmy(value):
        if not value:
            return "-"
        return value.strftime("%d/%m/%Y")

    @app.template_filter("dmyhm")
    def dmyhm(value):
        if not value:
            return "-"
        return value.strftime("%d/%m/%Y %H:%M")

    @app.template_filter("hm")
    def hm(value):
        return value.strftime("%H:%M") if value else "-"

    @app.template_filter("jsonobj")
    def jsonobj(value):
        """Audit values arrive from MySQL as JSON text."""
        if isinstance(value, (bytes, str)):
            try:
                return json.loads(value)
            except ValueError:
                return value
        return value

    @app.template_filter("label")
    def label(value):
        """IN_TREATMENT -> In treatment"""
        if not value:
            return "-"
        if value in ("SMS", "PDF"):
            return value
        return str(value).replace("_", " ").capitalize()


def register_error_handlers(app):
    def back():
        return redirect(request.referrer or url_for("main.dashboard"))

    @app.errorhandler(services.FormError)
    def form_error(error):
        db.rollback()
        flash(str(error), "error")
        return back()

    @app.errorhandler(locks.LockError)
    def lock_error(error):
        db.rollback()
        flash(str(error), "error")
        return redirect(url_for("patients.view", patient_id=error.patient_id))

    @app.errorhandler(pymysql.MySQLError)
    def database_error(error):
        # Constraints and triggers are the last line of defence; when one of
        # them rejects a change, show its message instead of a crash page.
        problem = db.connection_problem(error, app.config)
        if problem:
            app.logger.error("Database not available: %s", error)
            return render_template("error.html", code=503, title=problem[0],
                                   message=problem[1]), 503
        message = db.friendly_db_error(error)
        db.rollback()
        if message is None or request.method != "POST":
            app.logger.exception("Database error")
            return render_template("error.html", code=500, title="Something went wrong",
                                   message="The database reported an unexpected error."), 500
        flash(message, "error")
        return back()

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, title="Request not accepted",
                               message=error.description), 400

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("error.html", code=403, title="Access denied",
                               message="Your role does not have permission to open this page "
                                       "or perform this action."), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, title="Not found",
                               message="The page or record you asked for does not exist."), 404

    @app.errorhandler(413)
    def too_large(_error):
        flash("The file is too large (maximum 10 MB).", "error")
        return back()
