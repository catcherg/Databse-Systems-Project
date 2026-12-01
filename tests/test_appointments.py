"""Appointments: conflicts, status rules, reminders (requirement 4.3)."""
import os
from datetime import date, timedelta

import pymysql
import pytest

DAY = (date.today() + timedelta(days=10)).isoformat()


def booking(**changes):
    form = {"patient_id": "5", "specialist_id": "1", "room_id": "1", "date": DAY, "time": "10:00",
            "duration_minutes": "45", "appointment_type": "Initial consultation",
            "reminder_method": "EMAIL", "reminder_hours_before": "24", "notes": ""}
    form.update({key: str(value) for key, value in changes.items()})
    return form


def count(db):
    return db("SELECT COUNT(*) AS n FROM appointment WHERE DATE(start_at) = %s", (DAY,))[0]["n"]


def test_booking_creates_a_coded_appointment(browser, db):
    page = browser("reception").post("/appointments/new", booking()).get_data(as_text=True)
    assert "booked for" in page and "Dr. Michael Brown (Dentistry)" in page
    row = db("SELECT * FROM v_appointment WHERE DATE(start_at) = %s", (DAY,))[0]
    assert row["appointment_code"].startswith("APT-") and row["status"] == "PENDING"
    assert row["department_name"] == "Dentistry" and row["duration_minutes"] == 45


@pytest.mark.parametrize("time", ["10:00", "10:30", "09:30"])
def test_overlapping_slot_for_the_same_specialist_is_refused(browser, db, time):
    before = count(db)
    page = browser("reception").post(
        "/appointments/new", booking(patient_id=6, room_id=2, time=time)).get_data(as_text=True)
    assert "the specialist already has an appointment" in page
    assert count(db) == before


def test_room_and_patient_conflicts_are_refused(browser, db):
    reception = browser("reception")
    # other specialist, same room
    assert "the room is already booked" in reception.post(
        "/appointments/new", booking(patient_id=6, specialist_id=4, room_id=1)).get_data(as_text=True)
    # other specialist and room, same patient
    assert "the patient already has an appointment" in reception.post(
        "/appointments/new", booking(specialist_id=2, room_id=3)).get_data(as_text=True)


def test_back_to_back_appointments_are_allowed(browser, db):
    page = browser("reception").post(
        "/appointments/new", booking(patient_id=6, time="10:45")).get_data(as_text=True)
    assert "booked for" in page


def test_database_trigger_blocks_conflicts_even_without_the_app(db):
    with pytest.raises(pymysql.err.OperationalError) as error:
        db("INSERT INTO appointment (patient_id, specialist_id, start_at, duration_minutes, "
           "created_by) VALUES (4, 1, %s, 30, 2)", (DAY + " 10:15:00",))
    assert "Scheduling conflict" in str(error.value)


def test_invalid_bookings_are_refused(browser, db):
    reception = browser("reception")
    before = count(db)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    assert "must be in the future" in reception.post(
        "/appointments/new", booking(date=yesterday)).get_data(as_text=True)
    assert "Duration must be at least 5" in reception.post(
        "/appointments/new", booking(time="15:00", duration_minutes=0)).get_data(as_text=True)
    reception.post("/appointments/new", booking(time="25:99"))
    assert count(db) == before


def test_cancelled_slot_can_be_booked_again(browser, db):
    reception = browser("reception")
    first = db("SELECT appointment_id FROM appointment WHERE DATE(start_at) = %s "
               "ORDER BY start_at LIMIT 1", (DAY,))[0]["appointment_id"]
    reception.post("/appointments/%d/status" % first, {"status": "CANCELLED"})
    page = reception.post("/appointments/new", booking(patient_id=4)).get_data(as_text=True)
    assert "booked for" in page


def test_status_rules(browser, db):
    reception = browser("reception")
    row = db("SELECT appointment_id FROM appointment WHERE DATE(start_at) = %s AND status = 'PENDING' "
             "LIMIT 1", (DAY,))[0]
    url = "/appointments/%d/status" % row["appointment_id"]
    # a future appointment cannot be completed or missed yet
    assert "has not started yet" in reception.post(url, {"status": "COMPLETED"}).get_data(as_text=True)
    assert "marked confirmed" in reception.post(url, {"status": "CONFIRMED"}).get_data(as_text=True)
    assert "cannot go from confirmed to pending" in reception.post(
        url, {"status": "PENDING"}).get_data(as_text=True)


def test_reschedule(browser, db):
    reception = browser("reception")
    row = db("SELECT * FROM appointment WHERE DATE(start_at) = %s AND status = 'CONFIRMED' "
             "LIMIT 1", (DAY,))[0]
    page = reception.post("/appointments/%d/edit" % row["appointment_id"], booking(
        patient_id=row["patient_id"], time="16:00")).get_data(as_text=True)
    assert "updated" in page
    assert db("SELECT TIME(start_at) AS t FROM appointment WHERE appointment_id = %s",
              (row["appointment_id"],))[0]["t"].seconds == 16 * 3600


def test_due_reminders_are_sent_once_and_logged(app, browser, db):
    """A reminder is due once 'now' is inside the appointment's reminder window."""
    reception = browser("reception")
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    # Liam has no email address; SMS, 48 hours before -> due whatever the time of day
    reception.post("/appointments/new", booking(patient_id=6, specialist_id=3, room_id=4,
                                                date=tomorrow, time="19:00", reminder_method="SMS",
                                                reminder_hours_before=48))
    due = db("SELECT COUNT(*) AS n FROM v_appointment a WHERE a.status IN ('PENDING','CONFIRMED') "
             "AND a.reminder_method <> 'NONE' AND a.start_at > NOW() "
             "AND a.start_at <= NOW() + INTERVAL a.reminder_hours_before HOUR")[0]["n"]
    assert due >= 1
    before = db("SELECT COUNT(*) AS n FROM notification")[0]["n"]
    page = reception.post("/reminders/run").get_data(as_text=True)
    assert "Reminder job finished" in page
    created = db("SELECT * FROM notification WHERE notification_id > "
                 "(SELECT COALESCE(MAX(notification_id), 0) - %s FROM notification) "
                 "ORDER BY notification_id", (due,))
    assert db("SELECT COUNT(*) AS n FROM notification")[0]["n"] == before + due
    sent = [n for n in created if n["status"] == "SENT"]
    assert sent and all(n["sent_at"] is not None for n in sent)
    assert len(os.listdir(app.config["OUTBOX_DIR"])) == len(sent)   # mock delivery wrote files
    # the SMS reminder goes to the phone number
    liam = [n for n in created if n["recipient"] == "+34 600 000 050"]
    assert liam and liam[0]["channel"] == "SMS"
    # running the job again sends nothing twice
    reception.post("/reminders/run")
    assert db("SELECT COUNT(*) AS n FROM notification")[0]["n"] == before + due


def test_missing_contact_details_are_recorded_as_failed(browser, db):
    reception = browser("reception")
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    reception.post("/appointments/new", booking(patient_id=6, specialist_id=3, room_id=4,
                                                date=tomorrow, time="18:00",
                                                reminder_hours_before=48))   # EMAIL, no email
    reception.post("/reminders/run")
    row = db("SELECT n.status, n.error_message FROM notification n JOIN appointment a USING (appointment_id) "
             "WHERE a.patient_id = 6 AND n.channel = 'EMAIL'")[0]
    assert row == {"status": "FAILED", "error_message": "Patient has no email address on file"}


def test_reminder_defaults_are_configurable(browser, db):
    reception = browser("reception")
    reception.post("/reminders/defaults", {"default_reminder_method": "SMS",
                                           "default_reminder_hours": "48"})
    page = reception.text("/appointments/new")
    assert 'value="48"' in page and '<option value="SMS" selected>' in page
