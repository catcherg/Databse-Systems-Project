"""Shared helpers: settings, audit entries, form validation, budget alerts."""
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import g, request

from .db import execute, query, query_one


# ---------------------------------------------------------------- settings

def get_setting(key, default=None):
    if "settings" not in g:
        g.settings = {row["setting_key"]: row["setting_value"]
                      for row in query("SELECT setting_key, setting_value FROM system_setting")}
    return g.settings.get(key, default)


def get_int_setting(key, default):
    try:
        return int(get_setting(key, default))
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------- audit

def audit(entity, entity_id, action, patient_id=None, case_id=None, old=None, new=None):
    """Application-level audit entry (logins, locks, patient edits, admin
    changes). Financial tables are audited by database triggers instead."""
    user_id = g.user["user_id"] if getattr(g, "user", None) else None
    execute(
        "INSERT INTO audit_log (user_id, entity, entity_id, action, patient_id, case_id, "
        "old_value, new_value) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (user_id, entity, entity_id, action, patient_id, case_id,
         json.dumps(old, default=str) if old is not None else None,
         json.dumps(new, default=str) if new is not None else None))


# -------------------------------------------------------- form validation

class FormError(Exception):
    """Raised when submitted data is invalid; the message is shown to the user."""


def form_text(name, label, required=True, max_len=255):
    value = (request.form.get(name) or "").strip()
    if not value:
        if required:
            raise FormError("%s is required." % label)
        return None
    if len(value) > max_len:
        raise FormError("%s must be at most %d characters." % (label, max_len))
    return value


def form_int(name, label, minimum=None, maximum=None, required=True):
    raw = (request.form.get(name) or "").strip()
    if not raw:
        if required:
            raise FormError("%s is required." % label)
        return None
    try:
        value = int(raw)
    except ValueError:
        raise FormError("%s must be a whole number." % label)
    if minimum is not None and value < minimum:
        raise FormError("%s must be at least %s." % (label, minimum))
    if maximum is not None and value > maximum:
        raise FormError("%s must be at most %s." % (label, maximum))
    return value


def form_money(name, label, required=True, allow_zero=True):
    raw = (request.form.get(name) or "").strip().replace("€", "").replace(",", ".")
    if not raw:
        if required:
            raise FormError("%s is required." % label)
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise FormError("%s must be an amount such as 120.50." % label)
    if not value.is_finite() or value != value.quantize(Decimal("0.01")):
        raise FormError("%s can have at most two decimal places." % label)
    if value < 0 or (value == 0 and not allow_zero):
        raise FormError("%s must be %s." % (label, "zero or more" if allow_zero else "greater than zero"))
    if value > Decimal("99999999.99"):
        raise FormError("%s is too large." % label)
    return value


def form_date(name, label, required=True, not_future=False, not_before=None):
    raw = (request.form.get(name) or "").strip()
    if not raw:
        if required:
            raise FormError("%s is required." % label)
        return None
    try:
        value = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        raise FormError("%s is not a valid date." % label)
    if not_future and value > date.today():
        raise FormError("%s cannot be in the future." % label)
    if not_before and value < not_before:
        raise FormError("%s cannot be before %s." % (label, not_before.strftime("%d/%m/%Y")))
    return value


def form_choice(name, label, choices, required=True):
    value = (request.form.get(name) or "").strip()
    if not value:
        if required:
            raise FormError("%s is required." % label)
        return None
    if value not in choices:
        raise FormError("%s has an invalid value." % label)
    return value


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9 ()\-]{6,30}$")


def form_email(name, label, required=True):
    value = form_text(name, label, required, 120)
    if value and not EMAIL_RE.match(value):
        raise FormError("%s is not a valid email address." % label)
    return value


def form_phone(name, label, required=True):
    value = form_text(name, label, required, 30)
    if value and not PHONE_RE.match(value):
        raise FormError("%s is not a valid phone number." % label)
    return value


# ----------------------------------------------------------- budget alerts

def fmt_money(value):
    if value is None:
        return "-"
    if value < 0:
        return "-€{:,.2f}".format(-value)
    return "€{:,.2f}".format(value)


def budget_alerts(patient_id=None, case_id=None):
    """Warnings for estimates or actual costs above the available budget
    or approval limit (requirement 4.4). Returns a list of dicts."""
    alerts = []
    where, params = ["c.status <> 'CANCELLED'"], []
    if patient_id:
        where.append("c.patient_id = %s")
        params.append(patient_id)
    if case_id:
        where.append("c.case_id = %s")
        params.append(case_id)
    rows = query(
        "SELECT c.case_id, c.case_code, c.patient_id, c.estimated_cost, c.actual_cost, "
        "       COALESCE(c.case_budget_approved, c.case_budget) AS case_limit, "
        "       CONCAT(p.first_name, ' ', p.last_name) AS patient_name "
        "FROM v_case_financials c JOIN patient p ON p.patient_id = c.patient_id "
        "WHERE " + " AND ".join(where) + " ORDER BY c.case_code", params)
    for row in rows:
        limit = row["case_limit"]
        if limit is None:
            continue
        base = {"patient_id": row["patient_id"], "case_id": row["case_id"],
                "patient_name": row["patient_name"]}
        if row["actual_cost"] > limit:
            alerts.append(dict(base, level="danger", message=(
                "%s: actual cost %s exceeds the case budget %s."
                % (row["case_code"], fmt_money(row["actual_cost"]), fmt_money(limit)))))
        elif row["estimated_cost"] > limit:
            alerts.append(dict(base, level="warning", message=(
                "%s: estimate %s exceeds the case budget %s."
                % (row["case_code"], fmt_money(row["estimated_cost"]), fmt_money(limit)))))

    if not case_id:
        where, params = ["f.budget IS NOT NULL"], []
        if patient_id:
            where.append("f.patient_id = %s")
            params.append(patient_id)
        rows = query(
            "SELECT f.patient_id, f.budget, f.total_estimated, f.total_actual, p.patient_code, "
            "       CONCAT(p.first_name, ' ', p.last_name) AS patient_name "
            "FROM v_patient_financials f JOIN patient p ON p.patient_id = f.patient_id "
            "WHERE " + " AND ".join(where) + " ORDER BY p.patient_code", params)
        for row in rows:
            base = {"patient_id": row["patient_id"], "case_id": None,
                    "patient_name": row["patient_name"]}
            if row["total_actual"] > row["budget"]:
                alerts.append(dict(base, level="danger", message=(
                    "%s: total actual costs %s exceed the patient budget %s."
                    % (row["patient_code"], fmt_money(row["total_actual"]),
                       fmt_money(row["budget"])))))
            elif row["total_estimated"] > row["budget"]:
                alerts.append(dict(base, level="warning", message=(
                    "%s: total estimates %s exceed the patient budget %s."
                    % (row["patient_code"], fmt_money(row["total_estimated"]),
                       fmt_money(row["budget"])))))
    return alerts


def case_access(case):
    """What the current user may do with a case.

    clinical : diagnosis, clinical records, images  -> responsible specialist only
    finance  : estimates, costs, payments           -> finance staff, budget
               approvers and the responsible specialist
    """
    user = g.user
    own = (user.get("specialist_id") is not None
           and user["specialist_id"] == case["responsible_specialist_id"]
           and "case.clinical" in g.perms)
    finance = own or "finance.view" in g.perms or "budget.approve" in g.perms
    return {"clinical": own, "finance": finance}


def get_case(case_id):
    return query_one(
        "SELECT c.*, p.patient_code, p.first_name, p.last_name, "
        "       CONCAT(p.first_name, ' ', p.last_name) AS patient_name, "
        "       sp.name AS specialty_name, d.name AS department_name, "
        "       u.full_name AS specialist_name "
        "FROM medical_case c "
        "JOIN patient p     ON p.patient_id = c.patient_id "
        "JOIN specialty sp  ON sp.specialty_id = c.specialty_id "
        "JOIN department d  ON d.department_id = sp.department_id "
        "JOIN specialist s  ON s.specialist_id = c.responsible_specialist_id "
        "JOIN app_user u    ON u.user_id = s.user_id "
        "WHERE c.case_id = %s", (case_id,))
