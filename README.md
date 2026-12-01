# Medical Center Management System

Database Systems project, Fall 2026. A web application for a medical center with several
specialties: shared patient records, specialty-specific clinical cases, appointments and
reminders, budgets and payments, specialist remuneration, an audit trail, and one-editor-at-a-time
locking of patient records.

- **Database:** MySQL 8.0 or newer (tables, constraints, views, triggers, one stored procedure)
- **Application:** Python 3.9+ with Flask, plain SQL through PyMySQL (no ORM)
- **Interface:** server-rendered HTML, one CSS file, no internet connection needed

## What is in this folder

| Path | Contents |
|---|---|
| `database/schema.sql` | **The schema**: 28 tables, 4 views, 4 procedures, 30 triggers |
| `database/seed.sql` | Sample data: 3 specialties, 7 users, 6 patients, 6 cases |
| `docs/ER_model.pdf` (+ `.png`) | **The ER model** (Chen notation), every entity with its attributes |
| `docs/relational_schema.pdf` (+ `.png`) | Relational schema diagram generated from the live database |
| `docs/DESIGN.md` | Design decisions and an explanation of every table, constraint and trigger |
| `docs/DEMO_SCRIPT.md` | Click-by-click walkthrough for the in-class demo |
| `docs/TESTING.md` | Test cases and results (168 automated tests) |
| `app/` | The application (see "Code map" below) |
| `tests/` | The automated tests |
| `setup_db.py`, `run.py`, `backup.py` | Create the database, start the app, back everything up |

## Setup (about 10 minutes)

**1. Install MySQL** if you do not have it.

- macOS: `brew install mysql` then `brew services start mysql`
  (a fresh Homebrew install has user `root` with an empty password)
- Windows: MySQL Installer from dev.mysql.com, "Server only"; remember the root password you choose

**2. Install the Python packages** (inside the project folder):

```
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**3. Tell the app how to reach MySQL.** Copy `.env.example` to `.env` and set `DB_USER` and
`DB_PASSWORD` (leave the password empty if root has none). If you skip the password,
`setup_db.py` asks for it in the next step and saves it for you.

**4. Create the database and load the sample data:**

```
python setup_db.py
```

This drops and recreates the database `medical_center`, runs `schema.sql` and `seed.sql`, and
copies three sample images into `uploads/`. Run it again any time to reset to a clean state.

**5. Start the application:**

```
python run.py
```

Open <http://127.0.0.1:5050>.

### Signing in

The first page at <http://127.0.0.1:5050> is the app's own sign-in screen.

![Sign-in screen](docs/sign_in_screen.png)

Enter one of the demo usernames below. The password is `demo1234` for all of them. The
sign-in page itself explains the accounts, and its **Use** buttons fill in the form for you.

| Username | Person | Role | What this account can do |
|---|---|---|---|
| `reception` | Laura Reyes | Administrator / Receptionist | Register patients, book appointments, send reminders, set and approve budgets |
| `brown` | Dr. Michael Brown | Specialist, Dentistry | Open his own dental cases: tooth chart, treatment plan, sessions and costs |
| `wilson` | Dr. Sarah Wilson | Specialist, Podiatry | Open her own podiatry cases, with the foot chart |
| `garcia` | Dr. Elena Garcia | Specialist, Physiotherapy | Her own cases; paid a fixed fee per session |
| `clark` | Dr. Emma Clark | Specialist, Dentistry | Second dentist; sees only her own cases |
| `finance` | Frank Miller | Finance / Accountant | Audit costs, record payments, calculate specialist payments, run reports |
| `admin` | Alex Morgan | System Administrator | Users, roles and permissions, settings, record locks, audit trail |

Each account sees a different menu and dashboard, because access is decided by the role. Start
with `reception` to look around.

How sign-in works:

- These are sample accounts created by `database/seed.sql` and stored in the `app_user` table.
  They are separate from the MySQL login in `.env`, which only the application uses.
- Passwords are stored as salted PBKDF2 hashes, never as plain text.
- A wrong username or password gives the same message for both, and the attempt is written to
  the audit trail.
- **Sign out** (top right) ends the session and releases any patient record the user had open
  for editing. A session also ends after 30 minutes without activity (configurable under
  Settings).
- To demonstrate two users at once, sign in as a second account in a private / incognito window.
- The system administrator creates real accounts under **Users** and can change any password
  there.

### If something goes wrong

| Message | Fix |
|---|---|
| `Could not connect to MySQL` | The server is not running, or `.env` has the wrong user or password |
| `Access denied for user 'root'` in Terminal, or the page "The application cannot sign in to MySQL" after pressing Sign in | `.env` has no (or the wrong) MySQL password. This is the password of your MySQL server, not `demo1234`. Run `python setup_db.py`: it asks for the password, saves it in `.env` and loads the data. Then `python run.py` |
| The page "The database has not been set up" | `python setup_db.py` has not been run successfully yet |
| Error 1419 while loading `schema.sql` | Your MySQL user may not create triggers. Use `root`, or run `SET GLOBAL log_bin_trust_function_creators = 1;` once |
| `Address already in use` | Another program uses port 5050: start with `PORT=5051 python run.py` |
| `cryptography package is required` | `pip install -r requirements.txt` was skipped |

## Where each requirement is implemented

| Brief | Requirement | Where to look |
|---|---|---|
| 4.1 | Unique patient ID, registration, search, update | `patient` table, trigger `trg_patient_bi`; `app/blueprints/patients.py` |
| 4.1 | Appointments, active/completed cases, financial summary on one screen | Patient page; views `v_appointment`, `v_patient_financials` |
| 4.2 | Departments, specialties, one case per specialist episode | `department`, `specialty`, `medical_case` |
| 4.2 | Case has one patient, one specialty, a responsible specialist | Foreign keys of `medical_case`, including the composite key to `specialist` |
| 4.2 | Specialty-specific forms | `template_field` + `clinical_record_value`; dental and foot charts in `templates/_macros.html` |
| 4.2 | Images and documents with date, description, uploader | `attachment`; `cases.upload`, `cases.attachment` |
| 4.3 | Create, reschedule, cancel, view; status tracking | `appointment`; `app/blueprints/appointments.py` |
| 4.3 | No double booking of specialist, room or patient | Triggers `trg_appointment_bi` / `_bu` |
| 4.3 | Reminder timing and method, delivery, notification status | `notification`; `app/reminders.py` (mock delivery into `outbox/`) |
| 4.4 | Budget, estimate, actual cost kept apart | `budget`, `treatment_plan_item.estimated_cost`, `treatment_session.actual_cost` |
| 4.4 | Invoiced, paid, outstanding | `financial_transaction`; view `v_case_financials` |
| 4.4 | Consolidated patient summary with case detail | View `v_patient_financials`; patient page |
| 4.4 | Warning when cost exceeds budget or approval limit | `services.budget_alerts()` |
| 4.5 | Specialist payment from completed and approved cases only | Procedure `sp_calculate_specialist_payment`, view `v_payment_eligible_case` |
| 4.5 | Configurable rules (percentage or fixed fee) | `payment_rule`; Finance > Payment rules |
| 4.5 | Status, calculation date, approver, payment reference | `specialist_payment` |
| 4.5 | Audit history of estimates, costs, budgets, approvals, payments | `audit_log`, written by triggers (schema section 4.4 to 4.6) |
| 4.5 | Case-level and period reports | Case finance page; `app/blueprints/reports.py` (screen, print, CSV) |
| 4.6 | One editor per patient record, enforced by the database | `record_lock` (primary key = `patient_id`); `app/locks.py` |
| 4.6 | Release on close or logout, timeout for abandoned sessions | `locks.release`, `locks.release_all`, `expires_at`, setting `lock_timeout_minutes` |
| 4.6 | No overwriting of another user's changes | `patient.row_version` check in `patients.save` |
| 5 | Authentication, role-based permissions, protected files | `app/security.py`; `role`, `permission`, `role_permission` |
| 5 | Backup and recovery | `backup.py` (database dump + attachment files in one archive) |

## Design decisions the brief asks for

**Read-only viewing while a record is locked: allowed.** A receptionist must still be able to
look up a phone number, and a second specialist must be able to read the record, while a
colleague edits. Only writing is exclusive. The second user is told who holds the lock, since
when and until when, and can wait, try again, or press "Request access" (the editor then sees
who is waiting).

**What the lock covers.** Everything in the patient's clinical record: personal and medical
details, cases, clinical records, treatment plans and estimates, sessions and actual costs,
attachments. Appointments and the finance ledger are separate records that do not need the
patient lock; they are protected by their own transactions and constraints.

**One Specialist role instead of Dentist / Podiatrist roles.** The specialty of the specialist
decides which clinical form appears and which cases can be opened. A new specialty therefore
needs no new role and no new code.

**Clinical privacy.** The clinical content of a case (diagnosis, records, images) is visible only
to its responsible specialist. Reception and finance see the case header and its costs; other
specialists see that the case exists.

More detail, including normalisation and every trigger, is in `docs/DESIGN.md`.

## Code map

```
app/
  __init__.py        application factory, template filters, error handlers
  config.py          settings from .env
  db.py              one connection + one transaction per request, SQL helpers
  security.py        login session, permission decorator, CSRF check
  locks.py           patient record lock (acquire, require, release, expire)
  services.py        settings, audit helper, form validation, budget alerts
  reminders.py       reminder job and mock delivery
  blueprints/        auth, main (dashboard), patients, cases, appointments,
                     finance, reports, admin
  templates/         HTML pages; _macros.html holds the dental and foot charts
  static/app.css     the stylesheet
```

## Tests

```
python -m pytest
```

The tests build their own database (`medical_center_test`) from `schema.sql` and `seed.sql`, so
they never touch your data. See `docs/TESTING.md`.

## Scope

Educational project with fictional data. Reminders are delivered by a mock module, and specialist
payments are calculated and recorded but no money is transferred, as the brief allows. The
clinical forms and sample images are illustrative.
