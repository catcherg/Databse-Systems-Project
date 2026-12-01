"""Appointment reminders (requirement 4.3).

Delivery is a MOCK, as the brief allows: instead of contacting a real mail
or SMS provider, each reminder is written as a text file into outbox/ and
logged in the notification table with its status. Swapping deliver() for a
real provider would not change anything else.
"""
import os
import threading
import time
from datetime import datetime

import click
from flask import current_app

from . import db as dbmod

DUE_SQL = """
    SELECT a.*
    FROM v_appointment a
    WHERE a.status IN ('PENDING', 'CONFIRMED')
      AND a.reminder_method <> 'NONE'
      AND a.start_at > NOW()
      AND a.start_at <= NOW() + INTERVAL a.reminder_hours_before HOUR
      AND NOT EXISTS (SELECT 1 FROM notification n
                      WHERE n.appointment_id = a.appointment_id
                        AND n.for_start_at = a.start_at)
    ORDER BY a.start_at
"""


def build_message(appointment, center_name):
    subject = "Appointment reminder %s" % appointment["appointment_code"]
    body = (
        "Dear %s,\n\n"
        "This is a reminder of your %s appointment at %s.\n\n"
        "  Date and time : %s\n"
        "  Specialist    : %s (%s)\n"
        "  Duration      : %d minutes\n\n"
        "If you cannot attend, please contact reception to reschedule.\n"
        % (appointment["patient_name"], appointment["appointment_type"].lower(), center_name,
           appointment["start_at"].strftime("%A %d/%m/%Y at %H:%M"),
           appointment["specialist_name"], appointment["department_name"],
           appointment["duration_minutes"]))
    return subject, body


def deliver(outbox_dir, channel, recipient, subject, body, code):
    """Mock delivery: write the message to the outbox folder."""
    os.makedirs(outbox_dir, exist_ok=True)
    name = "%s_%s_%s.txt" % (datetime.now().strftime("%Y%m%d-%H%M%S"), code, channel.lower())
    with open(os.path.join(outbox_dir, name), "w", encoding="utf-8") as handle:
        handle.write("Channel: %s\nTo: %s\nSubject: %s\n\n%s" % (channel, recipient, subject, body))
    return name


def send_for_appointment(cursor, appointment, outbox_dir, center_name):
    """Create the notification row, attempt delivery, record the outcome."""
    channel = appointment["reminder_method"]
    if channel == "NONE":
        channel = "EMAIL"
    recipient = appointment["patient_email"] if channel == "EMAIL" else appointment["patient_phone"]
    subject, body = build_message(appointment, center_name)

    cursor.execute(
        "INSERT INTO notification (appointment_id, channel, recipient, for_start_at, subject, "
        "body, status) VALUES (%s, %s, %s, %s, %s, %s, 'PENDING')",
        (appointment["appointment_id"], channel, recipient or "(missing)",
         appointment["start_at"], subject, body))
    notification_id = cursor.lastrowid

    if not recipient:
        cursor.execute(
            "UPDATE notification SET status = 'FAILED', error_message = %s "
            "WHERE notification_id = %s",
            ("Patient has no %s on file" % ("email address" if channel == "EMAIL"
                                             else "phone number"), notification_id))
        return "FAILED"
    try:
        deliver(outbox_dir, channel, recipient, subject, body, appointment["appointment_code"])
    except OSError as error:
        cursor.execute("UPDATE notification SET status = 'FAILED', error_message = %s "
                       "WHERE notification_id = %s", (str(error)[:255], notification_id))
        return "FAILED"
    cursor.execute("UPDATE notification SET status = 'SENT', sent_at = NOW() "
                   "WHERE notification_id = %s", (notification_id,))
    return "SENT"


def run_due_reminders(connection, outbox_dir):
    """Send every reminder that is due and has not been attempted yet.
    Returns (sent, failed)."""
    sent = failed = 0
    with connection.cursor() as cursor:
        cursor.execute("SELECT setting_value FROM system_setting WHERE setting_key = 'center_name'")
        row = cursor.fetchone()
        center_name = row["setting_value"] if row else "Medical Center"
        cursor.execute(DUE_SQL)
        for appointment in cursor.fetchall():
            if send_for_appointment(cursor, appointment, outbox_dir, center_name) == "SENT":
                sent += 1
            else:
                failed += 1
    connection.commit()
    return sent, failed


def start_background_job(app):
    """Checks for due reminders every REMINDER_INTERVAL_SECONDS."""
    interval = app.config["REMINDER_INTERVAL_SECONDS"]

    def loop():
        while True:
            time.sleep(interval)
            try:
                connection = dbmod.connect(app.config)
                try:
                    run_due_reminders(connection, app.config["OUTBOX_DIR"])
                finally:
                    connection.close()
            except Exception as error:               # keep the job alive
                app.logger.warning("Reminder job failed: %s", error)

    threading.Thread(target=loop, name="reminder-job", daemon=True).start()


@click.command("send-reminders")
def send_reminders_command():
    """Send all due appointment reminders once (for cron / Task Scheduler)."""
    connection = dbmod.connect(current_app.config)
    try:
        sent, failed = run_due_reminders(connection, current_app.config["OUTBOX_DIR"])
    finally:
        connection.close()
    click.echo("Reminders sent: %d, failed: %d" % (sent, failed))
