"""Authentication, role-based access control, privacy, data integrity."""
import pymysql
import pytest

PROTECTED = ["/", "/patients", "/patients/1", "/cases/1", "/appointments", "/finance",
             "/finance/payments", "/reports", "/admin/users", "/admin/audit", "/attachments/1"]


@pytest.mark.parametrize("url", PROTECTED)
def test_anonymous_user_is_sent_to_login(browser, url):
    response = browser().get(url, follow=False)
    assert response.status_code == 302 and "/login" in response.headers["Location"]


def test_wrong_password_is_rejected_and_logged(browser, db):
    visitor = browser()
    page = visitor.login("brown", "not-the-password").get_data(as_text=True)
    assert "Incorrect username or password" in page
    assert visitor.get("/patients", follow=False).status_code == 302
    assert db("SELECT COUNT(*) AS n FROM audit_log WHERE action = 'LOGIN_FAILED'")[0]["n"] >= 1


def test_passwords_are_stored_hashed(db):
    for row in db("SELECT password_hash FROM app_user"):
        assert row["password_hash"].startswith("pbkdf2:sha256:") and "demo1234" not in row["password_hash"]


def test_post_without_csrf_token_is_refused(browser):
    brown = browser("brown")
    response = brown.client.post("/patients/1/lock", data={})
    assert response.status_code == 400


# ---- who may see clinical information ------------------------------------

def test_responsible_specialist_sees_the_clinical_record(browser):
    page = browser("brown").text("/cases/1")
    assert "Dental caries (illustrative)" in page and "Two cavities detected" in page


@pytest.mark.parametrize("username", ["wilson", "clark", "garcia"])
def test_other_specialists_cannot_open_the_case(browser, username):
    """Not even a colleague of the same specialty (clark is a dentist too)."""
    user = browser(username)
    assert user.get("/cases/1").status_code == 403
    assert user.get("/finance/cases/1").status_code == 403
    assert user.get("/attachments/1").status_code == 403


@pytest.mark.parametrize("username", ["reception", "finance"])
def test_administrative_staff_see_costs_but_no_clinical_data(browser, username):
    user = browser(username)
    page = user.text("/cases/1")                      # redirected to the finance page
    assert "costs, payments and audit" in page
    assert "Dental caries" not in page and "Two cavities detected" not in page
    assert user.get("/attachments/1").status_code == 403


def test_finance_does_not_see_general_medical_information(browser):
    assert "Penicillin" not in browser("finance").text("/patients/1")
    assert "Penicillin" in browser("reception").text("/patients/1")


def test_specialist_sees_only_own_appointments(browser):
    page = browser("wilson").text("/appointments?view=upcoming")
    assert "Dr. Sarah Wilson" in page and "Dr. Michael Brown" not in page


# ---- who may do what -------------------------------------------------------

FORBIDDEN = [
    ("brown", "/admin/users"), ("brown", "/finance/payments"), ("brown", "/finance"),
    ("brown", "/reports"), ("brown", "/patients/new"), ("brown", "/appointments/new"),
    ("reception", "/admin/users"), ("reception", "/admin/roles"), ("reception", "/finance/rules"),
    ("reception", "/finance/payments"), ("reception", "/admin/audit"),
    ("reception", "/reports/payments"),
    ("finance", "/patients/new"), ("finance", "/admin/users"), ("finance", "/appointments/new"),
    ("finance", "/admin/organisation"),
    ("admin", "/patients"), ("admin", "/finance"), ("admin", "/cases/1"),
]


@pytest.mark.parametrize("username,url", FORBIDDEN)
def test_forbidden_pages(browser, username, url):
    assert browser(username).get(url).status_code == 403


def test_forbidden_actions(browser, db):
    # a receptionist cannot audit costs or calculate payments
    reception = browser("reception")
    assert reception.post("/finance/cases/4/audit", {"decision": "APPROVED"}).status_code == 403
    assert reception.post("/finance/payments/calculate", {"case_id": "1"}).status_code == 403
    # finance cannot write clinical data
    assert browser("finance").post("/cases/3/sessions", {}).status_code == 403
    # a specialist cannot record patient payments or approve budgets
    brown = browser("brown")
    assert brown.post("/finance/cases/3/transactions", {}).status_code == 403
    assert brown.post("/finance/cases/3/plan-decision", {"decision": "APPROVED"}).status_code == 403
    assert db("SELECT audit_status FROM medical_case WHERE case_id = 4")[0]["audit_status"] == "PENDING"


def test_specialist_cannot_write_to_a_colleagues_case(browser, db):
    wilson = browser("wilson")
    wilson.post("/patients/2/lock")                   # holding the lock is not enough
    response = wilson.post("/cases/3/sessions", {
        "session_date": "2026-01-01", "procedure_performed": "x", "actual_cost": "10"})
    assert response.status_code == 403
    wilson.post("/patients/2/unlock")


def test_denied_access_is_recorded(browser, db):
    browser("brown").get("/admin/users")
    rows = db("SELECT new_value FROM audit_log WHERE entity = 'ACCESS' AND user_id = 3")
    assert any("/admin/users" in row["new_value"] for row in rows)


def test_permission_change_takes_effect(browser, db):
    admin = browser("admin")
    permissions = {r["code"]: r["permission_id"] for r in db("SELECT * FROM permission")}
    granted = db("SELECT role_id, permission_id FROM role_permission")
    form = {"p_%d_%d" % (g["role_id"], g["permission_id"]): "1" for g in granted}
    del form["p_2_%d" % permissions["report.view"]]           # revoke from reception
    admin.post("/admin/roles", form)
    assert browser("reception").get("/reports").status_code == 403
    form["p_2_%d" % permissions["report.view"]] = "1"         # grant again
    admin.post("/admin/roles", form)
    assert browser("reception").get("/reports").status_code == 200
    actions = [r["action"] for r in db("SELECT action FROM audit_log WHERE entity = 'ROLE'")]
    assert actions == ["REVOKE", "GRANT"]


def test_deactivated_user_loses_access(browser, db):
    admin = browser("admin")
    clark = browser("clark")
    assert clark.get("/patients").status_code == 200
    admin.post("/admin/users/7/update", {"full_name": "Dr. Emma Clark",
                                         "email": "clark@medcenter.example", "role_id": "3"})
    assert clark.get("/patients", follow=False).status_code == 302     # signed out at once
    assert "Incorrect username or password" in browser().login("clark").get_data(as_text=True)
    admin.post("/admin/users/7/update", {"full_name": "Dr. Emma Clark", "is_active": "1",
                                         "email": "clark@medcenter.example", "role_id": "3"})
    assert browser("clark").get("/patients").status_code == 200


def test_new_specialist_account(browser, db):
    admin = browser("admin")
    page = admin.post("/admin/users/new", {
        "username": "lopez", "full_name": "Dr. Ana Lopez", "email": "lopez@medcenter.example",
        "role_id": "3", "password": "changeme123", "specialty_id": "2",
        "license_number": "POD-28-20077"}).get_data(as_text=True)
    assert "User lopez created" in page
    row = db("SELECT s.specialty_id FROM specialist s JOIN app_user u USING (user_id) "
             "WHERE u.username = 'lopez'")[0]
    assert row["specialty_id"] == 2
    assert "Dashboard" in browser().login("lopez", "changeme123").get_data(as_text=True)
    # too-short password and duplicate username are refused
    assert "at least 8 characters" in admin.post("/admin/users/new", {
        "username": "short", "full_name": "S", "email": "s@x.example", "role_id": "2",
        "password": "123"}).get_data(as_text=True)
    assert "already in use" in admin.post("/admin/users/new", {
        "username": "lopez", "full_name": "S", "email": "s@x.example", "role_id": "2",
        "password": "12345678"}).get_data(as_text=True)


# ---- integrity rules enforced by the database itself -----------------------

def test_patient_id_is_unique_and_generated(db):
    db("INSERT INTO patient (first_name, last_name, date_of_birth, phone) "
       "VALUES ('Test', 'Person', '1990-01-01', '+34 600 999 999')")
    assert db("SELECT patient_code FROM patient WHERE last_name = 'Person'")[0]["patient_code"] == "PAT-0007"
    with pytest.raises(pymysql.err.IntegrityError):
        db("INSERT INTO patient (patient_code, first_name, last_name, date_of_birth, phone) "
           "VALUES ('PAT-0001', 'Dup', 'Licate', '1990-01-01', '+34 600 999 998')")


def test_case_specialist_must_practise_the_case_specialty(db):
    """Composite foreign key: a podiatrist cannot be responsible for a dental case."""
    with pytest.raises(pymysql.err.IntegrityError):
        db("INSERT INTO medical_case (patient_id, specialty_id, responsible_specialist_id, title, "
           "created_by) VALUES (5, 1, 2, 'Wrong specialty', 4)")


def test_case_needs_a_patient_and_a_specialist(db):
    with pytest.raises((pymysql.err.IntegrityError, pymysql.err.OperationalError)):
        db("INSERT INTO medical_case (patient_id, specialty_id, title, created_by) "
           "VALUES (5, 1, 'No specialist', 3)")
    with pytest.raises(pymysql.err.IntegrityError):
        db("INSERT INTO medical_case (patient_id, specialty_id, responsible_specialist_id, title, "
           "created_by) VALUES (9999, 1, 1, 'No patient', 3)")


def test_clinical_value_must_use_a_field_of_the_case_specialty(db):
    foot_field = db("SELECT field_id FROM template_field WHERE specialty_id = 2 "
                    "AND field_key = 'affected_area'")[0]["field_id"]
    with pytest.raises(pymysql.err.OperationalError) as error:   # record 1 is a dental record
        db("INSERT INTO clinical_record_value (record_id, field_id, value_text) "
           "VALUES (1, %s, 'R-heel')", (foot_field,))
    assert "does not belong to the specialty" in str(error.value)


def test_registration_validation(browser, db):
    reception = browser("reception")
    before = db("SELECT COUNT(*) AS n FROM patient")[0]["n"]
    bad = [
        {"first_name": "", "last_name": "X", "date_of_birth": "1990-01-01", "phone": "+34 600 111 111"},
        {"first_name": "A", "last_name": "X", "date_of_birth": "2999-01-01", "phone": "+34 600 111 111"},
        {"first_name": "A", "last_name": "X", "date_of_birth": "1990-01-01", "phone": "call me"},
        {"first_name": "A", "last_name": "X", "date_of_birth": "1990-01-01", "phone": "+34 600 111 111",
         "email": "not-an-email"},
        # same name + date of birth as John Smith, not confirmed
        {"first_name": "John", "last_name": "Smith", "date_of_birth": "1985-05-15", "phone": "+34 600 111 111"},
    ]
    for form in bad:
        reception.post("/patients/new", form)
    assert db("SELECT COUNT(*) AS n FROM patient")[0]["n"] == before


# ---- the database itself is not usable --------------------------------------

def test_wrong_mysql_password_gives_a_helpful_page(app):
    """If .env has the wrong MySQL password, signing in explains what to fix."""
    from app import create_app
    broken = create_app(dict(app.config, DB_PASSWORD="not-the-mysql-password"))
    client = broken.test_client()
    client.get("/login")
    with client.session_transaction() as session:
        token = session["csrf_token"]
    response = client.post("/login", data={"username": "reception", "password": "demo1234",
                                           "csrf_token": token})
    page = response.get_data(as_text=True)
    assert response.status_code == 503
    assert "cannot sign in to MySQL" in page and "python setup_db.py" in page
    assert "not-the-mysql-password" not in page


def test_missing_database_gives_a_helpful_page(app):
    from app import create_app
    broken = create_app(dict(app.config, DB_NAME="medical_center_does_not_exist"))
    client = broken.test_client()
    client.get("/login")
    with client.session_transaction() as session:
        token = session["csrf_token"]
    response = client.post("/login", data={"username": "reception", "password": "demo1234",
                                           "csrf_token": token})
    assert response.status_code == 503
    assert "has not been set up" in response.get_data(as_text=True)
