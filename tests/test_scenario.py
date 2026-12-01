"""The end-to-end scenario of section 8 of the brief, played through the
web interface with a new patient, one step per test."""
import io
import os
import re
from datetime import date, timedelta
from decimal import Decimal

D = Decimal
TODAY = date.today().isoformat()
TOMORROW = (date.today() + timedelta(days=1)).isoformat()
state = {}


def pid():
    return state["patient_id"]


def test_step_1_receptionist_registers_the_patient(browser, db):
    page = browser("reception").post("/patients/new", {
        "first_name": "Anna", "last_name": "Keller", "date_of_birth": "1990-04-12",
        "phone": "+34 611 222 333", "email": "anna@example.com", "address": "Madrid, Spain",
        "emergency_contact_name": "Max Keller", "emergency_contact_phone": "+34 611 222 334",
        "allergies": "", "medical_notes": "None reported."}).get_data(as_text=True)
    code = re.search(r"Patient registered with ID (PAT-\d{4})", page).group(1)
    row = db("SELECT * FROM patient WHERE patient_code = %s", (code,))[0]
    assert row["first_name"] == "Anna" and row["created_by"] == 2
    state["patient_id"] = row["patient_id"]


def test_step_2_two_appointments_with_two_departments(browser, db):
    reception = browser("reception")
    common = {"patient_id": pid(), "date": TOMORROW, "duration_minutes": "45",
              "appointment_type": "Initial consultation", "reminder_method": "EMAIL",
              "reminder_hours_before": "48"}        # 48 h: due at any time of day
    reception.post("/appointments/new", dict(common, specialist_id="1", room_id="2", time="08:00"))
    reception.post("/appointments/new", dict(common, specialist_id="2", room_id="3", time="09:00"))
    rows = db("SELECT department_name, specialist_name FROM v_appointment WHERE patient_id = %s "
              "ORDER BY start_at", (pid(),))
    assert rows == [{"department_name": "Dentistry", "specialist_name": "Dr. Michael Brown"},
                    {"department_name": "Podiatry", "specialist_name": "Dr. Sarah Wilson"}]


def test_step_3_configured_reminders_are_sent(browser, db):
    browser("reception").post("/reminders/run")
    rows = db("SELECT n.status, n.recipient FROM notification n JOIN appointment a USING (appointment_id) "
              "WHERE a.patient_id = %s", (pid(),))
    assert rows == [{"status": "SENT", "recipient": "anna@example.com"}] * 2


def test_step_4_dr_brown_creates_the_dental_case(app, browser, db):
    brown = browser("brown")
    brown.post("/patients/%d/lock" % pid())
    page = brown.post("/patients/%d/cases/new" % pid(), {
        "title": "Caries, upper right", "diagnosis": "Dental caries (illustrative)",
        "visit_date": TODAY, "f_affected_teeth": ["16", "17"],
        "f_treatment_type": "Dental restoration", "f_pain_level": "3", "f_xray_taken": "1",
        "observations": "Two cavities detected (sample note)",
        "notes": "Two restoration procedures proposed.",
        "plan_summary": "Examination/X-ray; restoration; follow-up"}).get_data(as_text=True)
    case = db("SELECT * FROM medical_case WHERE patient_id = %s", (pid(),))[0]
    state["dental"] = case["case_id"]
    assert re.match(r"DEN-\d{3}$", case["case_code"]) and case["case_code"] in page
    assert case["responsible_specialist_id"] == 1 and case["specialty_id"] == 1
    values = {r["field_key"]: r["value_text"] for r in db(
        "SELECT f.field_key, v.value_text FROM clinical_record_value v "
        "JOIN template_field f USING (field_id) JOIN clinical_record r USING (record_id) "
        "WHERE r.case_id = %s", (case["case_id"],))}
    assert values == {"affected_teeth": "16,17", "treatment_type": "Dental restoration",
                      "pain_level": "3", "xray_taken": "Yes"}

    # X-ray image
    with open(os.path.join(os.path.dirname(__file__), "..", "database", "sample_files",
                           "for_demo", "sample_xray.png"), "rb") as handle:
        image = handle.read()
    page = brown.post("/cases/%d/attachments" % case["case_id"], {
        "file": (io.BytesIO(image), "xray.png"), "category": "XRAY",
        "description": "Bitewing X-ray"}, content_type="multipart/form-data").get_data(as_text=True)
    assert "File attached" in page
    attachment = db("SELECT * FROM attachment WHERE case_id = %s", (case["case_id"],))[0]
    assert attachment["uploaded_by"] == 3 and attachment["size_bytes"] == len(image)
    assert os.path.exists(os.path.join(app.config["UPLOAD_DIR"], attachment["stored_name"]))
    assert brown.get("/attachments/%d" % attachment["attachment_id"]).data == image
    # dangerous file types are refused
    assert "is not allowed" in brown.post("/cases/%d/attachments" % case["case_id"], {
        "file": (io.BytesIO(b"<?php ?>"), "shell.php"), "category": "OTHER",
        "description": "x"}, content_type="multipart/form-data").get_data(as_text=True)

    # treatment plan with estimated costs: 200 in total
    for name, sessions, cost in (("Examination and X-ray", 1, "40"),
                                 ("Dental restoration", 2, "140"), ("Follow-up", 1, "20")):
        brown.post("/cases/%d/plan/items" % case["case_id"], {
            "procedure_name": name, "sessions_planned": sessions, "estimated_cost": cost})
    brown.post("/cases/%d/plan/propose" % case["case_id"])
    money = db("SELECT estimated_cost FROM v_case_financials WHERE case_id = %s", (case["case_id"],))[0]
    assert money["estimated_cost"] == D("200.00")
    state["brown"] = brown


def test_step_5_dr_wilson_is_blocked_while_dr_brown_edits(browser, db):
    wilson = browser("wilson")
    page = wilson.post("/patients/%d/lock" % pid()).get_data(as_text=True)
    assert "currently being edited by Dr. Michael Brown" in page
    assert "Please wait until the record becomes available" in page
    assert "New podiatry case" not in wilson.text("/patients/%d" % pid())


def test_step_6_after_release_dr_wilson_creates_a_separate_podiatry_case(browser, db):
    state["brown"].post("/patients/%d/unlock" % pid())
    wilson = browser("wilson")
    assert "You are editing" in wilson.post("/patients/%d/lock" % pid()).get_data(as_text=True)
    wilson.post("/patients/%d/cases/new" % pid(), {
        "title": "Heel pain", "diagnosis": "Plantar fasciitis (illustrative)", "visit_date": TODAY,
        "f_affected_area": ["R-heel"], "f_treatment_type": "Physical therapy",
        "f_mobility": "Painful", "observations": "Heel pain during walking (sample note)",
        "notes": "Three sessions proposed."})
    case = db("SELECT * FROM medical_case WHERE patient_id = %s AND specialty_id = 2", (pid(),))[0]
    state["podiatry"] = case["case_id"]
    assert re.match(r"POD-\d{3}$", case["case_code"])
    for name, sessions, cost in (("Initial assessment", 1, "30"),
                                 ("Physical therapy", 3, "90"), ("Follow-up", 1, "20")):
        wilson.post("/cases/%d/plan/items" % case["case_id"], {
            "procedure_name": name, "sessions_planned": sessions, "estimated_cost": cost})
    wilson.post("/cases/%d/plan/propose" % case["case_id"])
    wilson.post("/patients/%d/unlock" % pid())
    # one patient, two specialists, two departments, two separate cases
    rows = db("SELECT specialty_id, responsible_specialist_id FROM medical_case WHERE patient_id = %s "
              "ORDER BY case_id", (pid(),))
    assert rows == [{"specialty_id": 1, "responsible_specialist_id": 1},
                    {"specialty_id": 2, "responsible_specialist_id": 2}]
    # each specialist sees only their own clinical sheet
    assert wilson.get("/cases/%d" % state["dental"]).status_code == 403
    assert "Affected area" in wilson.text("/cases/%d" % state["podiatry"])


def test_step_7_administration_reviews_budget_and_estimates(browser, db):
    reception = browser("reception")
    reception.post("/budgets/set", {"patient_id": pid(), "allocated_amount": "300"})
    page = reception.text("/patients/%d" % pid())
    # 200 + 140 = 340 estimated against a budget of 300 -> warning
    assert "total estimates €340.00 exceed the patient budget €300.00" in page
    reception.post("/budgets/set", {"patient_id": pid(), "allocated_amount": "500"})
    budget_id = db("SELECT budget_id FROM budget WHERE patient_id = %s AND effective_to IS NULL",
                   (pid(),))[0]["budget_id"]
    reception.post("/budgets/%d/decide" % budget_id, {"decision": "APPROVED", "approved_amount": "500"})
    for key in ("dental", "podiatry"):
        reception.post("/finance/cases/%d/plan-decision" % state[key], {"decision": "APPROVED"})
    page = reception.text("/patients/%d" % pid())
    assert "exceed the patient budget" not in page
    assert [r["approval_status"] for r in db(
        "SELECT approval_status FROM treatment_plan t JOIN medical_case c USING (case_id) "
        "WHERE c.patient_id = %s", (pid(),))] == ["APPROVED", "APPROVED"]


def test_step_8_specialists_record_actual_costs_and_complete(browser, db):
    for user, key, sessions, explanation in (
            ("brown", "dental", (("Examination and X-ray", "40"), ("Restoration 16", "60"),
                                 ("Restoration 17", "60"), ("Follow-up", "20")), "Less material used."),
            ("wilson", "podiatry", (("Assessment", "30"), ("Therapy 1", "25"), ("Therapy 2", "25"),
                                    ("Therapy 3", "25"), ("Follow-up", "15")), "Shorter sessions.")):
        doctor = browser(user)
        doctor.post("/patients/%d/lock" % pid())
        for name, cost in sessions:
            doctor.post("/cases/%d/sessions" % state[key], {
                "session_date": TODAY, "procedure_performed": name, "actual_cost": cost})
        # the difference must be explained before the case can be completed
        page = doctor.post("/cases/%d/complete" % state[key], {}).get_data(as_text=True)
        assert "Explain the difference" in page
        page = doctor.post("/cases/%d/complete" % state[key],
                           {"variance_explanation": explanation}).get_data(as_text=True)
        assert "submitted for financial audit" in page
        doctor.post("/patients/%d/unlock" % pid())
    rows = db("SELECT status, audit_status FROM medical_case WHERE patient_id = %s", (pid(),))
    assert rows == [{"status": "COMPLETED", "audit_status": "PENDING"}] * 2
    summary = db("SELECT * FROM v_patient_financials WHERE patient_id = %s", (pid(),))[0]
    assert (summary["total_estimated"], summary["total_actual"]) == (D("340.00"), D("300.00"))
    assert summary["remaining_budget"] == D("200.00")


def test_step_9_finance_audits_and_calculates_specialist_payments(browser, db):
    finance = browser("finance")
    for key, amount in (("dental", "180.00"), ("podiatry", "120.00")):
        finance.post("/finance/cases/%d/audit" % state[key],
                     {"decision": "APPROVED", "approved_amount": amount})
    finance.post("/finance/cases/%d/transactions" % state["dental"], {
        "tx_type": "PAYMENT", "amount": "180", "tx_date": TODAY, "method": "CARD"})
    finance.post("/finance/cases/%d/transactions" % state["podiatry"], {
        "tx_type": "PAYMENT", "amount": "70", "tx_date": TODAY, "method": "CASH"})
    finance.post("/finance/payments/calculate", {})            # "Calculate all"
    payments = db("SELECT sp.amount, sp.eligible_amount, sp.rate_percent, sp.specialist_id "
                  "FROM specialist_payment sp JOIN medical_case c USING (case_id) "
                  "WHERE c.patient_id = %s ORDER BY sp.case_id", (pid(),))
    assert payments == [
        {"amount": D("108.00"), "eligible_amount": D("180.00"), "rate_percent": D("60.00"), "specialist_id": 1},
        {"amount": D("72.00"), "eligible_amount": D("120.00"), "rate_percent": D("60.00"), "specialist_id": 2}]
    summary = db("SELECT * FROM v_patient_financials WHERE patient_id = %s", (pid(),))[0]
    assert (summary["total_invoiced"], summary["total_paid"], summary["total_outstanding"]) == \
        (D("300.00"), D("250.00"), D("50.00"))
    # the whole story is in the audit trail
    entities = {r["entity"] for r in db("SELECT DISTINCT entity FROM audit_log WHERE patient_id = %s",
                                        (pid(),))}
    assert {"PATIENT", "RECORD_LOCK", "CASE", "ESTIMATE", "ACTUAL_COST", "BUDGET", "TREATMENT_PLAN",
            "TRANSACTION", "SPECIALIST_PAYMENT", "ATTACHMENT", "APPOINTMENT"} <= entities


def test_step_10_reports(browser):
    finance = browser("finance")
    assert "Anna Keller" in finance.text("/reports/patients")
    assert "Anna Keller" in finance.text("/reports/appointments")
    assert "Anna Keller" in finance.text("/reports/cases")
    assert "Anna Keller" in finance.text("/reports/budget")
    page = finance.text("/reports/payments")
    assert "€108.00" in page and "€72.00" in page
    assert "Dentistry" in finance.text("/reports/financial")
