"""Appointments and reminders (requirement 4.3)."""
from datetime import date, datetime, timedelta

import pymysql
from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, url_for)

from .. import reminders
from ..db import commit, execute, friendly_db_error, get_db, query, query_one, rollback
from ..security import has_perm, require
from ..services import (FormError, audit, form_choice, form_date, form_int, form_text,
                        get_int_setting, get_setting)

bp = Blueprint("appointments", __name__)

TYPES = ("Initial consultation", "Follow-up", "Treatment session", "Review")
METHODS = ("EMAIL", "SMS", "NONE")
STATUSES = ("PENDING", "CONFIRMED", "COMPLETED", "CANCELLED", "MISSED")
TRANSITIONS = {
    "PENDING": ("CONFIRMED", "COMPLETED", "MISSED", "CANCELLED"),
    "CONFIRMED": ("COMPLETED", "MISSED", "CANCELLED"),
}


def specialists():
    return query(
        "SELECT s.specialist_id, u.full_name, sp.name AS specialty_name, d.name AS department_name "
        "FROM specialist s JOIN app_user u ON u.user_id = s.user_id "
        "JOIN specialty sp ON sp.specialty_id = s.specialty_id "
        "JOIN department d ON d.department_id = sp.department_id "
        "WHERE u.is_active ORDER BY d.name, u.full_name")


def rooms():
    return query("SELECT room_id, name FROM room WHERE is_active ORDER BY name")


# ------------------------------------------------------------------- list

@bp.route("/appointments")
@require("appointment.view")
def index():
    try:
        day = datetime.strptime(request.args.get("date", ""), "%Y-%m-%d").date()
    except ValueError:
        day = date.today()
    mode = request.args.get("view", "day")
    where, params = [], []
    if mode == "upcoming":
        where.append("a.start_at >= CURDATE()")
    else:
        where.append("DATE(a.start_at) = %s")
        params.append(day)

    own_only = g.user["specialist_id"] and not has_perm("appointment.manage")
    specialist_id = request.args.get("specialist_id", type=int)
    if own_only:
        specialist_id = g.user["specialist_id"]          # specialists: own schedule only
    if specialist_id:
        where.append("a.specialist_id = %s")
        params.append(specialist_id)
    status = request.args.get("status", "")
    if status in STATUSES:
        where.append("a.status = %s")
        params.append(status)

    rows = query(
        "SELECT a.*, "
        "  (SELECT n.status FROM notification n WHERE n.appointment_id = a.appointment_id "
        "    AND n.for_start_at = a.start_at ORDER BY n.notification_id DESC LIMIT 1) AS reminder_status "
        "FROM v_appointment a WHERE " + " AND ".join(where) +
        " ORDER BY a.start_at LIMIT 300", params)
    return render_template(
        "appointments/index.html", appointments=rows, day=day, mode=mode, status=status,
        specialist_id=specialist_id, own_only=own_only, specialists=specialists(),
        statuses=STATUSES, transitions=TRANSITIONS, prev_day=day - timedelta(days=1),
        next_day=day + timedelta(days=1))


# ------------------------------------------------------ create / reschedule

def read_form(existing=None):
    patient_id = form_int("patient_id", "Patient")
    specialist_id = form_int("specialist_id", "Specialist")
    room_id = form_int("room_id", "Room", required=False)
    day = form_date("date", "Date")
    time_text = form_text("time", "Time", max_len=5)
    try:
        start_at = datetime.combine(day, datetime.strptime(time_text, "%H:%M").time())
    except ValueError:
        raise FormError("Time must look like 10:30.")
    changed_time = existing is None or existing["start_at"] != start_at
    if changed_time and start_at <= datetime.now():
        raise FormError("The appointment must be in the future.")
    duration = form_int("duration_minutes", "Duration", minimum=5, maximum=480)
    kind = form_choice("appointment_type", "Appointment type", TYPES)
    method = form_choice("reminder_method", "Reminder method", METHODS)
    hours = form_int("reminder_hours_before", "Reminder timing", minimum=0, maximum=336)
    notes = form_text("notes", "Notes", required=False)

    # Lock the rows a booking depends on (always in the same order, so two
    # bookings cannot deadlock). The second of two simultaneous bookings for
    # the same specialist, room or patient waits here and then meets the
    # conflict trigger in the database.
    if not query_one("SELECT patient_id FROM patient WHERE patient_id = %s FOR UPDATE",
                     (patient_id,)):
        raise FormError("Choose a patient.")
    if not query_one("SELECT specialist_id FROM specialist WHERE specialist_id = %s FOR UPDATE",
                     (specialist_id,)):
        raise FormError("Choose a specialist.")
    if room_id and not query_one("SELECT room_id FROM room WHERE room_id = %s AND is_active "
                                 "FOR UPDATE", (room_id,)):
        raise FormError("Choose a valid room.")
    return {"patient_id": patient_id, "specialist_id": specialist_id, "room_id": room_id,
            "start_at": start_at, "duration_minutes": duration, "appointment_type": kind,
            "reminder_method": method, "reminder_hours_before": hours, "notes": notes}


def render_form(appointment, form):
    patients = query("SELECT patient_id, patient_code, first_name, last_name FROM patient "
                     "ORDER BY last_name, first_name")
    return render_template(
        "appointments/form.html", appointment=appointment, form=form, patients=patients,
        specialists=specialists(), rooms=rooms(), types=TYPES, methods=METHODS,
        default_method=get_setting("default_reminder_method", "EMAIL"),
        default_hours=get_int_setting("default_reminder_hours", 24))


@bp.route("/appointments/new", methods=["GET", "POST"])
@require("appointment.manage")
def new():
    if request.method == "POST":
        try:
            data = read_form()
            columns = list(data.keys()) + ["created_by"]
            appointment_id = execute(
                "INSERT INTO appointment (%s) VALUES (%s)"
                % (", ".join(columns), ", ".join(["%s"] * len(columns))),
                list(data.values()) + [g.user["user_id"]])
            row = query_one("SELECT * FROM v_appointment WHERE appointment_id = %s",
                            (appointment_id,))
            audit("APPOINTMENT", appointment_id, "CREATE", patient_id=data["patient_id"],
                  new={"code": row["appointment_code"], "start_at": data["start_at"],
                       "specialist": row["specialist_name"]})
            commit()
            flash("Appointment %s booked for %s with %s (%s)."
                  % (row["appointment_code"], row["start_at"].strftime("%d/%m/%Y %H:%M"),
                     row["specialist_name"], row["department_name"]), "success")
            return redirect(url_for("appointments.index", date=row["start_at"].strftime("%Y-%m-%d")))
        except FormError as error:
            rollback()
            flash(str(error), "error")
        except pymysql.MySQLError as error:          # e.g. the conflict trigger
            message = friendly_db_error(error)
            rollback()
            if not message:
                raise
            flash(message, "error")
    form = request.form if request.method == "POST" else request.args
    return render_form(None, form)


def load_appointment(appointment_id):
    row = query_one("SELECT * FROM v_appointment WHERE appointment_id = %s", (appointment_id,))
    if row is None:
        abort(404)
    return row


@bp.route("/appointments/<int:appointment_id>/edit", methods=["GET", "POST"])
@require("appointment.manage")
def edit(appointment_id):
    appointment = load_appointment(appointment_id)
    if appointment["status"] not in ("PENDING", "CONFIRMED"):
        flash("A %s appointment cannot be rescheduled." % appointment["status"].lower(), "error")
        return redirect(url_for("appointments.index"))
    if request.method == "POST":
        try:
            data = read_form(existing=appointment)
            assignments = ", ".join("%s = %%s" % column for column in data)
            execute("UPDATE appointment SET " + assignments + " WHERE appointment_id = %s",
                    list(data.values()) + [appointment_id])
            if data["start_at"] != appointment["start_at"]:
                audit("APPOINTMENT", appointment_id, "RESCHEDULE",
                      patient_id=data["patient_id"],
                      old={"start_at": appointment["start_at"]}, new={"start_at": data["start_at"]})
            else:
                audit("APPOINTMENT", appointment_id, "UPDATE", patient_id=data["patient_id"])
            commit()
            flash("Appointment %s updated." % appointment["appointment_code"], "success")
            return redirect(url_for("appointments.index",
                                    date=data["start_at"].strftime("%Y-%m-%d")))
        except FormError as error:
            rollback()
            flash(str(error), "error")
        except pymysql.MySQLError as error:          # e.g. the conflict trigger
            message = friendly_db_error(error)
            rollback()
            if not message:
                raise
            flash(message, "error")
        return render_form(appointment, request.form)
    form = {
        "patient_id": appointment["patient_id"], "specialist_id": appointment["specialist_id"],
        "room_id": appointment["room_id"] or "",
        "date": appointment["start_at"].strftime("%Y-%m-%d"),
        "time": appointment["start_at"].strftime("%H:%M"),
        "duration_minutes": appointment["duration_minutes"],
        "appointment_type": appointment["appointment_type"],
        "reminder_method": appointment["reminder_method"],
        "reminder_hours_before": appointment["reminder_hours_before"],
        "notes": appointment["notes"] or "",
    }
    return render_form(appointment, form)


@bp.route("/appointments/<int:appointment_id>/status", methods=["POST"])
@require("appointment.manage")
def set_status(appointment_id):
    appointment = load_appointment(appointment_id)
    new_status = form_choice("status", "Status", STATUSES)
    if new_status not in TRANSITIONS.get(appointment["status"], ()):
        raise FormError("An appointment cannot go from %s to %s."
                        % (appointment["status"].lower(), new_status.lower()))
    if new_status in ("COMPLETED", "MISSED") and appointment["start_at"] > datetime.now():
        raise FormError("An appointment that has not started yet cannot be marked %s."
                        % new_status.lower())
    execute("UPDATE appointment SET status = %s WHERE appointment_id = %s",
            (new_status, appointment_id))
    audit("APPOINTMENT", appointment_id, new_status, patient_id=appointment["patient_id"],
          old={"status": appointment["status"]}, new={"status": new_status})
    commit()
    flash("Appointment %s marked %s." % (appointment["appointment_code"], new_status.lower()),
          "success")
    return redirect(request.referrer or url_for("appointments.index"))


# -------------------------------------------------------------- reminders

@bp.route("/reminders")
@require("reminder.manage")
def reminder_centre():
    due = query(reminders.DUE_SQL)
    log = query(
        "SELECT n.*, a.appointment_code, a.patient_name, a.patient_id "
        "FROM notification n JOIN v_appointment a ON a.appointment_id = n.appointment_id "
        "ORDER BY n.notification_id DESC LIMIT 100")
    upcoming = query(
        "SELECT a.*, (a.start_at - INTERVAL a.reminder_hours_before HOUR) AS reminder_at "
        "FROM v_appointment a "
        "WHERE a.status IN ('PENDING', 'CONFIRMED') AND a.reminder_method <> 'NONE' "
        "  AND a.start_at > NOW() + INTERVAL a.reminder_hours_before HOUR "
        "ORDER BY reminder_at LIMIT 20")
    return render_template(
        "appointments/reminders.html", due=due, log=log, upcoming=upcoming, methods=METHODS,
        default_method=get_setting("default_reminder_method", "EMAIL"),
        default_hours=get_int_setting("default_reminder_hours", 24),
        interval=current_app.config["REMINDER_INTERVAL_SECONDS"])


@bp.route("/reminders/run", methods=["POST"])
@require("reminder.manage")
def run_reminders():
    sent, failed = reminders.run_due_reminders(get_db(), current_app.config["OUTBOX_DIR"])
    flash("Reminder job finished: %d sent, %d failed." % (sent, failed),
          "success" if not failed else "warning")
    return redirect(url_for("appointments.reminder_centre"))


@bp.route("/appointments/<int:appointment_id>/remind", methods=["POST"])
@require("reminder.manage")
def remind_now(appointment_id):
    appointment = load_appointment(appointment_id)
    if appointment["status"] not in ("PENDING", "CONFIRMED") or appointment["start_at"] <= datetime.now():
        raise FormError("Reminders can only be sent for upcoming appointments.")
    with get_db().cursor() as cursor:
        result = reminders.send_for_appointment(
            cursor, appointment, current_app.config["OUTBOX_DIR"],
            get_setting("center_name", "Medical Center"))
    commit()
    flash("Reminder for %s: %s." % (appointment["appointment_code"], result.lower()),
          "success" if result == "SENT" else "error")
    return redirect(request.referrer or url_for("appointments.reminder_centre"))


@bp.route("/reminders/defaults", methods=["POST"])
@require("reminder.manage")
def save_defaults():
    method = form_choice("default_reminder_method", "Default method", METHODS)
    hours = form_int("default_reminder_hours", "Default timing", minimum=0, maximum=336)
    for key, value in (("default_reminder_method", method), ("default_reminder_hours", str(hours))):
        execute("UPDATE system_setting SET setting_value = %s, updated_by = %s "
                "WHERE setting_key = %s", (value, g.user["user_id"], key))
    audit("SETTING", None, "UPDATE", new={"default_reminder_method": method,
                                          "default_reminder_hours": hours})
    commit()
    flash("Reminder defaults saved. They apply to new appointments.", "success")
    return redirect(url_for("appointments.reminder_centre"))
