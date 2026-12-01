"""Clinical cases: specialty-specific records, treatment plans, sessions,
attachments and the case life cycle.

Every write here goes through editable_case(), which checks three things
in this order: the user is the responsible specialist, the user holds the
patient's editing lock, and the case is still open.
"""
import mimetypes
import os
import uuid
from datetime import date

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, send_from_directory, url_for)

from .. import locks
from ..db import commit, execute, query, query_one, rollback
from ..security import require
from ..services import (FormError, audit, budget_alerts, case_access, form_choice, form_date,
                        form_int, form_money, form_text, get_case)

bp = Blueprint("cases", __name__)

# FDI tooth numbering: quadrant (1-4) + position (1-8)
TEETH = [str(quadrant * 10 + position) for quadrant in (1, 2, 3, 4) for position in range(1, 9)]
FOOT_ZONES = ["%s-%s" % (side, zone) for side in ("L", "R")
              for zone in ("toes", "forefoot", "arch", "heel", "ankle")]
ATTACHMENT_CATEGORIES = ("XRAY", "PHOTO", "REPORT", "OTHER")


# ------------------------------------------------- specialty templates

def template_fields(specialty_id):
    fields = query("SELECT * FROM template_field WHERE specialty_id = %s AND is_active "
                   "ORDER BY sort_order, field_id", (specialty_id,))
    for field in fields:
        field["choices"] = [c.strip() for c in (field["options"] or "").split("|") if c.strip()]
    return fields


def read_template_values(fields):
    """Validate the specialty-specific part of a clinical form.
    Returns {field_id: text}; empty answers are simply not stored."""
    values = {}
    for field in fields:
        name = "f_" + field["field_key"]
        kind = field["field_type"]
        if kind in ("TOOTH_CHART", "FOOT_CHART"):
            allowed = TEETH if kind == "TOOTH_CHART" else FOOT_ZONES
            picked = [v for v in request.form.getlist(name) if v in allowed]
            value = ",".join(sorted(set(picked), key=allowed.index))
        elif kind == "CHECKBOX":
            value = "Yes" if request.form.get(name) else ""
        else:
            value = (request.form.get(name) or "").strip()
            if value and kind == "NUMBER":
                try:
                    float(value)
                except ValueError:
                    raise FormError("%s must be a number." % field["label"])
            if value and kind == "SELECT" and value not in field["choices"]:
                raise FormError("%s has an invalid value." % field["label"])
            if len(value) > 2000:
                raise FormError("%s is too long." % field["label"])
        if not value and field["is_required"]:
            raise FormError("%s is required." % field["label"])
        if value:
            values[field["field_id"]] = value
    return values


def save_clinical_record(case_id, fields):
    visit_date = form_date("visit_date", "Visit date", not_future=True)
    observations = form_text("observations", "Clinical observations", max_len=5000)
    notes = form_text("notes", "Doctor's notes", required=False, max_len=5000)
    values = read_template_values(fields)
    record_id = execute(
        "INSERT INTO clinical_record (case_id, visit_date, observations, notes, recorded_by) "
        "VALUES (%s, %s, %s, %s, %s)",
        (case_id, visit_date, observations, notes, g.user["user_id"]))
    for field_id, value in values.items():
        execute("INSERT INTO clinical_record_value (record_id, field_id, value_text) "
                "VALUES (%s, %s, %s)", (record_id, field_id, value))
    return record_id


# -------------------------------------------------------- access helpers

def load_case(case_id):
    case = get_case(case_id)
    if case is None:
        abort(404)
    return case


def editable_case(case_id, allow_closed=False):
    case = load_case(case_id)
    if not case_access(case)["clinical"]:
        abort(403)                                   # not the responsible specialist
    locks.require_lock(case["patient_id"])           # must hold the patient lock
    if not allow_closed and case["status"] in ("COMPLETED", "CANCELLED"):
        raise FormError("This case is %s and can no longer be changed."
                        % case["status"].lower())
    return case


def back_to(case_id, anchor=""):
    return redirect(url_for("cases.view", case_id=case_id) + anchor)


def flash_budget_alerts(case):
    for alert in (budget_alerts(case_id=case["case_id"])
                  + [a for a in budget_alerts(patient_id=case["patient_id"])
                     if a["case_id"] is None]):
        flash("Budget warning - " + alert["message"], "warning")


def reset_plan_approval(case_id):
    """A change to an approved plan sends it back for approval."""
    plan = query_one("SELECT plan_id, approval_status FROM treatment_plan WHERE case_id = %s",
                     (case_id,))
    if plan and plan["approval_status"] == "APPROVED":
        execute("UPDATE treatment_plan SET approval_status = 'PROPOSED', proposed_at = NOW(), "
                "decided_by = NULL, decided_at = NULL, decision_notes = NULL WHERE plan_id = %s",
                (plan["plan_id"],))
        flash("The plan was already approved, so the change sends it back for approval.", "info")


# ------------------------------------------------------------- new case

@bp.route("/patients/<int:patient_id>/cases/new", methods=["GET", "POST"])
@require("case.clinical")
def new(patient_id):
    patient = query_one("SELECT * FROM patient WHERE patient_id = %s", (patient_id,))
    if patient is None:
        abort(404)
    if g.user["specialist_id"] is None:
        abort(403)
    fields = template_fields(g.user["specialty_id"])

    if request.method == "POST":
        try:
            locks.require_lock(patient_id)
            title = form_text("title", "Case title", max_len=150)
            diagnosis = form_text("diagnosis", "Diagnosis", max_len=5000)
            summary = form_text("plan_summary", "Treatment plan", required=False)
            case_id = execute(
                "INSERT INTO medical_case (patient_id, specialty_id, responsible_specialist_id, "
                "title, diagnosis, created_by) VALUES (%s, %s, %s, %s, %s, %s)",
                (patient_id, g.user["specialty_id"], g.user["specialist_id"], title, diagnosis,
                 g.user["user_id"]))
            save_clinical_record(case_id, fields)
            execute("INSERT INTO treatment_plan (case_id, summary, created_by) VALUES (%s, %s, %s)",
                    (case_id, summary, g.user["user_id"]))
            case = get_case(case_id)
            audit("CASE", case_id, "CREATE", patient_id=patient_id, case_id=case_id,
                  new={"case_code": case["case_code"], "specialty": case["specialty_name"]})
            commit()
            flash("Case %s created. Add the proposed procedures and their estimated costs below."
                  % case["case_code"], "success")
            return back_to(case_id, "#plan")
        except FormError as error:
            rollback()
            flash(str(error), "error")
    else:
        lock = locks.current_lock(patient_id)
        if not (lock and lock["locked_by"] == g.user["user_id"]):
            flash("Open the patient record for editing before creating a case.", "error")
            return redirect(url_for("patients.view", patient_id=patient_id))

    return render_template("cases/new.html", patient=patient, fields=fields, form=request.form,
                           teeth=TEETH, selected=request.form.getlist)


# ------------------------------------------------------------ case page

@bp.route("/cases/<int:case_id>")
@require("patient.view")
def view(case_id):
    case = load_case(case_id)
    access = case_access(case)
    if not access["clinical"]:
        if access["finance"]:
            return redirect(url_for("finance.case", case_id=case_id))
        abort(403)

    lock = locks.current_lock(case["patient_id"])
    holds_lock = bool(lock and lock["locked_by"] == g.user["user_id"])
    fields = template_fields(case["specialty_id"])

    records = query(
        "SELECT r.*, u.full_name AS recorded_by_name FROM clinical_record r "
        "JOIN app_user u ON u.user_id = r.recorded_by "
        "WHERE r.case_id = %s ORDER BY r.visit_date DESC, r.record_id DESC", (case_id,))
    for record in records:
        record["values"] = query(
            "SELECT f.label, f.field_type, v.value_text FROM clinical_record_value v "
            "JOIN template_field f ON f.field_id = v.field_id "
            "WHERE v.record_id = %s ORDER BY f.sort_order, f.field_id", (record["record_id"],))

    plan = query_one(
        "SELECT t.*, u.full_name AS decided_by_name FROM treatment_plan t "
        "LEFT JOIN app_user u ON u.user_id = t.decided_by WHERE t.case_id = %s", (case_id,))
    items = query("SELECT * FROM treatment_plan_item WHERE plan_id = %s ORDER BY item_id",
                  (plan["plan_id"],)) if plan else []
    sessions = query(
        "SELECT s.*, i.procedure_name AS plan_item_name FROM treatment_session s "
        "LEFT JOIN treatment_plan_item i ON i.item_id = s.plan_item_id "
        "WHERE s.case_id = %s ORDER BY s.session_date, s.session_id", (case_id,))
    attachments = query(
        "SELECT a.*, u.full_name AS uploaded_by_name FROM attachment a "
        "JOIN app_user u ON u.user_id = a.uploaded_by "
        "WHERE a.case_id = %s ORDER BY a.uploaded_at DESC", (case_id,))
    money = query_one("SELECT * FROM v_case_financials WHERE case_id = %s", (case_id,))
    payment = query_one("SELECT * FROM specialist_payment WHERE case_id = %s AND status <> 'VOID'",
                        (case_id,))

    return render_template(
        "cases/view.html", case=case, lock=lock, holds_lock=holds_lock,
        editable=holds_lock and case["status"] in ("OPEN", "IN_TREATMENT"),
        fields=fields, records=records, plan=plan, items=items, sessions=sessions,
        attachments=attachments, money=money, payment=payment,
        alerts=budget_alerts(case_id=case_id), teeth=TEETH,
        categories=ATTACHMENT_CATEGORIES, form=request.form, selected=lambda name: [])


@bp.route("/cases/<int:case_id>/update", methods=["POST"])
@require("case.clinical")
def update(case_id):
    case = editable_case(case_id)
    title = form_text("title", "Case title", max_len=150)
    diagnosis = form_text("diagnosis", "Diagnosis", max_len=5000)
    execute("UPDATE medical_case SET title = %s, diagnosis = %s WHERE case_id = %s",
            (title, diagnosis, case_id))
    if (title, diagnosis) != (case["title"], case["diagnosis"]):
        audit("CASE", case_id, "EDIT", patient_id=case["patient_id"], case_id=case_id,
              old={"title": case["title"], "diagnosis": case["diagnosis"]},
              new={"title": title, "diagnosis": diagnosis})
    commit()
    flash("Case details saved.", "success")
    return back_to(case_id)


@bp.route("/cases/<int:case_id>/records", methods=["POST"])
@require("case.clinical")
def add_record(case_id):
    case = editable_case(case_id)
    record_id = save_clinical_record(case_id, template_fields(case["specialty_id"]))
    audit("CLINICAL_RECORD", record_id, "CREATE", patient_id=case["patient_id"], case_id=case_id)
    commit()
    flash("Clinical record added.", "success")
    return back_to(case_id, "#records")


# -------------------------------------------- treatment plan (estimates)

@bp.route("/cases/<int:case_id>/plan", methods=["POST"])
@require("case.clinical")
def update_plan(case_id):
    editable_case(case_id)
    summary = form_text("summary", "Plan summary", required=False)
    execute("UPDATE treatment_plan SET summary = %s WHERE case_id = %s", (summary, case_id))
    commit()
    flash("Plan summary saved.", "success")
    return back_to(case_id, "#plan")


def read_plan_item():
    return (form_text("procedure_name", "Procedure", max_len=120),
            form_int("sessions_planned", "Sessions", minimum=1, maximum=99),
            form_money("estimated_cost", "Estimated cost"))


@bp.route("/cases/<int:case_id>/plan/items", methods=["POST"])
@require("case.clinical")
def add_item(case_id):
    case = editable_case(case_id)
    plan = query_one("SELECT plan_id FROM treatment_plan WHERE case_id = %s", (case_id,))
    name, planned, cost = read_plan_item()
    execute("INSERT INTO treatment_plan_item (plan_id, procedure_name, sessions_planned, "
            "estimated_cost) VALUES (%s, %s, %s, %s)", (plan["plan_id"], name, planned, cost))
    reset_plan_approval(case_id)
    commit()
    flash("Procedure added to the plan.", "success")
    flash_budget_alerts(case)
    return back_to(case_id, "#plan")


def load_item(item_id):
    item = query_one(
        "SELECT i.*, t.case_id FROM treatment_plan_item i "
        "JOIN treatment_plan t ON t.plan_id = i.plan_id WHERE i.item_id = %s", (item_id,))
    if item is None:
        abort(404)
    return item


@bp.route("/plan-items/<int:item_id>/update", methods=["POST"])
@require("case.clinical")
def update_item(item_id):
    item = load_item(item_id)
    case = editable_case(item["case_id"])
    name, planned, cost = read_plan_item()
    execute("UPDATE treatment_plan_item SET procedure_name = %s, sessions_planned = %s, "
            "estimated_cost = %s WHERE item_id = %s", (name, planned, cost, item_id))
    if cost != item["estimated_cost"] or planned != item["sessions_planned"]:
        reset_plan_approval(item["case_id"])
    commit()
    flash("Estimate updated. The change is recorded in the audit history.", "success")
    flash_budget_alerts(case)
    return back_to(item["case_id"], "#plan")


@bp.route("/plan-items/<int:item_id>/delete", methods=["POST"])
@require("case.clinical")
def delete_item(item_id):
    item = load_item(item_id)
    editable_case(item["case_id"])
    execute("DELETE FROM treatment_plan_item WHERE item_id = %s", (item_id,))
    reset_plan_approval(item["case_id"])
    commit()
    flash("Procedure removed from the plan.", "success")
    return back_to(item["case_id"], "#plan")


@bp.route("/cases/<int:case_id>/plan/propose", methods=["POST"])
@require("case.clinical")
def propose_plan(case_id):
    case = editable_case(case_id)
    plan = query_one(
        "SELECT t.plan_id, t.approval_status, "
        "       (SELECT COUNT(*) FROM treatment_plan_item i WHERE i.plan_id = t.plan_id) AS items "
        "FROM treatment_plan t WHERE t.case_id = %s", (case_id,))
    if plan["items"] == 0:
        raise FormError("Add at least one procedure before proposing the plan.")
    if plan["approval_status"] not in ("DRAFT", "REJECTED"):
        raise FormError("The plan has already been proposed.")
    execute("UPDATE treatment_plan SET approval_status = 'PROPOSED', proposed_at = NOW(), "
            "decided_by = NULL, decided_at = NULL WHERE plan_id = %s", (plan["plan_id"],))
    commit()
    flash("Treatment plan proposed. Administration can now review the estimate.", "success")
    flash_budget_alerts(case)
    return back_to(case_id, "#plan")


# ------------------------------------------ sessions (actual costs)

def read_session(case):
    session_date = form_date("session_date", "Session date", not_future=True,
                             not_before=case["opened_date"])
    procedure = form_text("procedure_performed", "Procedure performed", max_len=120)
    notes = form_text("progress_notes", "Progress notes", required=False, max_len=5000)
    cost = form_money("actual_cost", "Actual cost")
    return session_date, procedure, notes, cost


@bp.route("/cases/<int:case_id>/sessions", methods=["POST"])
@require("case.clinical")
def add_session(case_id):
    case = editable_case(case_id)
    session_date, procedure, notes, cost = read_session(case)
    item_id = form_int("plan_item_id", "Plan item", required=False)
    if item_id and load_item(item_id)["case_id"] != case_id:
        raise FormError("That procedure belongs to another case.")
    execute("INSERT INTO treatment_session (case_id, plan_item_id, session_date, "
            "procedure_performed, progress_notes, actual_cost, performed_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (case_id, item_id, session_date, procedure, notes, cost, g.user["specialist_id"]))
    if case["status"] == "OPEN":
        execute("UPDATE medical_case SET status = 'IN_TREATMENT' WHERE case_id = %s", (case_id,))
    commit()
    flash("Session recorded with its actual cost.", "success")
    flash_budget_alerts(case)
    return back_to(case_id, "#sessions")


def load_session(session_id):
    row = query_one("SELECT * FROM treatment_session WHERE session_id = %s", (session_id,))
    if row is None:
        abort(404)
    return row


@bp.route("/sessions/<int:session_id>/update", methods=["POST"])
@require("case.clinical")
def update_session(session_id):
    row = load_session(session_id)
    case = editable_case(row["case_id"])
    session_date, procedure, notes, cost = read_session(case)
    execute("UPDATE treatment_session SET session_date = %s, procedure_performed = %s, "
            "progress_notes = %s, actual_cost = %s WHERE session_id = %s",
            (session_date, procedure, notes, cost, session_id))
    commit()
    flash("Session updated. The change is recorded in the audit history.", "success")
    flash_budget_alerts(case)
    return back_to(row["case_id"], "#sessions")


@bp.route("/sessions/<int:session_id>/delete", methods=["POST"])
@require("case.clinical")
def delete_session(session_id):
    row = load_session(session_id)
    editable_case(row["case_id"])
    execute("DELETE FROM treatment_session WHERE session_id = %s", (session_id,))
    commit()
    flash("Session removed.", "success")
    return back_to(row["case_id"], "#sessions")


# ----------------------------------------------------------- attachments

@bp.route("/cases/<int:case_id>/attachments", methods=["POST"])
@require("case.clinical")
def upload(case_id):
    case = editable_case(case_id, allow_closed=True)
    description = form_text("description", "Description")
    category = form_choice("category", "Category", ATTACHMENT_CATEGORIES)
    upload_file = request.files.get("file")
    if upload_file is None or not upload_file.filename:
        raise FormError("Choose a file to upload.")
    original = os.path.basename(upload_file.filename.replace("\\", "/"))[:255]
    extension = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    if extension not in current_app.config["ALLOWED_EXTENSIONS"]:
        raise FormError("File type .%s is not allowed. Allowed types: %s."
                        % (extension or "?", ", ".join(sorted(current_app.config["ALLOWED_EXTENSIONS"]))))

    # The file is stored under a random name: the user-supplied name is
    # never used as a path, and the URL cannot be guessed.
    stored = str(uuid.uuid4())
    path = os.path.join(current_app.config["UPLOAD_DIR"], stored)
    upload_file.save(path)
    size = os.path.getsize(path)
    try:
        if size == 0:
            raise FormError("The file is empty.")
        mime = mimetypes.guess_type(original)[0] or "application/octet-stream"
        attachment_id = execute(
            "INSERT INTO attachment (case_id, stored_name, original_name, mime_type, size_bytes, "
            "category, description, uploaded_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (case_id, stored, original, mime, size, category, description, g.user["user_id"]))
        audit("ATTACHMENT", attachment_id, "UPLOAD", patient_id=case["patient_id"],
              case_id=case_id, new={"file": original, "category": category})
        commit()
    except Exception:
        os.remove(path)                              # no orphan file if the insert fails
        raise
    flash("File attached to %s." % case["case_code"], "success")
    return back_to(case_id, "#attachments")


@bp.route("/attachments/<int:attachment_id>")
@require("patient.view")
def attachment(attachment_id):
    row = query_one("SELECT * FROM attachment WHERE attachment_id = %s", (attachment_id,))
    if row is None:
        abort(404)
    if not case_access(load_case(row["case_id"]))["clinical"]:
        abort(403)                                   # protected file access
    inline = row["mime_type"].startswith("image/") or row["mime_type"] == "application/pdf"
    response = send_from_directory(current_app.config["UPLOAD_DIR"], row["stored_name"],
                                   mimetype=row["mime_type"], as_attachment=not inline,
                                   download_name=row["original_name"])
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return response


# ------------------------------------------------------- case life cycle

@bp.route("/cases/<int:case_id>/complete", methods=["POST"])
@require("case.clinical")
def complete(case_id):
    case = editable_case(case_id)
    money = query_one("SELECT * FROM v_case_financials WHERE case_id = %s", (case_id,))
    explanation = form_text("variance_explanation", "Explanation of the difference",
                            required=False, max_len=2000)
    if money["sessions_delivered"] == 0:
        raise FormError("Record at least one treatment session before completing the case.")
    if money["variance"] != 0 and not explanation:
        raise FormError("Actual cost differs from the estimate by %s. Explain the difference "
                        "before completing the case." % "€{:,.2f}".format(money["variance"]))
    completed = max(date.today(), case["opened_date"])
    execute("UPDATE medical_case SET status = 'COMPLETED', completed_date = %s, "
            "audit_status = 'PENDING', variance_explanation = %s WHERE case_id = %s",
            (completed, explanation, case_id))
    commit()
    flash("Case completed and submitted for financial audit.", "success")
    return back_to(case_id)


@bp.route("/cases/<int:case_id>/reopen", methods=["POST"])
@require("case.clinical")
def reopen(case_id):
    case = editable_case(case_id, allow_closed=True)
    if case["status"] != "COMPLETED":
        raise FormError("Only a completed case can be reopened.")
    if case["audit_status"] == "APPROVED":
        raise FormError("The financial audit of this case is approved, so it is final.")
    execute("UPDATE medical_case SET status = 'IN_TREATMENT', completed_date = NULL, "
            "audit_status = 'NOT_SUBMITTED', audited_by = NULL, audited_at = NULL "
            "WHERE case_id = %s", (case_id,))
    commit()
    flash("Case reopened. Costs can be corrected and the case completed again.", "success")
    return back_to(case_id)


@bp.route("/cases/<int:case_id>/cancel", methods=["POST"])
@require("case.clinical")
def cancel(case_id):
    editable_case(case_id)
    if query_one("SELECT 1 AS x FROM treatment_session WHERE case_id = %s LIMIT 1", (case_id,)):
        raise FormError("A case with recorded sessions cannot be cancelled. Complete it instead.")
    execute("UPDATE medical_case SET status = 'CANCELLED' WHERE case_id = %s", (case_id,))
    commit()
    flash("Case cancelled.", "success")
    return back_to(case_id)
