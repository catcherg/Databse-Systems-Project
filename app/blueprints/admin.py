"""Administration: users, roles and permissions, settings, organisation
(departments, specialties, clinical templates, rooms), locks, audit trail."""
import json
import re
from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from .. import locks
from ..db import commit, execute, query, query_one
from ..security import PASSWORD_METHOD, require
from ..services import (FormError, audit, form_choice, form_email, form_int, form_phone,
                        form_text)
from .cases import TEETH

bp = Blueprint("admin", __name__, url_prefix="/admin")

FIELD_TYPES = ("TEXT", "TEXTAREA", "NUMBER", "SELECT", "CHECKBOX", "TOOTH_CHART", "FOOT_CHART")


# ------------------------------------------------------------------ users

def read_password():
    password = request.form.get("password") or ""
    if len(password) < 8:
        raise FormError("The password must be at least 8 characters long.")
    return generate_password_hash(password, method=PASSWORD_METHOD)


def ensure_specialist_profile(user_id, role_id):
    """A user with the Specialist role needs a specialist profile."""
    role = query_one("SELECT code FROM role WHERE role_id = %s", (role_id,))
    if role is None:
        raise FormError("Choose a role.")
    if role["code"] != "SPECIALIST":
        return
    if query_one("SELECT 1 AS x FROM specialist WHERE user_id = %s", (user_id,)):
        return
    specialty_id = form_int("specialty_id", "Specialty (required for specialists)")
    license_number = form_text("license_number", "License number (required for specialists)",
                               max_len=40)
    if not query_one("SELECT 1 AS x FROM specialty WHERE specialty_id = %s AND is_active",
                     (specialty_id,)):
        raise FormError("Choose a specialty.")
    rule = query_one("SELECT rule_id FROM payment_rule WHERE is_active ORDER BY rule_id LIMIT 1")
    if rule is None:
        raise FormError("Create a payment rule before adding specialists.")
    execute("INSERT INTO specialist (user_id, specialty_id, license_number, payment_rule_id) "
            "VALUES (%s, %s, %s, %s)", (user_id, specialty_id, license_number, rule["rule_id"]))


@bp.route("/users")
@require("user.manage")
def users():
    rows = query(
        "SELECT u.*, r.name AS role_name, sp.name AS specialty_name, s.license_number "
        "FROM app_user u JOIN role r ON r.role_id = u.role_id "
        "LEFT JOIN specialist s ON s.user_id = u.user_id "
        "LEFT JOIN specialty sp ON sp.specialty_id = s.specialty_id ORDER BY u.full_name")
    return render_template(
        "admin/users.html", users=rows, roles=query("SELECT * FROM role ORDER BY role_id"),
        specialties=query("SELECT * FROM specialty WHERE is_active ORDER BY name"))


@bp.route("/users/new", methods=["POST"])
@require("user.manage")
def new_user():
    username = form_text("username", "Username", max_len=40).lower()
    if not re.match(r"^[a-z][a-z0-9._-]{2,39}$", username):
        raise FormError("The username must start with a letter and use 3-40 letters, digits, "
                        "dots, dashes or underscores.")
    full_name = form_text("full_name", "Full name", max_len=100)
    email = form_email("email", "Email")
    role_id = form_int("role_id", "Role")
    password_hash = read_password()
    if query_one("SELECT 1 AS x FROM app_user WHERE username = %s OR email = %s", (username, email)):
        raise FormError("That username or email address is already in use.")
    user_id = execute("INSERT INTO app_user (username, password_hash, full_name, email, role_id) "
                      "VALUES (%s, %s, %s, %s, %s)", (username, password_hash, full_name, email, role_id))
    ensure_specialist_profile(user_id, role_id)
    audit("USER", user_id, "CREATE", new={"username": username, "role_id": role_id})
    commit()
    flash("User %s created." % username, "success")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/update", methods=["POST"])
@require("user.manage")
def update_user(user_id):
    old = query_one("SELECT * FROM app_user WHERE user_id = %s FOR UPDATE", (user_id,))
    if old is None:
        abort(404)
    full_name = form_text("full_name", "Full name", max_len=100)
    email = form_email("email", "Email")
    role_id = form_int("role_id", "Role")
    active = 1 if request.form.get("is_active") else 0
    if user_id == g.user["user_id"] and (not active or role_id != old["role_id"]):
        raise FormError("You cannot deactivate your own account or change your own role.")
    execute("UPDATE app_user SET full_name = %s, email = %s, role_id = %s, is_active = %s "
            "WHERE user_id = %s", (full_name, email, role_id, active, user_id))
    ensure_specialist_profile(user_id, role_id)
    if not active:
        locks.release_all(user_id)                  # a deactivated user holds no locks
    audit("USER", user_id, "UPDATE",
          old={"full_name": old["full_name"], "email": old["email"], "role_id": old["role_id"],
               "is_active": old["is_active"]},
          new={"full_name": full_name, "email": email, "role_id": role_id, "is_active": active})
    commit()
    flash("User saved.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/password", methods=["POST"])
@require("user.manage")
def reset_password(user_id):
    if not query_one("SELECT 1 AS x FROM app_user WHERE user_id = %s", (user_id,)):
        abort(404)
    execute("UPDATE app_user SET password_hash = %s WHERE user_id = %s",
            (read_password(), user_id))
    audit("USER", user_id, "PASSWORD_RESET")
    commit()
    flash("Password changed.", "success")
    return redirect(url_for("admin.users"))


# -------------------------------------------------- roles and permissions

@bp.route("/roles")
@require("role.manage")
def roles():
    granted = {(row["role_id"], row["permission_id"])
               for row in query("SELECT role_id, permission_id FROM role_permission")}
    return render_template("admin/roles.html", granted=granted,
                           roles=query("SELECT * FROM role ORDER BY role_id"),
                           permissions=query("SELECT * FROM permission ORDER BY code"))


@bp.route("/roles", methods=["POST"])
@require("role.manage")
def save_roles():
    role_rows = query("SELECT * FROM role ORDER BY role_id")
    permission_rows = query("SELECT * FROM permission")
    wanted = set()
    for role in role_rows:
        for permission in permission_rows:
            if request.form.get("p_%d_%d" % (role["role_id"], permission["permission_id"])):
                wanted.add((role["role_id"], permission["permission_id"]))
    # the system administrator must not be able to lock everyone out
    sysadmin = next(r for r in role_rows if r["code"] == "SYSADMIN")
    for permission in permission_rows:
        if permission["code"] in ("role.manage", "user.manage"):
            wanted.add((sysadmin["role_id"], permission["permission_id"]))

    current = {(row["role_id"], row["permission_id"])
               for row in query("SELECT role_id, permission_id FROM role_permission FOR UPDATE")}
    names = {p["permission_id"]: p["code"] for p in permission_rows}
    for role_id, permission_id in current - wanted:
        execute("DELETE FROM role_permission WHERE role_id = %s AND permission_id = %s",
                (role_id, permission_id))
        audit("ROLE", role_id, "REVOKE", new={"permission": names[permission_id]})
    for role_id, permission_id in wanted - current:
        execute("INSERT INTO role_permission (role_id, permission_id) VALUES (%s, %s)",
                (role_id, permission_id))
        audit("ROLE", role_id, "GRANT", new={"permission": names[permission_id]})
    commit()
    flash("Permissions saved. They apply from each user's next page load.", "success")
    return redirect(url_for("admin.roles"))


# ---------------------------------------------------------------- settings

@bp.route("/settings")
@require("setting.manage")
def settings():
    return render_template("admin/settings.html", settings=query(
        "SELECT s.*, u.full_name AS updated_by_name FROM system_setting s "
        "LEFT JOIN app_user u ON u.user_id = s.updated_by ORDER BY s.setting_key"))


@bp.route("/settings", methods=["POST"])
@require("setting.manage")
def save_settings():
    limits = {"lock_timeout_minutes": (1, 240), "session_timeout_minutes": (5, 720),
              "default_reminder_hours": (0, 336)}
    for row in query("SELECT * FROM system_setting FOR UPDATE"):
        key = row["setting_key"]
        if key in limits:
            value = str(form_int(key, row["description"], *limits[key]))
        elif key == "default_reminder_method":
            value = form_choice(key, row["description"], ("EMAIL", "SMS", "NONE"))
        else:
            value = form_text(key, row["description"])
        if value != row["setting_value"]:
            execute("UPDATE system_setting SET setting_value = %s, updated_by = %s "
                    "WHERE setting_key = %s", (value, g.user["user_id"], key))
            audit("SETTING", None, "UPDATE", old={key: row["setting_value"]}, new={key: value})
    commit()
    flash("Settings saved.", "success")
    return redirect(url_for("admin.settings"))


# ------------------------------------------------------------ organisation

@bp.route("/organisation")
@require("org.manage")
def organisation():
    return render_template(
        "admin/organisation.html",
        departments=query("SELECT * FROM department ORDER BY name"),
        specialties=query(
            "SELECT sp.*, d.name AS department_name, "
            "  (SELECT COUNT(*) FROM template_field f WHERE f.specialty_id = sp.specialty_id "
            "          AND f.is_active) AS field_count, "
            "  (SELECT COUNT(*) FROM specialist s WHERE s.specialty_id = sp.specialty_id) "
            "          AS specialist_count "
            "FROM specialty sp JOIN department d ON d.department_id = sp.department_id "
            "ORDER BY d.name, sp.name"),
        rooms=query("SELECT r.*, d.name AS department_name FROM room r "
                    "LEFT JOIN department d ON d.department_id = r.department_id ORDER BY r.name"),
        specialists=query(
            "SELECT s.*, u.full_name, u.email, u.is_active, sp.name AS specialty_name, "
            "       d.name AS department_name, r.name AS rule_name "
            "FROM specialist s JOIN app_user u ON u.user_id = s.user_id "
            "JOIN specialty sp ON sp.specialty_id = s.specialty_id "
            "JOIN department d ON d.department_id = sp.department_id "
            "JOIN payment_rule r ON r.rule_id = s.payment_rule_id ORDER BY u.full_name"))


@bp.route("/departments", methods=["POST"])
@require("org.manage")
def add_department():
    name = form_text("name", "Department name", max_len=80)
    description = form_text("description", "Description", required=False)
    department_id = execute("INSERT INTO department (name, description) VALUES (%s, %s)",
                            (name, description))
    audit("DEPARTMENT", department_id, "CREATE", new={"name": name})
    commit()
    flash("Department added.", "success")
    return redirect(url_for("admin.organisation"))


@bp.route("/specialties", methods=["POST"])
@require("org.manage")
def add_specialty():
    name = form_text("name", "Specialty name", max_len=80)
    department_id = form_int("department_id", "Department")
    prefix = form_text("code_prefix", "Case ID prefix", max_len=3).upper()
    if not re.match(r"^[A-Z]{3}$", prefix):
        raise FormError("The case ID prefix must be exactly three letters, for example DER.")
    if prefix in ("PAT", "APT", "INV", "PAY", "REF"):
        raise FormError("That prefix is reserved by the system.")
    description = form_text("description", "Description", required=False)
    specialty_id = execute(
        "INSERT INTO specialty (department_id, name, code_prefix, description) "
        "VALUES (%s, %s, %s, %s)", (department_id, name, prefix, description))
    audit("SPECIALTY", specialty_id, "CREATE", new={"name": name, "prefix": prefix})
    commit()
    flash("Specialty added. Now define its clinical form.", "success")
    return redirect(url_for("admin.specialty", specialty_id=specialty_id))


@bp.route("/rooms", methods=["POST"])
@require("org.manage")
def add_room():
    name = form_text("name", "Room name", max_len=60)
    department_id = form_int("department_id", "Department", required=False)
    execute("INSERT INTO room (name, department_id) VALUES (%s, %s)", (name, department_id))
    commit()
    flash("Room added.", "success")
    return redirect(url_for("admin.organisation"))


@bp.route("/specialists/<int:specialist_id>", methods=["POST"])
@require("org.manage")
def update_specialist(specialist_id):
    if not query_one("SELECT 1 AS x FROM specialist WHERE specialist_id = %s", (specialist_id,)):
        abort(404)
    license_number = form_text("license_number", "License number", max_len=40)
    phone = form_phone("phone", "Phone", required=False)
    execute("UPDATE specialist SET license_number = %s, phone = %s WHERE specialist_id = %s",
            (license_number, phone, specialist_id))
    audit("SPECIALIST", specialist_id, "UPDATE", new={"license_number": license_number})
    commit()
    flash("Specialist details saved.", "success")
    return redirect(url_for("admin.organisation"))


# --------------------------------------------- clinical template of a specialty

@bp.route("/specialties/<int:specialty_id>")
@require("org.manage")
def specialty(specialty_id):
    row = query_one("SELECT sp.*, d.name AS department_name FROM specialty sp "
                    "JOIN department d ON d.department_id = sp.department_id "
                    "WHERE sp.specialty_id = %s", (specialty_id,))
    if row is None:
        abort(404)
    fields = query("SELECT * FROM template_field WHERE specialty_id = %s "
                   "ORDER BY is_active DESC, sort_order, field_id", (specialty_id,))
    for field in fields:
        field["choices"] = [c.strip() for c in (field["options"] or "").split("|") if c.strip()]
    return render_template("admin/specialty.html", specialty=row, fields=fields,
                           active_fields=[f for f in fields if f["is_active"]],
                           field_types=FIELD_TYPES, teeth=TEETH, form={},
                           selected=lambda name: [])


@bp.route("/specialties/<int:specialty_id>/fields", methods=["POST"])
@require("org.manage")
def add_field(specialty_id):
    if not query_one("SELECT 1 AS x FROM specialty WHERE specialty_id = %s", (specialty_id,)):
        abort(404)
    label = form_text("label", "Field label", max_len=80)
    field_type = form_choice("field_type", "Field type", FIELD_TYPES)
    options = form_text("options", "Options", required=(field_type == "SELECT"), max_len=500)
    if field_type != "SELECT":
        options = None
    elif len([c for c in options.split("|") if c.strip()]) < 2:
        raise FormError("Give at least two options separated by | for a choice field.")
    key = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:40]
    if not key or not key[0].isalpha():
        key = "field_" + key
    order = form_int("sort_order", "Position", minimum=0, maximum=999)
    field_id = execute(
        "INSERT INTO template_field (specialty_id, field_key, label, field_type, options, "
        "is_required, sort_order) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (specialty_id, key[:40], label, field_type, options,
         1 if request.form.get("is_required") else 0, order))
    audit("TEMPLATE_FIELD", field_id, "CREATE", new={"label": label, "type": field_type})
    commit()
    flash("Field added to the clinical form.", "success")
    return redirect(url_for("admin.specialty", specialty_id=specialty_id))


@bp.route("/fields/<int:field_id>/toggle", methods=["POST"])
@require("org.manage")
def toggle_field(field_id):
    field = query_one("SELECT * FROM template_field WHERE field_id = %s", (field_id,))
    if field is None:
        abort(404)
    # fields are switched off, never deleted: old records keep their values
    execute("UPDATE template_field SET is_active = NOT is_active WHERE field_id = %s", (field_id,))
    audit("TEMPLATE_FIELD", field_id, "DEACTIVATE" if field["is_active"] else "ACTIVATE")
    commit()
    flash("Field %s." % ("removed from the form" if field["is_active"] else "restored"), "success")
    return redirect(url_for("admin.specialty", specialty_id=field["specialty_id"]))


# ------------------------------------------------------------------- locks

@bp.route("/locks")
@require("lock.override")
def lock_list():
    rows = query(
        "SELECT l.*, u.full_name AS locked_by_name, p.patient_code, "
        "       CONCAT(p.first_name, ' ', p.last_name) AS patient_name, "
        "       (l.expires_at <= NOW()) AS expired "
        "FROM record_lock l JOIN app_user u ON u.user_id = l.locked_by "
        "JOIN patient p ON p.patient_id = l.patient_id ORDER BY l.lock_start")
    return render_template("admin/locks.html", locks=rows, timeout=locks.lock_timeout())


@bp.route("/locks/<int:patient_id>/release", methods=["POST"])
@require("lock.override")
def release_lock(patient_id):
    locks.force_release(patient_id)
    commit()
    flash("Lock released.", "success")
    return redirect(url_for("admin.lock_list"))


# -------------------------------------------------------------- audit trail

@bp.route("/audit")
@require("audit.view")
def audit_log():
    where, params = ["1 = 1"], []
    entity = request.args.get("entity", "")
    if entity:
        where.append("a.entity = %s")
        params.append(entity)
    user_id = request.args.get("user_id", type=int)
    if user_id:
        where.append("a.user_id = %s")
        params.append(user_id)
    case_code = (request.args.get("case") or "").strip()
    if case_code:
        where.append("c.case_code = %s")
        params.append(case_code.upper())
    try:
        day = date.fromisoformat(request.args.get("date", ""))
        where.append("DATE(a.created_at) = %s")
        params.append(day)
    except ValueError:
        day = None
    rows = query(
        "SELECT a.*, u.full_name AS user_name, c.case_code, p.patient_code "
        "FROM audit_log a LEFT JOIN app_user u ON u.user_id = a.user_id "
        "LEFT JOIN medical_case c ON c.case_id = a.case_id "
        "LEFT JOIN patient p ON p.patient_id = a.patient_id "
        "WHERE " + " AND ".join(where) + " ORDER BY a.audit_id DESC LIMIT 300", params)
    for row in rows:
        for key in ("old_value", "new_value"):
            if isinstance(row[key], str):
                try:
                    row[key] = json.loads(row[key])
                except ValueError:
                    pass
    return render_template(
        "admin/audit.html", rows=rows, entity=entity, user_id=user_id, case_code=case_code,
        day=day, entities=[r["entity"] for r in query(
            "SELECT DISTINCT entity FROM audit_log ORDER BY entity")],
        users=query("SELECT user_id, full_name FROM app_user ORDER BY full_name"))
