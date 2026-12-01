"""Patient registration, search, the shared patient record and its lock."""
from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .. import locks
from ..db import commit, execute, execute_count, query, query_one
from ..security import has_perm, require
from ..services import (FormError, audit, budget_alerts, form_date, form_email, form_int,
                        form_phone, form_text)

bp = Blueprint("patients", __name__)

EDIT_PERMS = ("patient.edit", "patient.medical", "case.clinical")


def get_patient(patient_id):
    patient = query_one("SELECT * FROM patient WHERE patient_id = %s", (patient_id,))
    if patient is None:
        abort(404)
    return patient


# ------------------------------------------------------------------ search

@bp.route("/patients")
@require("patient.view")
def index():
    term = (request.args.get("q") or "").strip()
    sql = ("SELECT p.patient_id, p.patient_code, p.first_name, p.last_name, p.date_of_birth, "
           "       p.phone, p.email, p.registration_date, "
           "       (SELECT COUNT(*) FROM medical_case c WHERE c.patient_id = p.patient_id "
           "               AND c.status IN ('OPEN', 'IN_TREATMENT')) AS active_cases, "
           "       (SELECT u.full_name FROM record_lock l JOIN app_user u ON u.user_id = l.locked_by "
           "         WHERE l.patient_id = p.patient_id AND l.expires_at > NOW()) AS locked_by_name "
           "FROM patient p ")
    params = []
    if term:
        like = "%" + term + "%"
        sql += ("WHERE p.patient_code LIKE %s OR p.first_name LIKE %s OR p.last_name LIKE %s "
                "   OR CONCAT(p.first_name, ' ', p.last_name) LIKE %s "
                "   OR p.phone LIKE %s OR p.email LIKE %s ")
        params = [like] * 6
    sql += "ORDER BY p.last_name, p.first_name LIMIT 200"
    return render_template("patients/index.html", patients=query(sql, params), term=term)


# ------------------------------------------------------------ registration

def read_personal_fields():
    data = {
        "first_name": form_text("first_name", "First name", max_len=60),
        "last_name": form_text("last_name", "Last name", max_len=60),
        "date_of_birth": form_date("date_of_birth", "Date of birth", not_future=True,
                                   not_before=date(1900, 1, 1)),
        "phone": form_phone("phone", "Phone"),
        "email": form_email("email", "Email", required=False),
        "address": form_text("address", "Address", required=False),
        "emergency_contact_name": form_text("emergency_contact_name", "Emergency contact",
                                            required=False, max_len=100),
        "emergency_contact_phone": form_phone("emergency_contact_phone",
                                              "Emergency contact phone", required=False),
    }
    return data


def read_medical_fields():
    return {
        "allergies": form_text("allergies", "Allergies", required=False),
        "medical_notes": form_text("medical_notes", "General medical information",
                                   required=False, max_len=5000),
    }


@bp.route("/patients/new", methods=["GET", "POST"])
@require("patient.create")
def new():
    duplicate = None
    if request.method == "POST":
        try:
            data = read_personal_fields()
            data.update(read_medical_fields())
            duplicate = query_one(
                "SELECT patient_id, patient_code FROM patient "
                "WHERE first_name = %s AND last_name = %s AND date_of_birth = %s",
                (data["first_name"], data["last_name"], data["date_of_birth"]))
            if duplicate and not request.form.get("confirm_duplicate"):
                raise FormError("A patient with this name and date of birth already exists "
                                "(%s). Tick the box below to register anyway."
                                % duplicate["patient_code"])
            columns = list(data.keys()) + ["created_by"]
            patient_id = execute(
                "INSERT INTO patient (%s) VALUES (%s)"
                % (", ".join(columns), ", ".join(["%s"] * len(columns))),
                list(data.values()) + [g.user["user_id"]])
            patient = get_patient(patient_id)          # the trigger assigned the code
            audit("PATIENT", patient_id, "REGISTER", patient_id=patient_id,
                  new={"patient_code": patient["patient_code"],
                       "name": data["first_name"] + " " + data["last_name"]})
            commit()
            flash("Patient registered with ID %s." % patient["patient_code"], "success")
            return redirect(url_for("patients.view", patient_id=patient_id))
        except FormError as error:
            flash(str(error), "error")
    return render_template("patients/new.html", form=request.form, duplicate=duplicate)


# ------------------------------------------------------- the patient record

@bp.route("/patients/<int:patient_id>")
@require("patient.view")
def view(patient_id):
    patient = get_patient(patient_id)
    lock = locks.current_lock(patient_id)
    holds_lock = bool(lock and lock["locked_by"] == g.user["user_id"])
    data = {"patient": patient, "lock": lock, "holds_lock": holds_lock,
            "can_edit": has_perm(*EDIT_PERMS),
            "waiting": locks.waiting_users(patient_id) if holds_lock else []}

    if has_perm("appointment.view"):
        data["appointments"] = query(
            "SELECT * FROM v_appointment WHERE patient_id = %s ORDER BY start_at DESC LIMIT 30",
            (patient_id,))

    cases = query(
        "SELECT c.case_id, c.case_code, c.title, c.status, c.audit_status, c.opened_date, "
        "       c.completed_date, c.responsible_specialist_id, sp.name AS specialty_name, "
        "       d.name AS department_name, u.full_name AS specialist_name, "
        "       f.estimated_cost, f.actual_cost, f.variance, f.invoiced, f.paid, f.outstanding, "
        "       f.case_budget, f.case_budget_approved "
        "FROM medical_case c "
        "JOIN v_case_financials f ON f.case_id = c.case_id "
        "JOIN specialty sp ON sp.specialty_id = c.specialty_id "
        "JOIN department d ON d.department_id = sp.department_id "
        "JOIN specialist s ON s.specialist_id = c.responsible_specialist_id "
        "JOIN app_user u ON u.user_id = s.user_id "
        "WHERE c.patient_id = %s ORDER BY c.opened_date, c.case_id", (patient_id,))
    for case in cases:
        case["own"] = (g.user["specialist_id"] is not None
                       and g.user["specialist_id"] == case["responsible_specialist_id"])
    data["active_cases"] = [c for c in cases if c["status"] in ("OPEN", "IN_TREATMENT")]
    data["closed_cases"] = [c for c in cases if c["status"] not in ("OPEN", "IN_TREATMENT")]

    if has_perm("budget.view"):
        data["summary"] = query_one("SELECT * FROM v_patient_financials WHERE patient_id = %s",
                                    (patient_id,))
        data["by_department"] = query(
            "SELECT d.name AS department_name, SUM(f.estimated_cost) AS estimated_cost, "
            "       SUM(f.actual_cost) AS actual_cost "
            "FROM v_case_financials f "
            "JOIN specialty sp ON sp.specialty_id = f.specialty_id "
            "JOIN department d ON d.department_id = sp.department_id "
            "WHERE f.patient_id = %s AND f.status <> 'CANCELLED' "
            "GROUP BY d.department_id, d.name ORDER BY d.name", (patient_id,))
        data["budget"] = query_one(
            "SELECT b.*, u.full_name AS decided_by_name FROM budget b "
            "LEFT JOIN app_user u ON u.user_id = b.decided_by "
            "WHERE b.patient_id = %s AND b.case_id IS NULL AND b.effective_to IS NULL",
            (patient_id,))
        data["alerts"] = budget_alerts(patient_id=patient_id)
    return render_template("patients/view.html", **data)


@bp.route("/patients/<int:patient_id>/lock", methods=["POST"])
@require(*EDIT_PERMS)
def lock(patient_id):
    get_patient(patient_id)
    acquired, holder = locks.acquire(patient_id)
    commit()
    if acquired:
        flash("The record is open for editing. It is locked for other users until you close it "
              "or %d minutes pass without a save." % locks.lock_timeout(), "success")
    else:
        flash("This patient's record is currently being edited by %s. Please wait until the "
              "record becomes available, or request access." % holder["locked_by_name"], "error")
    target = request.form.get("next") or ""
    if not (target.startswith("/") and not target.startswith("//")):
        target = url_for("patients.view", patient_id=patient_id)
    return redirect(target)


@bp.route("/patients/<int:patient_id>/unlock", methods=["POST"])
@require(*EDIT_PERMS)
def unlock(patient_id):
    if locks.release(patient_id):
        flash("Record closed. Other users can now edit it.", "success")
    commit()
    return redirect(url_for("patients.view", patient_id=patient_id))


@bp.route("/patients/<int:patient_id>/request-access", methods=["POST"])
@require(*EDIT_PERMS)
def request_access(patient_id):
    get_patient(patient_id)
    locks.request_access(patient_id)
    commit()
    flash("Access requested. The user editing the record has been told you are waiting.", "info")
    return redirect(url_for("patients.view", patient_id=patient_id))


@bp.route("/patients/<int:patient_id>/save", methods=["POST"])
@require("patient.edit", "patient.medical")
def save(patient_id):
    old = get_patient(patient_id)
    locks.require_lock(patient_id)                        # 1. pessimistic lock

    data = {}
    if has_perm("patient.edit"):
        data.update(read_personal_fields())
        if data["date_of_birth"] > old["registration_date"]:
            raise FormError("Date of birth cannot be after the registration date.")
    if has_perm("patient.medical"):
        data.update(read_medical_fields())
    version = form_int("row_version", "Record version")

    # 2. optimistic check: the UPDATE only matches if nobody saved the record
    #    since this form was loaded, so a stale form can never overwrite.
    assignments = ", ".join("%s = %%s" % column for column in data)
    updated = execute_count(
        "UPDATE patient SET " + assignments + ", row_version = row_version + 1 "
        "WHERE patient_id = %s AND row_version = %s",
        list(data.values()) + [patient_id, version])
    if updated == 0:
        raise FormError("This record was changed after you opened it, so your version is out "
                        "of date. Nothing was overwritten: reload the page and try again.")

    changed_old = {key: old[key] for key in data if old[key] != data[key]}
    changed_new = {key: data[key] for key in changed_old}
    if changed_old:
        audit("PATIENT", patient_id, "UPDATE", patient_id=patient_id,
              old=changed_old, new=changed_new)
    commit()
    flash("Patient record saved." if changed_old else "No changes to save.", "success")
    return redirect(url_for("patients.view", patient_id=patient_id))
