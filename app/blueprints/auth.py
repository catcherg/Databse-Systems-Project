"""Sign in / sign out."""
import time

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from .. import locks
from ..db import commit, execute, query_one, set_audit_user
from ..security import require

bp = Blueprint("auth", __name__)


def safe_next(target):
    """Only allow redirects to pages of this application."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("main.dashboard")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        username = (request.form.get("username") or "").strip().lower()
        password = request.form.get("password") or ""
        user = query_one("SELECT user_id, password_hash, is_active FROM app_user "
                         "WHERE username = %s", (username,))
        if user and user["is_active"] and check_password_hash(user["password_hash"], password):
            target = safe_next(request.form.get("next"))
            session.clear()                       # new session id content after login
            session["user_id"] = user["user_id"]
            session["last_seen"] = time.time()
            set_audit_user(user["user_id"])
            execute("UPDATE app_user SET last_login_at = NOW() WHERE user_id = %s",
                    (user["user_id"],))
            execute("INSERT INTO audit_log (user_id, entity, entity_id, action) "
                    "VALUES (%s, 'SESSION', %s, 'LOGIN')", (user["user_id"], user["user_id"]))
            commit()
            return redirect(target)
        # same message for unknown user and wrong password
        execute("INSERT INTO audit_log (user_id, entity, action, new_value) "
                "VALUES (%s, 'SESSION', 'LOGIN_FAILED', JSON_OBJECT('username', %s))",
                (user["user_id"] if user else None, username[:40]))
        commit()
        flash("Incorrect username or password.", "error")
    return render_template("login.html", next=request.values.get("next", ""))


@bp.route("/logout", methods=["POST"])
@require()
def logout():
    released = locks.release_all(g.user["user_id"])
    execute("INSERT INTO audit_log (user_id, entity, entity_id, action) "
            "VALUES (%s, 'SESSION', %s, 'LOGOUT')", (g.user["user_id"], g.user["user_id"]))
    commit()
    session.clear()
    flash("You have signed out." + (" %d record lock(s) released." % released if released else ""),
          "info")
    return redirect(url_for("auth.login"))
