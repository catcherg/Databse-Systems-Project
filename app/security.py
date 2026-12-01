"""Authentication, role-based access control and CSRF protection."""
import secrets
import time
from functools import wraps

from flask import abort, flash, g, redirect, request, session, url_for

from . import locks
from .db import commit, execute, query, query_one
from .services import get_int_setting

PASSWORD_METHOD = "pbkdf2:sha256:600000"


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def has_perm(*codes):
    """True if the current user has at least one of the permissions."""
    return any(code in g.perms for code in codes)


def require(*codes):
    """View decorator: the user must be signed in and hold at least one of
    the listed permissions (no codes = any signed-in user)."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
            if codes and not has_perm(*codes):
                execute("INSERT INTO audit_log (user_id, entity, action, new_value) "
                        "VALUES (%s, 'ACCESS', 'DENIED', JSON_OBJECT('path', %s))",
                        (g.user["user_id"], request.path))
                commit()
                abort(403)
            return view(*args, **kwargs)
        return wrapper
    return decorator


def load_current_user():
    """Runs before every request: who is signed in and what may they do?"""
    g.user = None
    g.perms = set()
    if request.endpoint == "static":
        return

    user_id = session.get("user_id")
    if user_id:
        timeout = get_int_setting("session_timeout_minutes", 30) * 60
        if time.time() - session.get("last_seen", 0) > timeout:
            # the editing session has ended: release its locks
            locks.release_all(user_id)
            commit()
            session.clear()
            flash("You were signed out after a period of inactivity.", "info")
        else:
            user = query_one(
                "SELECT u.user_id, u.username, u.full_name, u.email, u.role_id, "
                "       r.code AS role_code, r.name AS role_name, "
                "       s.specialist_id, s.specialty_id, sp.name AS specialty_name "
                "FROM app_user u "
                "JOIN role r ON r.role_id = u.role_id "
                "LEFT JOIN specialist s ON s.user_id = u.user_id "
                "LEFT JOIN specialty sp ON sp.specialty_id = s.specialty_id "
                "WHERE u.user_id = %s AND u.is_active", (user_id,))
            if user is None:                      # account was deactivated
                session.clear()
            else:
                g.user = user
                g.perms = {row["code"] for row in query(
                    "SELECT p.code FROM role_permission rp "
                    "JOIN permission p ON p.permission_id = rp.permission_id "
                    "WHERE rp.role_id = %s", (user["role_id"],))}
                session["last_seen"] = time.time()

    # CSRF: every POST must carry the token that was put into the form
    if request.method == "POST":
        expected = session.get("csrf_token")
        sent = request.form.get("csrf_token", "")
        if not expected or not secrets.compare_digest(expected, sent):
            abort(400, description="The form has expired. Go back, reload the page and try again.")
