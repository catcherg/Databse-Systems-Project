"""All routes for the simplified Medical Center Management System.

Organized in 6 plain sections matching the project brief:
  1. Login & Logout
  2. Dashboard
  3. Shared Patient Records & Concurrent Editing Lock
  4. Specialty Cases, Clinical Records, Plans, Sessions & Attachments
  5. Appointments & Reminders
  6. Finance: Budgets, Cost Auditing, Specialist Payments & Reports
"""
import os
import uuid
from datetime import date, datetime, timedelta
from functools import wraps

from flask import (abort, current_app, flash, g, redirect, render_template,
                   request, send_from_directory, session, url_for)

from . import db

LOCK_MINUTES = 15


# ------------------------------------------------------------ helpers

def log_audit(entity, record_id, action, old_val=None, new_val=None):
    user_id = g.user["user_id"] if g.get("user") else None
    db.execute(
        "INSERT INTO audit_log (user_id, entity, record_id, action, old_value, new_value) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (user_id, entity, record_id, action, old_val, new_val),
    )


def login_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not g.get("user"):
                return redirect(url_for("login"))
            if roles and g.user["role"] not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def active_lock(patient_id):
    return db.query_one(
        "SELECT l.*, u.full_name AS locked_by_name, w.full_name AS waiting_name "
        "FROM record_locks l "
        "JOIN users u ON u.user_id = l.locked_by "
        "LEFT JOIN users w ON w.user_id = l.waiting_user_id "
        "WHERE l.patient_id = %s AND l.expires_at > NOW()",
        (patient_id,),
    )


def require_patient_lock(patient_id):
    lock = active_lock(patient_id)
    if not lock or lock["locked_by"] != g.user["user_id"]:
        if lock:
            flash("This patient record is currently being edited by %s." % lock["locked_by_name"], "error")
        else:
            flash("Please click 'Open for Editing' first to lock this patient record.", "error")
        return False
    db.execute("UPDATE record_locks SET expires_at = NOW() + INTERVAL %s MINUTE WHERE patient_id = %s",
               (LOCK_MINUTES, patient_id))
    return True


def can_view_clinical(case):
    return (
        g.user["role"] == "SPECIALIST"
        and g.user.get("specialist_id") == case["specialist_id"]
    )


def can_view_finance(case):
    return g.user["role"] in ("FINANCE", "RECEPTION", "SYSADMIN") or can_view_clinical(case)


def compute_end_time(start_hhmm, duration_min):
    dt = datetime.strptime(start_hhmm, "%H:%M") + timedelta(minutes=int(duration_min))
    return dt.strftime("%H:%M:00")


# ------------------------------------------------------------- routes

def register(app):

    @app.before_request
    def load_user():
        g.user = None
        uid = session.get("user_id")
        if uid:
            g.user = db.query_one(
                "SELECT u.*, s.specialist_id, s.specialty_id, sp.specialty_name "
                "FROM users u "
                "LEFT JOIN specialists s ON s.user_id = u.user_id "
                "LEFT JOIN specialties sp ON sp.specialty_id = s.specialty_id "
                "WHERE u.user_id = %s AND u.is_active = TRUE",
                (uid,),
            )

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template(
            "error.html",
            title="Access Denied",
            message="Your role (%s) does not have permission to view or edit this record."
                    % (g.user["role"] if g.get("user") else "Guest"),
        ), 403

    # ======================================================= 1. AUTH

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "").strip()
            user = db.query_one(
                "SELECT * FROM users WHERE username = %s AND password = %s AND is_active = TRUE",
                (username, password),
            )
            if not user:
                flash("Invalid username or password.", "error")
                return redirect(url_for("login"))
            session["user_id"] = user["user_id"]
            flash("Welcome back, %s." % user["full_name"], "success")
            return redirect(url_for("dashboard"))
        demo_users = db.query(
            "SELECT u.username, u.full_name, u.role, sp.specialty_name "
            "FROM users u "
            "LEFT JOIN specialists s ON s.user_id = u.user_id "
            "LEFT JOIN specialties sp ON sp.specialty_id = s.specialty_id "
            "WHERE u.is_active = TRUE ORDER BY u.user_id"
        )
        return render_template("login.html", demo_users=demo_users)

    @app.route("/logout", methods=["POST"])
    def logout():
        if g.get("user"):
            db.execute("DELETE FROM record_locks WHERE locked_by = %s", (g.user["user_id"],))
            db.commit()
        session.clear()
        flash("Signed out and released any active editing locks.", "info")
        return redirect(url_for("login"))

    # ================================================== 2. DASHBOARD

    @app.route("/")
    @login_required()
    def dashboard():
        stats = {
            "patients": db.query_one("SELECT COUNT(*) AS n FROM patients")["n"],
            "active_cases": db.query_one(
                "SELECT COUNT(*) AS n FROM medical_cases WHERE status IN ('OPEN', 'IN_TREATMENT')"
            )["n"],
            "appointments": db.query_one(
                "SELECT COUNT(*) AS n FROM appointments WHERE status IN ('PENDING', 'CONFIRMED')"
            )["n"],
            "outstanding": db.query_one(
                "SELECT COALESCE(SUM(invoiced - paid), 0) AS n FROM v_case_summary"
            )["n"],
        }
        upcoming = db.query(
            "SELECT a.*, CONCAT(p.first_name, ' ', p.last_name) AS patient_name, "
            "       u.full_name AS specialist_name, sp.specialty_name "
            "FROM appointments a "
            "JOIN patients p ON p.patient_id = a.patient_id "
            "JOIN specialists s ON s.specialist_id = a.specialist_id "
            "JOIN users u ON u.user_id = s.user_id "
            "JOIN specialties sp ON sp.specialty_id = s.specialty_id "
            "WHERE a.status IN ('PENDING', 'CONFIRMED') "
            "ORDER BY a.appointment_date, a.start_time LIMIT 8"
        )
        alerts = db.query(
            "SELECT patient_id, patient_name, budget, total_estimated, total_actual "
            "FROM v_patient_summary "
            "WHERE budget > 0 AND (total_estimated > budget OR total_actual > budget)"
        )
        audit_queue = db.query(
            "SELECT * FROM v_case_summary WHERE status = 'COMPLETED' AND audit_status = 'PENDING'"
        )
        my_cases = []
        if g.user["role"] == "SPECIALIST":
            my_cases = db.query(
                "SELECT c.*, CONCAT(p.first_name, ' ', p.last_name) AS patient_name, sp.specialty_name "
                "FROM medical_cases c "
                "JOIN patients p ON p.patient_id = c.patient_id "
                "JOIN specialties sp ON sp.specialty_id = c.specialty_id "
                "WHERE c.specialist_id = %s ORDER BY c.case_id DESC",
                (g.user["specialist_id"],),
            )
        return render_template(
            "dashboard.html",
            stats=stats,
            upcoming=upcoming,
            alerts=alerts,
            audit_queue=audit_queue,
            my_cases=my_cases,
        )

    # ======================================= 3. PATIENTS & EDIT LOCK

    @app.route("/patients")
    @login_required()
    def patients():
        q = request.args.get("q", "").strip()
        if q:
            like = "%%%s%%" % q
            rows = db.query(
                "SELECT p.*, s.budget, s.total_actual, (s.total_invoiced - s.total_paid) AS outstanding, "
                "       (SELECT u.full_name FROM record_locks l JOIN users u ON u.user_id = l.locked_by "
                "        WHERE l.patient_id = p.patient_id AND l.expires_at > NOW()) AS locked_by_name "
                "FROM patients p JOIN v_patient_summary s ON s.patient_id = p.patient_id "
                "WHERE p.first_name LIKE %s OR p.last_name LIKE %s OR p.phone LIKE %s OR p.email LIKE %s "
                "ORDER BY p.patient_id",
                (like, like, like, like),
            )
        else:
            rows = db.query(
                "SELECT p.*, s.budget, s.total_actual, (s.total_invoiced - s.total_paid) AS outstanding, "
                "       (SELECT u.full_name FROM record_locks l JOIN users u ON u.user_id = l.locked_by "
                "        WHERE l.patient_id = p.patient_id AND l.expires_at > NOW()) AS locked_by_name "
                "FROM patients p JOIN v_patient_summary s ON s.patient_id = p.patient_id "
                "ORDER BY p.patient_id"
            )
        return render_template("patients.html", patients=rows, q=q)

    @app.route("/patients/new", methods=["POST"])
    @login_required("RECEPTION", "SYSADMIN")
    def create_patient():
        pid = db.execute(
            "INSERT INTO patients (first_name, last_name, date_of_birth, phone, email, address, "
            "emergency_contact, allergies, medical_notes, registration_date) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                request.form["first_name"].strip(),
                request.form["last_name"].strip(),
                request.form["date_of_birth"],
                request.form["phone"].strip(),
                request.form.get("email", "").strip() or None,
                request.form.get("address", "").strip() or None,
                request.form.get("emergency_contact", "").strip() or None,
                request.form.get("allergies", "").strip() or None,
                request.form.get("medical_notes", "").strip() or None,
                date.today().isoformat(),
            ),
        )
        log_audit("PATIENT", pid, "CREATE", None, request.form["first_name"] + " " + request.form["last_name"])
        db.commit()
        flash("Patient registered (ID #%d)." % pid, "success")
        return redirect(url_for("patient_detail", patient_id=pid))

    @app.route("/patients/<int:patient_id>")
    @login_required()
    def patient_detail(patient_id):
        patient = db.query_one("SELECT * FROM patients WHERE patient_id = %s", (patient_id,))
        if not patient:
            abort(404)
        lock = active_lock(patient_id)
        holds_lock = bool(lock and lock["locked_by"] == g.user["user_id"])
        summary = db.query_one("SELECT * FROM v_patient_summary WHERE patient_id = %s", (patient_id,))
        cases = db.query(
            "SELECT c.*, sp.specialty_name, sp.department_name, u.full_name AS specialist_name, "
            "       v.estimated_cost, v.actual_cost, v.invoiced, v.paid "
            "FROM medical_cases c "
            "JOIN specialties sp ON sp.specialty_id = c.specialty_id "
            "JOIN specialists s ON s.specialist_id = c.specialist_id "
            "JOIN users u ON u.user_id = s.user_id "
            "JOIN v_case_summary v ON v.case_id = c.case_id "
            "WHERE c.patient_id = %s ORDER BY c.case_id DESC",
            (patient_id,),
        )
        appts = db.query(
            "SELECT a.*, u.full_name AS specialist_name, sp.specialty_name "
            "FROM appointments a "
            "JOIN specialists s ON s.specialist_id = a.specialist_id "
            "JOIN users u ON u.user_id = s.user_id "
            "JOIN specialties sp ON sp.specialty_id = s.specialty_id "
            "WHERE a.patient_id = %s ORDER BY a.appointment_date DESC, a.start_time DESC",
            (patient_id,),
        )
        budgets = db.query(
            "SELECT b.*, u.full_name AS approved_by_name "
            "FROM budgets b LEFT JOIN users u ON u.user_id = b.approved_by "
            "WHERE b.patient_id = %s AND b.case_id IS NULL ORDER BY b.budget_id DESC",
            (patient_id,),
        )
        return render_template(
            "patient_detail.html",
            patient=patient,
            lock=lock,
            holds_lock=holds_lock,
            summary=summary,
            cases=cases,
            appointments=appts,
            budgets=budgets,
        )

    @app.route("/patients/<int:patient_id>/lock", methods=["POST"])
    @login_required()
    def lock_patient(patient_id):
        db.execute("DELETE FROM record_locks WHERE patient_id = %s AND expires_at <= NOW()", (patient_id,))
        existing = active_lock(patient_id)
        if existing and existing["locked_by"] != g.user["user_id"]:
            flash("Record is currently being edited by %s until %s." % (
                existing["locked_by_name"], existing["expires_at"].strftime("%H:%M")
            ), "error")
            db.commit()
            return redirect(url_for("patient_detail", patient_id=patient_id))
        if existing:
            db.execute("UPDATE record_locks SET expires_at = NOW() + INTERVAL %s MINUTE WHERE patient_id = %s",
                       (LOCK_MINUTES, patient_id))
        else:
            db.execute(
                "INSERT INTO record_locks (patient_id, locked_by, expires_at) "
                "VALUES (%s, %s, NOW() + INTERVAL %s MINUTE)",
                (patient_id, g.user["user_id"], LOCK_MINUTES),
            )
            log_audit("LOCK", patient_id, "ACQUIRED", None, g.user["full_name"])
        db.commit()
        flash("Editing lock acquired for %d minutes." % LOCK_MINUTES, "success")
        return redirect(url_for("patient_detail", patient_id=patient_id))

    @app.route("/patients/<int:patient_id>/unlock", methods=["POST"])
    @login_required()
    def unlock_patient(patient_id):
        if g.user["role"] == "SYSADMIN":
            db.execute("DELETE FROM record_locks WHERE patient_id = %s", (patient_id,))
        else:
            db.execute("DELETE FROM record_locks WHERE patient_id = %s AND locked_by = %s",
                       (patient_id, g.user["user_id"]))
        log_audit("LOCK", patient_id, "RELEASED", g.user["full_name"], None)
        db.commit()
        flash("Editing lock released.", "info")
        return redirect(url_for("patient_detail", patient_id=patient_id))

    @app.route("/patients/<int:patient_id>/request-access", methods=["POST"])
    @login_required()
    def request_access(patient_id):
        db.execute("UPDATE record_locks SET waiting_user_id = %s WHERE patient_id = %s AND expires_at > NOW()",
                   (g.user["user_id"], patient_id))
        db.commit()
        flash("Access request sent to the current editor.", "info")
        return redirect(url_for("patient_detail", patient_id=patient_id))

    @app.route("/patients/<int:patient_id>/update", methods=["POST"])
    @login_required("RECEPTION", "SPECIALIST", "SYSADMIN")
    def update_patient(patient_id):
        if not require_patient_lock(patient_id):
            return redirect(url_for("patient_detail", patient_id=patient_id))
        db.execute(
            "UPDATE patients SET phone=%s, email=%s, address=%s, emergency_contact=%s, "
            "allergies=%s, medical_notes=%s WHERE patient_id=%s",
            (
                request.form["phone"].strip(),
                request.form.get("email", "").strip() or None,
                request.form.get("address", "").strip() or None,
                request.form.get("emergency_contact", "").strip() or None,
                request.form.get("allergies", "").strip() or None,
                request.form.get("medical_notes", "").strip() or None,
                patient_id,
            ),
        )
        log_audit("PATIENT", patient_id, "UPDATE", None, "Updated patient record")
        db.commit()
        flash("Patient record updated.", "success")
        return redirect(url_for("patient_detail", patient_id=patient_id))

    @app.route("/patients/<int:patient_id>/budget", methods=["POST"])
    @login_required("RECEPTION", "FINANCE", "SYSADMIN")
    def set_patient_budget(patient_id):
        allocated = float(request.form["allocated_amount"])
        approved = float(request.form.get("approved_amount") or allocated)
        notes = request.form.get("notes", "").strip() or None
        db.execute(
            "UPDATE budgets SET effective_to = CURDATE() "
            "WHERE patient_id = %s AND case_id IS NULL AND effective_to IS NULL",
            (patient_id,),
        )
        bid = db.execute(
            "INSERT INTO budgets (patient_id, case_id, allocated_amount, approved_amount, status, "
            "effective_from, approved_by, notes) VALUES (%s, NULL, %s, %s, 'APPROVED', CURDATE(), %s, %s)",
            (patient_id, allocated, approved, g.user["user_id"], notes),
        )
        log_audit("BUDGET", bid, "APPROVED", None, "budget=%.2f" % approved)
        db.commit()
        flash("Patient budget saved (€%.2f)." % approved, "success")
        return redirect(url_for("patient_detail", patient_id=patient_id))

    # ======================================= 4. CASES & CLINICAL DATA

    @app.route("/patients/<int:patient_id>/cases/new", methods=["POST"])
    @login_required("SPECIALIST")
    def create_case(patient_id):
        if not require_patient_lock(patient_id):
            return redirect(url_for("patient_detail", patient_id=patient_id))
        cid = db.execute(
            "INSERT INTO medical_cases (patient_id, specialty_id, specialist_id, title, diagnosis, status, opened_date) "
            "VALUES (%s, %s, %s, %s, %s, 'IN_TREATMENT', CURDATE())",
            (
                patient_id,
                g.user["specialty_id"],
                g.user["specialist_id"],
                request.form["title"].strip(),
                request.form.get("diagnosis", "").strip() or None,
            ),
        )
        log_audit("CASE", cid, "CREATE", None, request.form["title"].strip())
        db.commit()
        flash("New %s case created (#%d)." % (g.user["specialty_name"], cid), "success")
        return redirect(url_for("case_detail", case_id=cid))

    @app.route("/cases/<int:case_id>")
    @login_required()
    def case_detail(case_id):
        case = db.query_one(
            "SELECT c.*, p.first_name, p.last_name, sp.specialty_name, sp.department_name, "
            "       u.full_name AS specialist_name, a.full_name AS audited_by_name "
            "FROM medical_cases c "
            "JOIN patients p ON p.patient_id = c.patient_id "
            "JOIN specialties sp ON sp.specialty_id = c.specialty_id "
            "JOIN specialists s ON s.specialist_id = c.specialist_id "
            "JOIN users u ON u.user_id = s.user_id "
            "LEFT JOIN users a ON a.user_id = c.audited_by "
            "WHERE c.case_id = %s",
            (case_id,),
        )
        if not case:
            abort(404)
        clinical_access = can_view_clinical(case)
        finance_access = can_view_finance(case)
        if not clinical_access and not finance_access:
            abort(403)

        lock = active_lock(case["patient_id"])
        holds_lock = bool(lock and lock["locked_by"] == g.user["user_id"])
        summary = db.query_one("SELECT * FROM v_case_summary WHERE case_id = %s", (case_id,))
        plans = db.query("SELECT * FROM treatment_plans WHERE case_id = %s ORDER BY plan_id", (case_id,))
        sessions = db.query(
            "SELECT * FROM treatment_sessions WHERE case_id = %s ORDER BY session_date, session_id",
            (case_id,),
        )
        transactions = db.query(
            "SELECT t.*, u.full_name AS recorded_by_name "
            "FROM financial_transactions t JOIN users u ON u.user_id = t.recorded_by "
            "WHERE t.case_id = %s ORDER BY t.transaction_id",
            (case_id,),
        )
        attachments = []
        records = []
        if clinical_access:
            attachments = db.query(
                "SELECT a.*, u.full_name AS uploaded_by_name "
                "FROM attachments a JOIN users u ON u.user_id = a.uploaded_by "
                "WHERE a.case_id = %s ORDER BY a.attachment_id DESC",
                (case_id,),
            )
            if case["specialty_name"] == "Dentistry":
                records = db.query("SELECT * FROM dental_records WHERE case_id = %s ORDER BY visit_date DESC", (case_id,))
            elif case["specialty_name"] == "Podiatry":
                records = db.query("SELECT * FROM podiatry_records WHERE case_id = %s ORDER BY visit_date DESC", (case_id,))
            else:
                records = db.query("SELECT * FROM physio_records WHERE case_id = %s ORDER BY visit_date DESC", (case_id,))

        return render_template(
            "case_detail.html",
            case=case,
            summary=summary,
            clinical_access=clinical_access,
            finance_access=finance_access,
            lock=lock,
            holds_lock=holds_lock,
            records=records,
            plans=plans,
            sessions=sessions,
            attachments=attachments,
            transactions=transactions,
        )

    @app.route("/cases/<int:case_id>/clinical-record", methods=["POST"])
    @login_required("SPECIALIST")
    def add_clinical_record(case_id):
        case = db.query_one(
            "SELECT c.*, sp.specialty_name FROM medical_cases c "
            "JOIN specialties sp ON sp.specialty_id = c.specialty_id WHERE c.case_id = %s",
            (case_id,),
        )
        if not case or not can_view_clinical(case):
            abort(403)
        if not require_patient_lock(case["patient_id"]):
            return redirect(url_for("case_detail", case_id=case_id))

        visit_date = request.form["visit_date"]
        obs = request.form["observations"].strip()
        notes = request.form.get("doctors_notes", "").strip() or None
        if case["specialty_name"] == "Dentistry":
            db.execute(
                "INSERT INTO dental_records (case_id, visit_date, affected_teeth, treatment_type, observations, doctors_notes) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (case_id, visit_date, request.form.get("affected_teeth", "").strip(),
                 request.form.get("treatment_type", "").strip(), obs, notes),
            )
        elif case["specialty_name"] == "Podiatry":
            db.execute(
                "INSERT INTO podiatry_records (case_id, visit_date, affected_area, treatment_type, gait_notes, "
                "skin_condition, nail_condition, mobility, observations, doctors_notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (case_id, visit_date, request.form.get("affected_area", "").strip(),
                 request.form.get("treatment_type", "").strip(), request.form.get("gait_notes", "").strip(),
                 request.form.get("skin_condition", "").strip(), request.form.get("nail_condition", "").strip(),
                 request.form.get("mobility", "").strip(), obs, notes),
            )
        else:
            db.execute(
                "INSERT INTO physio_records (case_id, visit_date, body_area, range_of_motion, exercise_plan, observations, doctors_notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (case_id, visit_date, request.form.get("body_area", "").strip(),
                 request.form.get("range_of_motion", "").strip(), request.form.get("exercise_plan", "").strip(), obs, notes),
            )
        db.commit()
        flash("Specialty clinical record saved.", "success")
        return redirect(url_for("case_detail", case_id=case_id))

    @app.route("/cases/<int:case_id>/plan", methods=["POST"])
    @login_required("SPECIALIST")
    def add_plan_item(case_id):
        case = db.query_one("SELECT * FROM medical_cases WHERE case_id = %s", (case_id,))
        if not case or not can_view_clinical(case):
            abort(403)
        if not require_patient_lock(case["patient_id"]):
            return redirect(url_for("case_detail", case_id=case_id))
        pid = db.execute(
            "INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost, approval_status) "
            "VALUES (%s, %s, %s, %s, 'PENDING')",
            (case_id, request.form["procedure_name"].strip(), int(request.form.get("sessions_planned") or 1),
             float(request.form["estimated_cost"])),
        )
        log_audit("ESTIMATE", pid, "CREATE", None, "estimated=%.2f" % float(request.form["estimated_cost"]))
        db.commit()
        flash("Treatment plan estimate added.", "success")
        return redirect(url_for("case_detail", case_id=case_id))

    @app.route("/cases/<int:case_id>/plan/<int:plan_id>/approve", methods=["POST"])
    @login_required("RECEPTION", "FINANCE", "SYSADMIN")
    def approve_plan(case_id, plan_id):
        db.execute(
            "UPDATE treatment_plans SET approval_status = 'APPROVED', approved_by = %s WHERE plan_id = %s",
            (g.user["user_id"], plan_id),
        )
        log_audit("ESTIMATE", plan_id, "APPROVED", "PENDING", "APPROVED")
        db.commit()
        flash("Treatment plan approved.", "success")
        return redirect(url_for("case_detail", case_id=case_id))

    @app.route("/cases/<int:case_id>/session", methods=["POST"])
    @login_required("SPECIALIST")
    def add_session(case_id):
        case = db.query_one("SELECT * FROM medical_cases WHERE case_id = %s", (case_id,))
        if not case or not can_view_clinical(case):
            abort(403)
        if not require_patient_lock(case["patient_id"]):
            return redirect(url_for("case_detail", case_id=case_id))
        sid = db.execute(
            "INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost, progress_notes) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (case_id, g.user["specialist_id"], request.form["session_date"],
             request.form["procedure_done"].strip(), float(request.form["actual_cost"]),
             request.form.get("progress_notes", "").strip() or None),
        )
        log_audit("ACTUAL_COST", sid, "CREATE", None, "actual=%.2f" % float(request.form["actual_cost"]))
        db.commit()
        flash("Delivered treatment session recorded.", "success")
        return redirect(url_for("case_detail", case_id=case_id))

    @app.route("/cases/<int:case_id>/complete", methods=["POST"])
    @login_required("SPECIALIST")
    def complete_case(case_id):
        case = db.query_one("SELECT * FROM medical_cases WHERE case_id = %s", (case_id,))
        if not case or not can_view_clinical(case):
            abort(403)
        if not require_patient_lock(case["patient_id"]):
            return redirect(url_for("case_detail", case_id=case_id))
        explanation = request.form.get("variance_explanation", "").strip() or None
        db.execute(
            "UPDATE medical_cases SET status = 'COMPLETED', completed_date = CURDATE(), "
            "audit_status = 'PENDING', variance_explanation = %s WHERE case_id = %s",
            (explanation, case_id),
        )
        db.commit()
        flash("Case marked as COMPLETED and submitted to Finance for cost audit.", "success")
        return redirect(url_for("case_detail", case_id=case_id))

    @app.route("/cases/<int:case_id>/upload", methods=["POST"])
    @login_required("SPECIALIST")
    def upload_attachment(case_id):
        case = db.query_one("SELECT * FROM medical_cases WHERE case_id = %s", (case_id,))
        if not case or not can_view_clinical(case):
            abort(403)
        if not require_patient_lock(case["patient_id"]):
            return redirect(url_for("case_detail", case_id=case_id))
        file = request.files.get("file")
        if not file or not file.filename:
            flash("Please choose a file to upload.", "error")
            return redirect(url_for("case_detail", case_id=case_id))
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        if ext not in current_app.config["ALLOWED_EXTENSIONS"]:
            flash("File type .%s is not allowed." % ext, "error")
            return redirect(url_for("case_detail", case_id=case_id))
        saved_name = "%s.%s" % (uuid.uuid4().hex[:12], ext)
        file.save(os.path.join(current_app.config["UPLOAD_DIR"], saved_name))
        db.execute(
            "INSERT INTO attachments (case_id, file_name, file_path, file_type, description, uploaded_by) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (case_id, file.filename, "uploads/" + saved_name,
             request.form.get("file_type", "OTHER"),
             request.form.get("description", "").strip() or file.filename,
             g.user["user_id"]),
        )
        db.commit()
        flash("Attachment uploaded.", "success")
        return redirect(url_for("case_detail", case_id=case_id))

    @app.route("/attachments/<int:attachment_id>")
    @login_required()
    def download_attachment(attachment_id):
        att = db.query_one(
            "SELECT a.*, c.specialist_id FROM attachments a "
            "JOIN medical_cases c ON c.case_id = a.case_id WHERE a.attachment_id = %s",
            (attachment_id,),
        )
        if not att:
            abort(404)
        if not can_view_clinical(att):
            abort(403)
        filename = os.path.basename(att["file_path"])
        return send_from_directory(current_app.config["UPLOAD_DIR"], filename, download_name=att["file_name"])

    # ======================================= 5. APPOINTMENTS & REMINDERS

    @app.route("/appointments")
    @login_required()
    def appointments():
        rows = db.query(
            "SELECT a.*, CONCAT(p.first_name, ' ', p.last_name) AS patient_name, "
            "       u.full_name AS specialist_name, sp.specialty_name, sp.department_name "
            "FROM appointments a "
            "JOIN patients p ON p.patient_id = a.patient_id "
            "JOIN specialists s ON s.specialist_id = a.specialist_id "
            "JOIN users u ON u.user_id = s.user_id "
            "JOIN specialties sp ON sp.specialty_id = s.specialty_id "
            "ORDER BY a.appointment_date DESC, a.start_time DESC"
        )
        pts = db.query("SELECT patient_id, first_name, last_name FROM patients ORDER BY last_name")
        specs = db.query(
            "SELECT s.specialist_id, u.full_name, sp.specialty_name "
            "FROM specialists s JOIN users u ON u.user_id = s.user_id "
            "JOIN specialties sp ON sp.specialty_id = s.specialty_id ORDER BY u.full_name"
        )
        return render_template("appointments.html", appointments=rows, patients=pts, specialists=specs)

    @app.route("/appointments/new", methods=["POST"])
    @login_required("RECEPTION", "SYSADMIN")
    def create_appointment():
        start = request.form["start_time"]
        duration = int(request.form.get("duration_minutes") or 30)
        end_time = compute_end_time(start, duration)
        db.execute(
            "INSERT INTO appointments (patient_id, specialist_id, room, appointment_date, start_time, "
            "duration_minutes, end_time, appointment_type, status, reminder_method, reminder_hours_before) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'CONFIRMED', %s, %s)",
            (
                int(request.form["patient_id"]),
                int(request.form["specialist_id"]),
                request.form.get("room", "").strip() or None,
                request.form["appointment_date"],
                start + ":00",
                duration,
                end_time,
                request.form.get("appointment_type", "Consultation").strip(),
                request.form.get("reminder_method", "EMAIL"),
                int(request.form.get("reminder_hours_before") or 24),
            ),
        )
        db.commit()
        flash("Appointment scheduled.", "success")
        return redirect(url_for("appointments"))

    @app.route("/appointments/<int:appointment_id>/status", methods=["POST"])
    @login_required("RECEPTION", "SYSADMIN")
    def update_appointment_status(appointment_id):
        new_status = request.form["status"]
        db.execute("UPDATE appointments SET status = %s WHERE appointment_id = %s", (new_status, appointment_id))
        db.commit()
        flash("Appointment updated to %s." % new_status, "info")
        return redirect(url_for("appointments"))

    @app.route("/appointments/send-reminders", methods=["POST"])
    @login_required("RECEPTION", "SYSADMIN")
    def send_reminders():
        due = db.query(
            "SELECT a.*, CONCAT(p.first_name, ' ', p.last_name) AS patient_name, p.email, p.phone "
            "FROM appointments a JOIN patients p ON p.patient_id = a.patient_id "
            "WHERE a.status IN ('PENDING', 'CONFIRMED') AND a.reminder_method <> 'NONE' AND a.reminder_status = 'PENDING'"
        )
        sent = 0
        for appt in due:
            target = appt["email"] if appt["reminder_method"] == "EMAIL" else appt["phone"]
            if target:
                out_path = os.path.join(current_app.config["OUTBOX_DIR"], "reminder_%d.txt" % appt["appointment_id"])
                with open(out_path, "w", encoding="utf-8") as fh:
                    fh.write("To: %s (%s)\nAppointment on %s at %s\n" % (
                        target, appt["reminder_method"], appt["appointment_date"], appt["start_time"]
                    ))
                db.execute(
                    "UPDATE appointments SET reminder_status = 'SENT', reminder_sent_at = NOW() "
                    "WHERE appointment_id = %s",
                    (appt["appointment_id"],),
                )
                sent += 1
            else:
                db.execute("UPDATE appointments SET reminder_status = 'FAILED' WHERE appointment_id = %s",
                           (appt["appointment_id"],))
        db.commit()
        flash("Sent %d appointment reminder(s) (saved to outbox/)." % sent, "success")
        return redirect(url_for("appointments"))

    # ======================================= 6. FINANCE, AUDITS & PAY

    @app.route("/finance")
    @login_required("FINANCE", "RECEPTION", "SYSADMIN")
    def finance():
        start_date = request.args.get("start_date", "2026-01-01")
        end_date = request.args.get("end_date", "2026-12-31")
        cases = db.query("SELECT * FROM v_case_summary ORDER BY case_id DESC")
        patients_summary = db.query("SELECT * FROM v_patient_summary ORDER BY patient_id")
        eligible = db.query(
            "SELECT c.case_id, u.full_name AS specialist_name, s.specialist_id, s.payment_type, s.payment_rate, "
            "       c.approved_amount, COUNT(ts.session_id) AS sessions_count "
            "FROM medical_cases c "
            "JOIN specialists s ON s.specialist_id = c.specialist_id "
            "JOIN users u ON u.user_id = s.user_id "
            "LEFT JOIN treatment_sessions ts ON ts.case_id = c.case_id "
            "WHERE c.status = 'COMPLETED' AND c.audit_status = 'APPROVED' "
            "  AND c.case_id NOT IN (SELECT case_id FROM specialist_payments) "
            "GROUP BY c.case_id, u.full_name, s.specialist_id, s.payment_type, s.payment_rate, c.approved_amount"
        )
        spec_payments = db.query(
            "SELECT sp.*, u.full_name AS specialist_name, a.full_name AS approved_by_name "
            "FROM specialist_payments sp "
            "JOIN specialists s ON s.specialist_id = sp.specialist_id "
            "JOIN users u ON u.user_id = s.user_id "
            "LEFT JOIN users a ON a.user_id = sp.approved_by "
            "ORDER BY sp.payment_id DESC"
        )
        period_report = db.query(
            "SELECT transaction_type, COUNT(*) AS tx_count, SUM(amount) AS total_amount "
            "FROM financial_transactions "
            "WHERE status = 'POSTED' AND transaction_date BETWEEN %s AND %s "
            "GROUP BY transaction_type",
            (start_date, end_date),
        )
        audits = db.query(
            "SELECT a.*, u.full_name AS user_name "
            "FROM audit_log a LEFT JOIN users u ON u.user_id = a.user_id "
            "ORDER BY a.audit_id DESC LIMIT 25"
        )
        return render_template(
            "finance.html",
            cases=cases,
            patients_summary=patients_summary,
            eligible=eligible,
            spec_payments=spec_payments,
            period_report=period_report,
            audits=audits,
            start_date=start_date,
            end_date=end_date,
        )

    @app.route("/cases/<int:case_id>/audit", methods=["POST"])
    @login_required("FINANCE", "SYSADMIN")
    def audit_case(case_id):
        decision = request.form["decision"]
        amount = float(request.form["approved_amount"]) if decision == "APPROVED" else None
        notes = request.form.get("audit_notes", "").strip() or None
        db.execute(
            "UPDATE medical_cases SET audit_status = %s, approved_amount = %s, "
            "audited_by = %s, audited_at = NOW(), audit_notes = %s WHERE case_id = %s",
            (decision, amount, g.user["user_id"], notes, case_id),
        )
        if decision == "APPROVED" and amount and amount > 0:
            ref = "INV-%s" % uuid.uuid4().hex[:6].upper()
            db.execute(
                "INSERT INTO financial_transactions (case_id, reference_code, transaction_type, amount, "
                "transaction_date, status, recorded_by, notes) "
                "VALUES (%s, %s, 'INVOICE', %s, CURDATE(), 'POSTED', %s, 'Issued on audit approval')",
                (case_id, ref, amount, g.user["user_id"]),
            )
        db.commit()
        flash("Case #%d audit marked %s (logged automatically by trigger)." % (case_id, decision), "success")
        return redirect(request.referrer or url_for("finance"))

    @app.route("/cases/<int:case_id>/payment", methods=["POST"])
    @login_required("FINANCE", "RECEPTION", "SYSADMIN")
    def record_patient_payment(case_id):
        amount = float(request.form["amount"])
        method = request.form["payment_method"]
        ref = "PAY-%s" % uuid.uuid4().hex[:6].upper()
        tid = db.execute(
            "INSERT INTO financial_transactions (case_id, reference_code, transaction_type, amount, "
            "transaction_date, payment_method, status, recorded_by, notes) "
            "VALUES (%s, %s, 'PAYMENT', %s, CURDATE(), %s, 'POSTED', %s, %s)",
            (case_id, ref, amount, method, g.user["user_id"], request.form.get("notes", "").strip() or None),
        )
        log_audit("PAYMENT", tid, "CREATE", None, "case=%d, amount=%.2f" % (case_id, amount))
        db.commit()
        flash("Patient payment of €%.2f recorded (%s)." % (amount, ref), "success")
        return redirect(url_for("case_detail", case_id=case_id))

    @app.route("/finance/specialist-pay/<int:case_id>", methods=["POST"])
    @login_required("FINANCE", "SYSADMIN")
    def calculate_specialist_payment(case_id):
        row = db.query_one(
            "SELECT c.case_id, c.approved_amount, s.specialist_id, s.payment_type, s.payment_rate, "
            "       COUNT(ts.session_id) AS sessions_count "
            "FROM medical_cases c "
            "JOIN specialists s ON s.specialist_id = c.specialist_id "
            "LEFT JOIN treatment_sessions ts ON ts.case_id = c.case_id "
            "WHERE c.case_id = %s "
            "GROUP BY c.case_id, c.approved_amount, s.specialist_id, s.payment_type, s.payment_rate",
            (case_id,),
        )
        if not row:
            abort(404)
        eligible_amt = float(row["approved_amount"] or 0)
        rate = float(row["payment_rate"])
        sessions_count = int(row["sessions_count"])
        payout = round(eligible_amt * rate / 100.0, 2) if row["payment_type"] == "PERCENTAGE" else round(sessions_count * rate, 2)
        pid = db.execute(
            "INSERT INTO specialist_payments (specialist_id, case_id, calculation_basis, rate_used, "
            "eligible_amount, sessions_count, amount, status, calculation_date) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, 'CALCULATED', CURDATE())",
            (row["specialist_id"], case_id, row["payment_type"], rate, eligible_amt, sessions_count, payout),
        )
        log_audit("SPECIALIST_PAYMENT", pid, "CALCULATED", None, "case=%d, amount=%.2f" % (case_id, payout))
        db.commit()
        flash("Specialist payment calculated: €%.2f." % payout, "success")
        return redirect(url_for("finance"))

    @app.route("/finance/specialist-pay/<int:payment_id>/mark-paid", methods=["POST"])
    @login_required("FINANCE", "SYSADMIN")
    def mark_specialist_paid(payment_id):
        ref = request.form.get("payment_reference", "").strip() or ("TRF-" + uuid.uuid4().hex[:6].upper())
        db.execute(
            "UPDATE specialist_payments SET status = 'PAID', approved_by = %s, "
            "payment_reference = %s, paid_date = CURDATE() WHERE payment_id = %s",
            (g.user["user_id"], ref, payment_id),
        )
        log_audit("SPECIALIST_PAYMENT", payment_id, "PAID", "CALCULATED", "ref=" + ref)
        db.commit()
        flash("Specialist payment marked PAID (%s)." % ref, "success")
        return redirect(url_for("finance"))
