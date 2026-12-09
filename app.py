"""Simple single-file Flask web app built around the Fall 2026 Medical Center demo."""
import os
import uuid
from datetime import date, datetime, timedelta

import pymysql
from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_from_directory, session, url_for)
from pymysql.cursors import DictCursor

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Load .env if present
env_path = os.path.join(BASE_DIR, ".env")
if os.path.exists(env_path):
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "student-demo-secret")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
OUTBOX_DIR = os.path.join(BASE_DIR, "outbox")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTBOX_DIR, exist_ok=True)


# ----------------------------- database helpers -----------------------------

def get_db():
    if "db" not in g:
        g.db = pymysql.connect(
            host=os.environ.get("DB_HOST", "127.0.0.1"),
            port=int(os.environ.get("DB_PORT", "3306")),
            user=os.environ.get("DB_USER", "root"),
            password=os.environ.get("DB_PASSWORD", ""),
            database=os.environ.get("DB_NAME", "medical_center"),
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False,
        )
    return g.db


@app.teardown_appcontext
def close_db(_err=None):
    conn = g.pop("db", None)
    if conn:
        conn.close()


def query(sql, params=()):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def query_one(sql, params=()):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def run(sql, params=()):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return cur.lastrowid


def log_audit(entity, record_id, action, old_v=None, new_v=None):
    uid = g.user["user_id"] if g.get("user") else None
    run("INSERT INTO audit_log (user_id, entity, record_id, action, old_value, new_value) "
        "VALUES (%s, %s, %s, %s, %s, %s)", (uid, entity, record_id, action, old_v, new_v))


def get_lock(patient_id):
    return query_one(
        "SELECT l.*, u.full_name AS locked_by_name, w.full_name AS waiting_name "
        "FROM record_locks l JOIN users u ON u.user_id = l.locked_by "
        "LEFT JOIN users w ON w.user_id = l.waiting_user_id "
        "WHERE l.patient_id = %s AND l.expires_at > NOW()", (patient_id,))


def has_lock(patient_id):
    lock = get_lock(patient_id)
    if not lock or lock["locked_by"] != g.user["user_id"]:
        if lock:
            flash("Record is currently being edited by %s. Please wait or request access." % lock["locked_by_name"], "error")
        else:
            flash("Click 'Open for Editing' first to acquire the editing lock.", "error")
        return False
    run("UPDATE record_locks SET expires_at = NOW() + INTERVAL 15 MINUTE WHERE patient_id = %s", (patient_id,))
    return True


@app.template_filter("hm")
def hm(val):
    if isinstance(val, timedelta):
        s = int(val.total_seconds())
        return "%02d:%02d" % ((s // 3600) % 24, (s % 3600) // 60)
    return str(val)[:5] if val else ""


@app.before_request
def load_user():
    g.user = None
    if session.get("user_id"):
        g.user = query_one(
            "SELECT u.*, s.specialist_id, s.specialty_id, sp.specialty_name "
            "FROM users u LEFT JOIN specialists s ON s.user_id = u.user_id "
            "LEFT JOIN specialties sp ON sp.specialty_id = s.specialty_id "
            "WHERE u.user_id = %s AND u.is_active = TRUE", (session["user_id"],))


@app.errorhandler(pymysql.MySQLError)
def db_error(err):
    if "db" in g:
        g.db.rollback()
    msg = str(err.args[1]) if len(err.args) > 1 else str(err)
    flash("Database error: " + msg, "error")
    if request.method == "POST":
        return redirect(request.referrer or url_for("dashboard"))
    return "<h2>Database Error</h2><p>%s</p><p>Check that MySQL is running and setup_db.py has been run.</p>" % msg, 500


# ----------------------------- 1. auth & dashboard --------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = query_one(
            "SELECT * FROM users WHERE username = %s AND password = %s AND is_active = TRUE",
            (request.form["username"].strip(), request.form["password"].strip()))
        if not user:
            flash("Wrong username or password.", "error")
            return redirect(url_for("login"))
        session["user_id"] = user["user_id"]
        flash("Signed in as %s." % user["full_name"], "ok")
        return redirect(url_for("dashboard"))
    users = query(
        "SELECT u.username, u.full_name, u.role, sp.specialty_name "
        "FROM users u LEFT JOIN specialists s ON s.user_id = u.user_id "
        "LEFT JOIN specialties sp ON sp.specialty_id = s.specialty_id "
        "WHERE u.is_active = TRUE ORDER BY u.user_id")
    return render_template("login.html", users=users)


@app.route("/logout", methods=["POST"])
def logout():
    if g.user:
        run("DELETE FROM record_locks WHERE locked_by = %s", (g.user["user_id"],))
        get_db().commit()
    session.clear()
    flash("Signed out and released any editing locks.", "info")
    return redirect(url_for("login"))


@app.route("/")
def dashboard():
    if not g.user:
        return redirect(url_for("login"))
    stats = {
        "patients": query_one("SELECT COUNT(*) AS n FROM patients")["n"],
        "appointments": query_one("SELECT COUNT(*) AS n FROM appointments WHERE status IN ('PENDING','CONFIRMED')")["n"],
        "active_cases": query_one("SELECT COUNT(*) AS n FROM medical_cases WHERE status IN ('OPEN','IN_TREATMENT')")["n"],
        "outstanding": query_one("SELECT COALESCE(SUM(invoiced - paid), 0) AS n FROM v_case_summary")["n"],
    }
    upcoming = query(
        "SELECT a.*, CONCAT(p.first_name,' ',p.last_name) AS patient_name, u.full_name AS specialist_name, sp.specialty_name "
        "FROM appointments a JOIN patients p ON p.patient_id=a.patient_id "
        "JOIN specialists s ON s.specialist_id=a.specialist_id JOIN users u ON u.user_id=s.user_id "
        "JOIN specialties sp ON sp.specialty_id=s.specialty_id "
        "WHERE a.status IN ('PENDING','CONFIRMED') ORDER BY a.appointment_date, a.start_time LIMIT 8")
    alerts = query(
        "SELECT * FROM v_patient_summary WHERE budget > 0 AND (total_estimated > budget OR total_actual > budget)")
    audit_queue = query("SELECT * FROM v_case_summary WHERE status='COMPLETED' AND audit_status='PENDING'")
    my_cases = []
    if g.user["role"] == "SPECIALIST":
        my_cases = query(
            "SELECT c.*, CONCAT(p.first_name,' ',p.last_name) AS patient_name "
            "FROM medical_cases c JOIN patients p ON p.patient_id=c.patient_id "
            "WHERE c.specialist_id=%s ORDER BY c.case_id DESC", (g.user["specialist_id"],))
    return render_template("dashboard.html", stats=stats, upcoming=upcoming, alerts=alerts,
                           audit_queue=audit_queue, my_cases=my_cases)


@app.route("/demo")
def demo_guide():
    if not g.user:
        return redirect(url_for("login"))
    return render_template("demo.html")


# ----------------------------- 2. patients & locks --------------------------

@app.route("/patients")
def patients():
    if not g.user:
        return redirect(url_for("login"))
    q = request.args.get("q", "").strip()
    sql = (
        "SELECT p.*, s.budget, s.total_actual, (s.total_invoiced - s.total_paid) AS due, "
        "       (SELECT u.full_name FROM record_locks l JOIN users u ON u.user_id=l.locked_by "
        "        WHERE l.patient_id=p.patient_id AND l.expires_at > NOW()) AS locked_by_name "
        "FROM patients p JOIN v_patient_summary s ON s.patient_id = p.patient_id "
    )
    if q:
        like = "%%%s%%" % q
        rows = query(sql + "WHERE p.first_name LIKE %s OR p.last_name LIKE %s OR p.phone LIKE %s ORDER BY p.patient_id",
                     (like, like, like))
    else:
        rows = query(sql + "ORDER BY p.patient_id")
    return render_template("patients.html", patients=rows, q=q)


@app.route("/patients/add", methods=["POST"])
def add_patient():
    if not g.user or g.user["role"] not in ("RECEPTION", "SYSADMIN"):
        abort(403)
    pid = run(
        "INSERT INTO patients (first_name, last_name, date_of_birth, phone, email, address, "
        "emergency_contact, allergies, medical_notes, registration_date) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (request.form["first_name"].strip(), request.form["last_name"].strip(), request.form["date_of_birth"],
         request.form["phone"].strip(), request.form.get("email") or None, request.form.get("address") or None,
         request.form.get("emergency_contact") or None, request.form.get("allergies") or None,
         request.form.get("medical_notes") or None, date.today().isoformat()))
    log_audit("PATIENT", pid, "CREATE", None, request.form["first_name"] + " " + request.form["last_name"])
    get_db().commit()
    flash("Patient #%d registered." % pid, "ok")
    return redirect(url_for("patient_view", patient_id=pid))


@app.route("/patient/<int:patient_id>")
def patient_view(patient_id):
    if not g.user:
        return redirect(url_for("login"))
    patient = query_one("SELECT * FROM patients WHERE patient_id = %s", (patient_id,))
    if not patient:
        abort(404)
    lock = get_lock(patient_id)
    mine = bool(lock and lock["locked_by"] == g.user["user_id"])
    summary = query_one("SELECT * FROM v_patient_summary WHERE patient_id = %s", (patient_id,))
    cases = query(
        "SELECT c.*, sp.specialty_name, sp.department_name, u.full_name AS specialist_name, "
        "       v.estimated_cost, v.actual_cost, v.invoiced, v.paid "
        "FROM medical_cases c JOIN specialties sp ON sp.specialty_id = c.specialty_id "
        "JOIN specialists s ON s.specialist_id = c.specialist_id JOIN users u ON u.user_id = s.user_id "
        "JOIN v_case_summary v ON v.case_id = c.case_id WHERE c.patient_id = %s ORDER BY c.case_id",
        (patient_id,))
    appts = query(
        "SELECT a.*, u.full_name AS specialist_name, sp.specialty_name "
        "FROM appointments a JOIN specialists s ON s.specialist_id=a.specialist_id "
        "JOIN users u ON u.user_id=s.user_id JOIN specialties sp ON sp.specialty_id=s.specialty_id "
        "WHERE a.patient_id=%s ORDER BY a.appointment_date DESC, a.start_time DESC", (patient_id,))
    return render_template("patient.html", patient=patient, lock=lock, mine=mine,
                           summary=summary, cases=cases, appointments=appts)


@app.route("/patient/<int:patient_id>/lock", methods=["POST"])
def lock_patient(patient_id):
    if not g.user:
        return redirect(url_for("login"))
    run("DELETE FROM record_locks WHERE patient_id = %s AND expires_at <= NOW()", (patient_id,))
    lock = get_lock(patient_id)
    if lock and lock["locked_by"] != g.user["user_id"]:
        flash("Locked by %s until %s." % (lock["locked_by_name"], lock["expires_at"].strftime("%H:%M")), "error")
    elif not lock:
        run("INSERT INTO record_locks (patient_id, locked_by, expires_at) "
            "VALUES (%s, %s, NOW() + INTERVAL 15 MINUTE)", (patient_id, g.user["user_id"]))
        log_audit("LOCK", patient_id, "ACQUIRED", None, g.user["full_name"])
        flash("Editing lock acquired (15 min lease).", "ok")
    get_db().commit()
    return redirect(url_for("patient_view", patient_id=patient_id))


@app.route("/patient/<int:patient_id>/unlock", methods=["POST"])
def unlock_patient(patient_id):
    if not g.user:
        return redirect(url_for("login"))
    if g.user["role"] == "SYSADMIN":
        run("DELETE FROM record_locks WHERE patient_id = %s", (patient_id,))
    else:
        run("DELETE FROM record_locks WHERE patient_id = %s AND locked_by = %s", (patient_id, g.user["user_id"]))
    log_audit("LOCK", patient_id, "RELEASED", g.user["full_name"], None)
    get_db().commit()
    flash("Editing lock released.", "info")
    return redirect(url_for("patient_view", patient_id=patient_id))


@app.route("/patient/<int:patient_id>/wait", methods=["POST"])
def request_access(patient_id):
    if not g.user:
        return redirect(url_for("login"))
    run("UPDATE record_locks SET waiting_user_id = %s WHERE patient_id = %s AND expires_at > NOW()",
        (g.user["user_id"], patient_id))
    get_db().commit()
    flash("Access request sent to the current editor.", "info")
    return redirect(url_for("patient_view", patient_id=patient_id))


@app.route("/patient/<int:patient_id>/edit", methods=["POST"])
def edit_patient(patient_id):
    if not g.user or not has_lock(patient_id):
        return redirect(url_for("patient_view", patient_id=patient_id))
    run("UPDATE patients SET phone=%s, email=%s, address=%s, emergency_contact=%s, allergies=%s, medical_notes=%s WHERE patient_id=%s",
        (request.form["phone"], request.form.get("email") or None, request.form.get("address") or None,
         request.form.get("emergency_contact") or None, request.form.get("allergies") or None,
         request.form.get("medical_notes") or None, patient_id))
    log_audit("PATIENT", patient_id, "UPDATE", None, "Updated patient details")
    get_db().commit()
    flash("Patient details saved.", "ok")
    return redirect(url_for("patient_view", patient_id=patient_id))


@app.route("/patient/<int:patient_id>/budget", methods=["POST"])
def add_budget(patient_id):
    if not g.user or g.user["role"] not in ("RECEPTION", "FINANCE", "SYSADMIN"):
        abort(403)
    alloc = float(request.form["allocated_amount"])
    appr = float(request.form.get("approved_amount") or alloc)
    run("UPDATE budgets SET effective_to = CURDATE() WHERE patient_id = %s AND case_id IS NULL AND effective_to IS NULL", (patient_id,))
    bid = run("INSERT INTO budgets (patient_id, allocated_amount, approved_amount, status, effective_from, approved_by, notes) "
              "VALUES (%s, %s, %s, 'APPROVED', CURDATE(), %s, %s)",
              (patient_id, alloc, appr, g.user["user_id"], request.form.get("notes") or None))
    log_audit("BUDGET", bid, "APPROVED", None, "approved=%.2f" % appr)
    get_db().commit()
    flash("Patient budget set to €%.2f." % appr, "ok")
    return redirect(url_for("patient_view", patient_id=patient_id))


# ----------------------------- 3. cases & clinical --------------------------

@app.route("/patient/<int:patient_id>/cases/add", methods=["POST"])
def add_case(patient_id):
    if not g.user or g.user["role"] != "SPECIALIST":
        abort(403)
    if not has_lock(patient_id):
        return redirect(url_for("patient_view", patient_id=patient_id))
    cid = run("INSERT INTO medical_cases (patient_id, specialty_id, specialist_id, title, diagnosis, status, opened_date) "
              "VALUES (%s, %s, %s, %s, %s, 'IN_TREATMENT', CURDATE())",
              (patient_id, g.user["specialty_id"], g.user["specialist_id"],
               request.form["title"].strip(), request.form.get("diagnosis") or None))
    log_audit("CASE", cid, "CREATE", None, request.form["title"].strip())
    get_db().commit()
    flash("Opened new %s case #%d." % (g.user["specialty_name"], cid), "ok")
    return redirect(url_for("case_view", case_id=cid))


@app.route("/case/<int:case_id>")
def case_view(case_id):
    if not g.user:
        return redirect(url_for("login"))
    case = query_one(
        "SELECT c.*, p.first_name, p.last_name, sp.specialty_name, sp.department_name, u.full_name AS specialist_name "
        "FROM medical_cases c JOIN patients p ON p.patient_id = c.patient_id "
        "JOIN specialties sp ON sp.specialty_id = c.specialty_id "
        "JOIN specialists s ON s.specialist_id = c.specialist_id JOIN users u ON u.user_id = s.user_id "
        "WHERE c.case_id = %s", (case_id,))
    if not case:
        abort(404)
    is_owner = (g.user["role"] == "SPECIALIST" and g.user["specialist_id"] == case["specialist_id"])
    is_admin = g.user["role"] in ("FINANCE", "RECEPTION", "SYSADMIN")
    if not is_owner and not is_admin:
        abort(403)

    lock = get_lock(case["patient_id"])
    mine = bool(lock and lock["locked_by"] == g.user["user_id"])
    summary = query_one("SELECT * FROM v_case_summary WHERE case_id = %s", (case_id,))
    plans = query("SELECT * FROM treatment_plans WHERE case_id = %s ORDER BY plan_id", (case_id,))
    sessions = query("SELECT * FROM treatment_sessions WHERE case_id = %s ORDER BY session_date, session_id", (case_id,))
    txs = query("SELECT * FROM financial_transactions WHERE case_id = %s ORDER BY transaction_id", (case_id,))
    records, files = [], []
    if is_owner:
        tbl = {"Dentistry": "dental_records", "Podiatry": "podiatry_records"}.get(case["specialty_name"], "physio_records")
        records = query("SELECT * FROM " + tbl + " WHERE case_id = %s ORDER BY visit_date DESC", (case_id,))
        files = query("SELECT a.*, u.full_name AS uploaded_by_name FROM attachments a JOIN users u ON u.user_id=a.uploaded_by WHERE a.case_id = %s ORDER BY a.attachment_id DESC", (case_id,))
    return render_template("case.html", case=case, summary=summary, is_owner=is_owner, is_admin=is_admin,
                           mine=mine, plans=plans, sessions=sessions, txs=txs, records=records,
                           files=files, today=date.today().isoformat())


@app.route("/case/<int:case_id>/record", methods=["POST"])
def add_record(case_id):
    case = query_one("SELECT c.*, sp.specialty_name FROM medical_cases c JOIN specialties sp ON sp.specialty_id=c.specialty_id WHERE c.case_id=%s", (case_id,))
    if not g.user or g.user.get("specialist_id") != case["specialist_id"]:
        abort(403)
    if not has_lock(case["patient_id"]):
        return redirect(url_for("case_view", case_id=case_id))
    d, obs, notes = request.form["visit_date"], request.form["observations"], request.form.get("doctors_notes") or None
    if case["specialty_name"] == "Dentistry":
        run("INSERT INTO dental_records (case_id, visit_date, affected_teeth, treatment_type, observations, doctors_notes) VALUES (%s,%s,%s,%s,%s,%s)",
            (case_id, d, request.form.get("affected_teeth"), request.form.get("treatment_type"), obs, notes))
    elif case["specialty_name"] == "Podiatry":
        run("INSERT INTO podiatry_records (case_id, visit_date, affected_area, treatment_type, gait_notes, skin_condition, nail_condition, mobility, observations, doctors_notes) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (case_id, d, request.form.get("affected_area"), request.form.get("treatment_type"), request.form.get("gait_notes"),
             request.form.get("skin_condition"), request.form.get("nail_condition"), request.form.get("mobility"), obs, notes))
    else:
        run("INSERT INTO physio_records (case_id, visit_date, body_area, range_of_motion, exercise_plan, observations, doctors_notes) VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (case_id, d, request.form.get("body_area"), request.form.get("range_of_motion"), request.form.get("exercise_plan"), obs, notes))
    get_db().commit()
    flash("Specialty clinical record saved.", "ok")
    return redirect(url_for("case_view", case_id=case_id))


@app.route("/case/<int:case_id>/plan", methods=["POST"])
def add_plan(case_id):
    case = query_one("SELECT * FROM medical_cases WHERE case_id=%s", (case_id,))
    if not g.user or g.user.get("specialist_id") != case["specialist_id"]:
        abort(403)
    if not has_lock(case["patient_id"]):
        return redirect(url_for("case_view", case_id=case_id))
    est = float(request.form["estimated_cost"])
    pid = run("INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost) VALUES (%s,%s,%s,%s)",
              (case_id, request.form["procedure_name"], int(request.form.get("sessions_planned") or 1), est))
    log_audit("ESTIMATE", pid, "CREATE", None, "estimated=%.2f" % est)
    get_db().commit()
    flash("Estimated plan item added.", "ok")
    return redirect(url_for("case_view", case_id=case_id))


@app.route("/case/<int:case_id>/plan/<int:plan_id>/approve", methods=["POST"])
def approve_plan(case_id, plan_id):
    if not g.user or g.user["role"] not in ("RECEPTION", "FINANCE", "SYSADMIN"):
        abort(403)
    run("UPDATE treatment_plans SET approval_status='APPROVED', approved_by=%s WHERE plan_id=%s", (g.user["user_id"], plan_id))
    log_audit("ESTIMATE", plan_id, "APPROVED", "PENDING", "APPROVED")
    get_db().commit()
    flash("Treatment plan approved.", "ok")
    return redirect(url_for("case_view", case_id=case_id))


@app.route("/case/<int:case_id>/session", methods=["POST"])
def add_session(case_id):
    case = query_one("SELECT * FROM medical_cases WHERE case_id=%s", (case_id,))
    if not g.user or g.user.get("specialist_id") != case["specialist_id"]:
        abort(403)
    if not has_lock(case["patient_id"]):
        return redirect(url_for("case_view", case_id=case_id))
    cost = float(request.form["actual_cost"])
    sid = run("INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost) VALUES (%s,%s,%s,%s,%s)",
              (case_id, g.user["specialist_id"], request.form["session_date"], request.form["procedure_done"], cost))
    log_audit("ACTUAL_COST", sid, "CREATE", None, "actual=%.2f" % cost)
    get_db().commit()
    flash("Delivered session recorded.", "ok")
    return redirect(url_for("case_view", case_id=case_id))


@app.route("/case/<int:case_id>/complete", methods=["POST"])
def complete_case(case_id):
    case = query_one("SELECT * FROM medical_cases WHERE case_id=%s", (case_id,))
    if not g.user or g.user.get("specialist_id") != case["specialist_id"]:
        abort(403)
    if not has_lock(case["patient_id"]):
        return redirect(url_for("case_view", case_id=case_id))
    run("UPDATE medical_cases SET status='COMPLETED', completed_date=CURDATE(), audit_status='PENDING', variance_explanation=%s WHERE case_id=%s",
        (request.form.get("variance_explanation") or None, case_id))
    get_db().commit()
    flash("Case marked COMPLETED and submitted for Finance audit.", "ok")
    return redirect(url_for("case_view", case_id=case_id))


@app.route("/case/<int:case_id>/upload", methods=["POST"])
def upload_file(case_id):
    case = query_one("SELECT * FROM medical_cases WHERE case_id=%s", (case_id,))
    if not g.user or g.user.get("specialist_id") != case["specialist_id"]:
        abort(403)
    if not has_lock(case["patient_id"]):
        return redirect(url_for("case_view", case_id=case_id))
    f = request.files.get("file")
    if f and f.filename:
        saved = uuid.uuid4().hex[:8] + "_" + os.path.basename(f.filename)
        f.save(os.path.join(UPLOAD_DIR, saved))
        run("INSERT INTO attachments (case_id, file_name, file_path, file_type, description, uploaded_by) VALUES (%s,%s,%s,%s,%s,%s)",
            (case_id, f.filename, "uploads/" + saved, request.form.get("file_type", "OTHER"),
             request.form.get("description") or f.filename, g.user["user_id"]))
        get_db().commit()
        flash("Attachment uploaded.", "ok")
    return redirect(url_for("case_view", case_id=case_id))


@app.route("/file/<int:att_id>")
def download_file(att_id):
    if not g.user:
        return redirect(url_for("login"))
    att = query_one("SELECT a.*, c.specialist_id FROM attachments a JOIN medical_cases c ON c.case_id=a.case_id WHERE a.attachment_id=%s", (att_id,))
    if not att or g.user.get("specialist_id") != att["specialist_id"]:
        abort(403)
    return send_from_directory(UPLOAD_DIR, os.path.basename(att["file_path"]), download_name=att["file_name"])


# ----------------------------- 4. appointments ------------------------------

@app.route("/appointments", methods=["GET", "POST"])
def appointments():
    if not g.user:
        return redirect(url_for("login"))
    if request.method == "POST":
        if g.user["role"] not in ("RECEPTION", "SYSADMIN"):
            abort(403)
        start = request.form["start_time"]
        dur = int(request.form.get("duration_minutes") or 45)
        end = (datetime.strptime(start, "%H:%M") + timedelta(minutes=dur)).strftime("%H:%M:00")
        run("INSERT INTO appointments (patient_id, specialist_id, room, appointment_date, start_time, "
            "duration_minutes, end_time, appointment_type, status, reminder_method, reminder_hours_before) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'CONFIRMED',%s,%s)",
            (int(request.form["patient_id"]), int(request.form["specialist_id"]), request.form.get("room") or None,
             request.form["appointment_date"], start + ":00", dur, end,
             request.form.get("appointment_type", "Initial consultation"),
             request.form.get("reminder_method", "EMAIL"), int(request.form.get("reminder_hours_before") or 24)))
        get_db().commit()
        flash("Appointment scheduled.", "ok")
        return redirect(url_for("appointments"))

    rows = query(
        "SELECT a.*, CONCAT(p.first_name,' ',p.last_name) AS patient_name, u.full_name AS specialist_name, "
        "       sp.specialty_name, sp.department_name "
        "FROM appointments a JOIN patients p ON p.patient_id=a.patient_id "
        "JOIN specialists s ON s.specialist_id=a.specialist_id JOIN users u ON u.user_id=s.user_id "
        "JOIN specialties sp ON sp.specialty_id=s.specialty_id ORDER BY a.appointment_date DESC, a.start_time DESC")
    pts = query("SELECT patient_id, first_name, last_name FROM patients ORDER BY patient_id")
    specs = query("SELECT s.specialist_id, u.full_name, sp.specialty_name FROM specialists s JOIN users u ON u.user_id=s.user_id JOIN specialties sp ON sp.specialty_id=s.specialty_id")
    return render_template("appointments.html", appointments=rows, patients=pts, specialists=specs, today=date.today().isoformat())


@app.route("/appointments/<int:appt_id>/status", methods=["POST"])
def appointment_status(appt_id):
    if not g.user or g.user["role"] not in ("RECEPTION", "SYSADMIN"):
        abort(403)
    run("UPDATE appointments SET status=%s WHERE appointment_id=%s", (request.form["status"], appt_id))
    get_db().commit()
    flash("Appointment status updated.", "info")
    return redirect(url_for("appointments"))


@app.route("/appointments/reminders", methods=["POST"])
def send_reminders():
    if not g.user or g.user["role"] not in ("RECEPTION", "SYSADMIN"):
        abort(403)
    due = query("SELECT a.*, CONCAT(p.first_name,' ',p.last_name) AS patient_name, p.email, p.phone "
                "FROM appointments a JOIN patients p ON p.patient_id=a.patient_id "
                "WHERE a.status IN ('PENDING','CONFIRMED') AND a.reminder_status='PENDING' AND a.reminder_method<>'NONE'")
    for a in due:
        target = a["email"] if a["reminder_method"] == "EMAIL" else a["phone"]
        with open(os.path.join(OUTBOX_DIR, "reminder_%d.txt" % a["appointment_id"]), "w", encoding="utf-8") as fh:
            fh.write("To: %s (%s)\nPatient: %s\nAppointment #%d on %s at %s\n" % (
                target or "N/A", a["reminder_method"], a["patient_name"], a["appointment_id"], a["appointment_date"], a["start_time"]))
        run("UPDATE appointments SET reminder_status='SENT', reminder_sent_at=NOW() WHERE appointment_id=%s", (a["appointment_id"],))
    get_db().commit()
    flash("Sent %d pending reminder(s) (saved in outbox/)." % len(due), "ok")
    return redirect(url_for("appointments"))


# ----------------------------- 5. finance, rules & reports ------------------

@app.route("/finance")
def finance():
    if not g.user or g.user["role"] not in ("FINANCE", "RECEPTION", "SYSADMIN"):
        abort(403)
    start_date = request.args.get("start_date", "2026-01-01")
    end_date = request.args.get("end_date", "2026-12-31")
    cases = query("SELECT * FROM v_case_summary ORDER BY case_id")
    eligible = query(
        "SELECT c.case_id, u.full_name AS specialist_name, s.specialist_id, s.payment_type, s.payment_rate, "
        "       c.approved_amount, COUNT(ts.session_id) AS sessions_count "
        "FROM medical_cases c JOIN specialists s ON s.specialist_id=c.specialist_id JOIN users u ON u.user_id=s.user_id "
        "LEFT JOIN treatment_sessions ts ON ts.case_id=c.case_id "
        "WHERE c.status='COMPLETED' AND c.audit_status='APPROVED' "
        "  AND c.case_id NOT IN (SELECT case_id FROM specialist_payments) "
        "GROUP BY c.case_id, u.full_name, s.specialist_id, s.payment_type, s.payment_rate, c.approved_amount")
    pays = query("SELECT sp.*, u.full_name AS specialist_name FROM specialist_payments sp JOIN specialists s ON s.specialist_id=sp.specialist_id JOIN users u ON u.user_id=s.user_id ORDER BY sp.payment_id DESC")
    rules = query("SELECT s.specialist_id, u.full_name, sp.specialty_name, s.payment_type, s.payment_rate FROM specialists s JOIN users u ON u.user_id=s.user_id JOIN specialties sp ON sp.specialty_id=s.specialty_id ORDER BY s.specialist_id")
    period = query(
        "SELECT transaction_type, COUNT(*) AS tx_count, SUM(amount) AS total_amount "
        "FROM financial_transactions WHERE status='POSTED' AND transaction_date BETWEEN %s AND %s GROUP BY transaction_type",
        (start_date, end_date))
    audits = query("SELECT a.*, u.full_name AS user_name FROM audit_log a LEFT JOIN users u ON u.user_id=a.user_id ORDER BY a.audit_id DESC LIMIT 20")
    return render_template("finance.html", cases=cases, eligible=eligible, pays=pays, rules=rules,
                           period=period, audits=audits, start_date=start_date, end_date=end_date)


@app.route("/finance/rule/<int:specialist_id>", methods=["POST"])
def update_rule(specialist_id):
    if not g.user or g.user["role"] not in ("FINANCE", "SYSADMIN"):
        abort(403)
    ptype, rate = request.form["payment_type"], float(request.form["payment_rate"])
    run("UPDATE specialists SET payment_type=%s, payment_rate=%s WHERE specialist_id=%s", (ptype, rate, specialist_id))
    log_audit("PAYMENT_RULE", specialist_id, "UPDATE", None, "%s %.2f" % (ptype, rate))
    get_db().commit()
    flash("Updated specialist payment rule.", "ok")
    return redirect(url_for("finance"))


@app.route("/case/<int:case_id>/audit", methods=["POST"])
def audit_case(case_id):
    if not g.user or g.user["role"] not in ("FINANCE", "SYSADMIN"):
        abort(403)
    amt = float(request.form["approved_amount"])
    run("UPDATE medical_cases SET audit_status='APPROVED', approved_amount=%s, audited_by=%s, audited_at=NOW(), audit_notes=%s WHERE case_id=%s",
        (amt, g.user["user_id"], request.form.get("audit_notes") or "Verified.", case_id))
    run("INSERT INTO financial_transactions (case_id, reference_code, transaction_type, amount, transaction_date, recorded_by) "
        "VALUES (%s, %s, 'INVOICE', %s, CURDATE(), %s)", (case_id, "INV-" + uuid.uuid4().hex[:6].upper(), amt, g.user["user_id"]))
    get_db().commit()
    flash("Case #%d approved & invoiced (auto-logged by trg_log_cost_audit)." % case_id, "ok")
    return redirect(request.referrer or url_for("finance"))


@app.route("/case/<int:case_id>/pay", methods=["POST"])
def record_payment(case_id):
    if not g.user or g.user["role"] not in ("FINANCE", "RECEPTION", "SYSADMIN"):
        abort(403)
    amt = float(request.form["amount"])
    tid = run("INSERT INTO financial_transactions (case_id, reference_code, transaction_type, amount, transaction_date, payment_method, recorded_by) "
              "VALUES (%s, %s, 'PAYMENT', %s, CURDATE(), %s, %s)",
              (case_id, "PAY-" + uuid.uuid4().hex[:6].upper(), amt, request.form["payment_method"], g.user["user_id"]))
    log_audit("PAYMENT", tid, "CREATE", None, "case=%d, amount=%.2f" % (case_id, amt))
    get_db().commit()
    flash("Recorded €%.2f patient payment." % amt, "ok")
    return redirect(url_for("case_view", case_id=case_id))


@app.route("/finance/pay-specialist/<int:case_id>", methods=["POST"])
def pay_specialist(case_id):
    if not g.user or g.user["role"] not in ("FINANCE", "SYSADMIN"):
        abort(403)
    r = query_one(
        "SELECT c.approved_amount, s.specialist_id, s.payment_type, s.payment_rate, COUNT(ts.session_id) AS cnt "
        "FROM medical_cases c JOIN specialists s ON s.specialist_id=c.specialist_id "
        "LEFT JOIN treatment_sessions ts ON ts.case_id=c.case_id WHERE c.case_id=%s "
        "GROUP BY c.approved_amount, s.specialist_id, s.payment_type, s.payment_rate", (case_id,))
    amt = round(float(r["approved_amount"]) * float(r["payment_rate"]) / 100, 2) if r["payment_type"] == "PERCENTAGE" else round(int(r["cnt"]) * float(r["payment_rate"]), 2)
    pid = run("INSERT INTO specialist_payments (specialist_id, case_id, calculation_basis, rate_used, eligible_amount, sessions_count, amount, calculation_date) "
              "VALUES (%s,%s,%s,%s,%s,%s,%s,CURDATE())",
              (r["specialist_id"], case_id, r["payment_type"], r["payment_rate"], r["approved_amount"], r["cnt"], amt))
    log_audit("SPECIALIST_PAYMENT", pid, "CALCULATED", None, "case=%d, payout=%.2f" % (case_id, amt))
    get_db().commit()
    flash("Calculated specialist payment: €%.2f." % amt, "ok")
    return redirect(url_for("finance"))


@app.route("/finance/mark-paid/<int:pay_id>", methods=["POST"])
def mark_paid(pay_id):
    if not g.user or g.user["role"] not in ("FINANCE", "SYSADMIN"):
        abort(403)
    ref = request.form.get("ref") or ("TRF-" + uuid.uuid4().hex[:5].upper())
    run("UPDATE specialist_payments SET status='PAID', approved_by=%s, payment_reference=%s, paid_date=CURDATE() WHERE payment_id=%s",
        (g.user["user_id"], ref, pay_id))
    log_audit("SPECIALIST_PAYMENT", pay_id, "PAID", "CALCULATED", "ref=" + ref)
    get_db().commit()
    flash("Specialist payment marked PAID (%s)." % ref, "ok")
    return redirect(url_for("finance"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    print("Running at http://127.0.0.1:%d" % port)
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
