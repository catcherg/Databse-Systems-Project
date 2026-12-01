"""Requirement 4.6: only one user edits a patient record at a time."""
import threading

import pymysql
import pytest

from conftest import Browser

SOFIA = 5      # PAT-0005, no cases
LIAM = 6       # PAT-0006


def lock_rows(db, patient_id):
    return db("SELECT l.*, u.username FROM record_lock l JOIN app_user u ON u.user_id = l.locked_by "
              "WHERE l.patient_id = %s", (patient_id,))


def test_first_user_gets_the_lock(browser, db):
    brown = browser("brown")
    page = brown.post("/patients/%d/lock" % SOFIA).get_data(as_text=True)
    assert "You are editing this patient record" in page
    rows = lock_rows(db, SOFIA)
    assert len(rows) == 1 and rows[0]["username"] == "brown"


def test_second_user_is_told_who_is_editing(browser, db):
    wilson = browser("wilson")
    page = wilson.post("/patients/%d/lock" % SOFIA).get_data(as_text=True)
    assert "currently being edited by Dr. Michael Brown" in page
    assert "Request access" in page                       # the permitted next step
    assert lock_rows(db, SOFIA)[0]["username"] == "brown"  # lock did not move


def test_read_only_viewing_is_allowed_while_locked(browser):
    page = browser("wilson").text("/patients/%d" % SOFIA)
    assert "Sofia" in page and "Save changes" not in page


def test_write_without_lock_is_refused_on_the_server(browser, db):
    """Posting straight to the save URL (bypassing the screen) changes nothing."""
    wilson = browser("wilson")
    before = db("SELECT COUNT(*) AS n FROM medical_case WHERE patient_id = %s", (SOFIA,))[0]["n"]
    page = wilson.post("/patients/%d/cases/new" % SOFIA, {
        "title": "Sneaky case", "diagnosis": "x", "visit_date": "2026-01-01",
        "observations": "x", "f_treatment_type": "Other"}).get_data(as_text=True)
    assert "currently being edited by Dr. Michael Brown" in page
    after = db("SELECT COUNT(*) AS n FROM medical_case WHERE patient_id = %s", (SOFIA,))[0]["n"]
    assert after == before


def test_waiting_user_is_shown_to_the_editor(browser):
    browser("wilson").post("/patients/%d/request-access" % SOFIA)
    page = browser("brown").text("/patients/%d" % SOFIA)
    assert "Dr. Sarah Wilson</strong> is waiting" in page


def test_release_lets_the_next_user_in(browser, db):
    browser("brown").post("/patients/%d/unlock" % SOFIA)
    assert lock_rows(db, SOFIA) == []
    page = browser("wilson").post("/patients/%d/lock" % SOFIA).get_data(as_text=True)
    assert "You are editing this patient record" in page
    assert lock_rows(db, SOFIA)[0]["username"] == "wilson"


def test_abandoned_lock_expires(browser, db):
    """Wilson walks away; after the lease runs out another user can edit."""
    db("UPDATE record_lock SET lock_start = NOW() - INTERVAL 30 MINUTE, "
       "expires_at = NOW() - INTERVAL 15 MINUTE WHERE patient_id = %s", (SOFIA,))
    clark = browser("clark")
    assert "currently being edited" not in clark.text("/patients/%d" % SOFIA)
    page = clark.post("/patients/%d/lock" % SOFIA).get_data(as_text=True)
    assert "You are editing this patient record" in page
    assert lock_rows(db, SOFIA)[0]["username"] == "clark"
    actions = [r["action"] for r in db(
        "SELECT action FROM audit_log WHERE entity = 'RECORD_LOCK' AND patient_id = %s", (SOFIA,))]
    assert "EXPIRED" in actions and "ACQUIRED" in actions and "RELEASED" in actions


def test_expired_holder_cannot_save(browser, db):
    """The user whose lease ran out cannot overwrite the new editor's work."""
    wilson = browser("wilson")
    page = wilson.post("/patients/%d/save" % SOFIA, {
        "row_version": "1", "allergies": "overwritten", "medical_notes": ""}).get_data(as_text=True)
    assert "currently being edited by Dr. Emma Clark" in page
    assert db("SELECT allergies FROM patient WHERE patient_id = %s", (SOFIA,))[0]["allergies"] is None


def test_database_refuses_a_second_lock_row(db):
    """Even raw SQL cannot create two locks for one patient (PRIMARY KEY)."""
    with pytest.raises(pymysql.err.IntegrityError):
        db("INSERT INTO record_lock (patient_id, locked_by, expires_at) "
           "VALUES (%s, 3, NOW() + INTERVAL 15 MINUTE)", (SOFIA,))


def test_logout_releases_locks(browser, db):
    clark = browser("clark")
    clark.post("/logout")
    assert lock_rows(db, SOFIA) == []


def test_stale_form_cannot_overwrite_newer_data(browser, db):
    """Optimistic check: a form loaded before another save is rejected."""
    reception = browser("reception")
    reception.post("/patients/%d/lock" % LIAM)
    version = db("SELECT row_version FROM patient WHERE patient_id = %s", (LIAM,))[0]["row_version"]
    form = {"first_name": "Liam", "last_name": "Murphy", "date_of_birth": "1996-07-08",
            "phone": "+34 600 000 050", "allergies": "", "medical_notes": "",
            "row_version": str(version)}
    # first save works and bumps the version
    assert "Patient record saved" in reception.post(
        "/patients/%d/save" % LIAM, dict(form, address="Calle Mayor 1")).get_data(as_text=True)
    # the same (now stale) form again must not overwrite
    page = reception.post("/patients/%d/save" % LIAM,
                          dict(form, address="STALE VALUE")).get_data(as_text=True)
    assert "out of date" in page
    assert db("SELECT address FROM patient WHERE patient_id = %s", (LIAM,))[0]["address"] == "Calle Mayor 1"
    reception.post("/patients/%d/unlock" % LIAM)


def test_simultaneous_requests_only_one_wins(app, db):
    """Two users click 'Open for editing' at the same instant."""
    users = [Browser(app, "brown"), Browser(app, "wilson"), Browser(app, "clark")]
    tokens = [user.token() for user in users]
    barrier = threading.Barrier(len(users))
    results = []

    def attempt(user, token):
        barrier.wait()
        response = user.client.post("/patients/%d/lock" % LIAM, data={"csrf_token": token},
                                    follow_redirects=True)
        results.append("You are editing this patient record" in response.get_data(as_text=True))

    threads = [threading.Thread(target=attempt, args=pair) for pair in zip(users, tokens)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results.count(True) == 1
    assert len(lock_rows(db, LIAM)) == 1
