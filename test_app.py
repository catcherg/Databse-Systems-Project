"""Simple automated tests for the Medical Center Management System.

Run with:  .venv/bin/python test_app.py
Resets the database with setup_db.py, runs 14 tests covering financial
calculations, access control, record locking, and MySQL triggers, then
resets the database back to clean sample data.
"""
import os
import pymysql

import setup_db
from app import app


def db_connect():
    setup_db.load_env()
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "medical_center"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


def login_as(client, username):
    res = client.post("/login", data={"username": username, "password": "demo1234"}, follow_redirects=True)
    assert res.status_code == 200


def run_all_tests():
    # Reset DB to clean sample data before testing
    setup_db.main()
    conn = db_connect()
    cur = conn.cursor()

    passed = 0

    def check(name, fn):
        nonlocal passed
        fn()
        passed += 1
        print(f"PASS [{passed:02d}] {name}")

    # --- A. Access control & clinical privacy ---
    def t01():
        c = app.test_client()
        assert c.get("/patients").status_code == 302  # redirected to /login
    check("Unauthenticated user is redirected to login", t01)

    def t02():
        c = app.test_client()
        login_as(c, "wilson")
        assert c.get("/case/1").status_code == 403       # Dr. Brown's dental case
        assert c.get("/file/1").status_code == 403       # Dr. Brown's X-ray
        assert c.get("/finance").status_code == 403      # Finance page blocked
    check("Specialist cannot view another specialist's case, image, or Finance", t02)

    def t03():
        c = app.test_client()
        login_as(c, "reception")
        res = c.get("/case/1")
        assert res.status_code == 200
        assert b"Clinical records and images are private" in res.data
        assert c.post("/case/1/audit", data={"approved_amount": "180"}).status_code == 403
    check("Reception sees case costs without private clinical notes and cannot audit", t03)

    # --- B. Financial calculations (Appendices E & F) ---
    def t04():
        cur.execute("SELECT * FROM v_patient_summary WHERE patient_id = 1")
        r = cur.fetchone()
        assert float(r["budget"]) == 500.0
        assert float(r["total_estimated"]) == 340.0
        assert float(r["total_actual"]) == 300.0
        assert float(r["budget"] - r["total_actual"]) == 200.0
        assert float(r["total_invoiced"]) == 300.0
        assert float(r["total_paid"]) == 250.0
        assert float(r["total_invoiced"] - r["total_paid"]) == 50.0
    check("John Smith Appendix E totals: budget 500, actual 300, remaining 200, paid 250, due 50", t04)

    def t05():
        cur.execute("SELECT case_id, amount FROM specialist_payments ORDER BY case_id")
        rows = [(r["case_id"], float(r["amount"])) for r in cur.fetchall()]
        assert rows == [(1, 108.0), (2, 72.0)]
    check("Percentage specialist payments (Appendix F): 60% of 180=108, 60% of 120=72", t05)

    def t06():
        c = app.test_client()
        login_as(c, "finance")
        c.post("/case/3/audit", data={"approved_amount": "90.00", "audit_notes": "Verified"})
        c.post("/finance/pay-specialist/3")
        conn.commit()
        cur.execute("SELECT amount, calculation_basis FROM specialist_payments WHERE case_id = 3")
        r = cur.fetchone()
        assert r["calculation_basis"] == "FIXED" and float(r["amount"]) == 70.0  # 2 sessions x 35
    check("Fixed-fee specialist payment: Dr. Garcia 2 sessions x 35 = 70.00", t06)

    def t07():
        c = app.test_client()
        login_as(c, "reception")
        res = c.get("/patient/2")
        assert b"Budget Warning" in res.data  # Mary Jones estimates 390 > budget 200
    check("Budget overrun warning shown when estimates exceed approved budget", t07)

    # --- C. Concurrent editing lock (Section 4.6 & Appendix G) ---
    def t08():
        c1, c2 = app.test_client(), app.test_client()
        login_as(c1, "brown")
        login_as(c2, "wilson")
        c1.post("/patient/1/lock")
        # Dr. Wilson sees lock warning and requests access
        res = c2.get("/patient/1")
        assert b"Locked by Dr. Michael Brown" in res.data
        c2.post("/patient/1/wait")
        assert b"Waiting user: Dr. Sarah Wilson" in c1.get("/patient/1").data
        # Dr. Wilson cannot edit while Dr. Brown holds the lock
        res_edit = c2.post("/patient/1/edit", data={"phone": "999"}, follow_redirects=True)
        assert b"currently being edited by Dr. Michael Brown" in res_edit.data
        # Dr. Brown releases; Dr. Wilson acquires
        c1.post("/patient/1/unlock")
        c2.post("/patient/1/lock")
        assert b"You hold the editing lock" in c2.get("/patient/1").data
        c2.post("/patient/1/unlock")
    check("Concurrent patient lock blocks 2nd user, tracks waiting user, and transfers on release", t08)

    # --- D. Database triggers & integrity constraints ---
    def t09():
        try:
            cur.execute(
                "INSERT INTO appointments (patient_id, specialist_id, room, appointment_date, start_time, "
                "duration_minutes, end_time, status) VALUES (2, 1, 'Dental Room 2', '2026-12-09', '09:15:00', 30, '09:45:00', 'CONFIRMED')"
            )
            raise AssertionError("Expected overlap trigger to block insert")
        except pymysql.MySQLError as e:
            assert e.args[0] == 1644
    check("Trigger trg_no_double_booking blocks overlapping appointment", t09)

    def t10():
        try:
            cur.execute(
                "INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost) "
                "VALUES (1, 1, '2026-12-09', 'Extra visit', 50.00)"
            )
            raise AssertionError("Expected completed-case trigger to block session")
        except pymysql.MySQLError as e:
            assert e.args[0] == 1644
    check("Trigger trg_lock_completed_session blocks adding costs to completed case", t10)

    def t11():
        try:
            cur.execute(
                "INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost) "
                "VALUES (1, 'Extra crown', 1, 200.00)"
            )
            raise AssertionError("Expected completed-case trigger to block plan")
        except pymysql.MySQLError as e:
            assert e.args[0] == 1644
    check("Trigger trg_lock_completed_plan blocks adding estimates to completed case", t11)

    def t12():
        try:
            cur.execute(
                "INSERT INTO specialist_payments (specialist_id, case_id, calculation_basis, rate_used, "
                "eligible_amount, sessions_count, amount, calculation_date) "
                "VALUES (1, 4, 'PERCENTAGE', 60.00, 300.00, 0, 180.00, '2026-12-09')"
            )
            raise AssertionError("Expected specialist payment trigger to block unapproved case")
        except pymysql.MySQLError as e:
            assert e.args[0] == 1644
    check("Trigger trg_only_pay_approved_case blocks paying specialist on unfinished case", t12)

    def t13():
        try:
            cur.execute("DELETE FROM audit_log LIMIT 1")
            raise AssertionError("Expected append-only trigger to block delete")
        except pymysql.MySQLError as e:
            assert e.args[0] == 1644
    check("Trigger trg_protect_audit_log keeps audit_log append-only", t13)

    def t14():
        cur.execute("SELECT COUNT(*) AS n FROM audit_log WHERE entity='CASE' AND record_id=3 AND action='AUDIT_APPROVED'")
        assert cur.fetchone()["n"] >= 1
    check("Trigger trg_log_cost_audit automatically recorded Case #3 approval in audit_log", t14)

    conn.close()
    # Leave DB clean for the live demo
    setup_db.main()
    print(f"\nALL {passed} TESTS PASSED!")


if __name__ == "__main__":
    run_all_tests()
