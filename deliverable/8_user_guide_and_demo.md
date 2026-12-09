# 8. User Guide & Final Project Demonstration

## Setup & Starting the App
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 setup_db.py
python3 app.py
```
Open **http://127.0.0.1:5050** in your browser.

## Demo Accounts (password for all: `demo1234`)
Click **Use** next to any account on the login page:
- `reception` — Laura Reyes (Receptionist: patients, appointments, reminders, budgets)
- `brown` — Dr. Michael Brown (Dentistry specialist)
- `wilson` — Dr. Sarah Wilson (Podiatry specialist)
- `garcia` — Dr. Elena Garcia (Physiotherapy specialist, fixed €35/session)
- `finance` — Frank Miller (Finance: cost audits, invoices, payments, specialist pay, reports)
- `admin` — Alex Morgan (System Admin: full access + force-release locks)

## Main Screens
- **Dashboard (`/`):** Clinic overview counts, budget alerts, upcoming appointments, and pending audit queue.
- **Patients (`/patients` & `/patient/<id>`):** Search/register shared patients, acquire/release the 15-minute editing lock, update patient details, monitor/set budgets, and view separate specialty cases.
- **Case (`/case/<id>`):** Specialty-specific clinical form (Dental / Podiatry / Physio), file uploads (X-rays/photos), treatment plan estimates, delivered sessions (actual costs), completion with variance notes, cost audit approval, and patient payment ledger.
- **Appointments (`/appointments`):** Schedule appointments (double-booking prevented by triggers), update status, and send pending reminders (`outbox/`).
- **Finance (`/finance`):** Calculate and pay specialist remuneration, review all case costs, edit specialist payment rules, filter period financial reports, and inspect the audit trail.

## Live Demo Steps (Web App + MySQL)
1. **Web App (single tab using Switch User):**
   - `reception`: show Dashboard + register a patient → book Dr. Brown & Dr. Wilson → try double-booking (trigger blocks it) → click **Send Pending Reminders**.
   - `brown`: lock patient → open Dentistry case → fill dental record → upload X-ray → add €200 estimate. Keep lock active.
   - Click **Switch User** → `wilson`: open same patient → show yellow lock warning (read-only allowed) → click **Request Access** → click **Switch User** back to `brown` to see waiting user.
   - `brown` releases lock → `wilson` locks patient → opens separate Podiatry case → show Dr. Brown's case is *Private*.
   - `reception`: set €300 budget (red overrun warning) → update to €500 → approve plans.
   - `brown` & `wilson`: record actual sessions → add variance note → mark **Completed**.
   - `finance`: approve audit & issue invoice → record patient payment → calculate specialist pay (60% and €35/session) → mark `PAID` → show period report & audit trail.
2. **MySQL Workbench (optional SQL proof):**
   - Open `6_demo_queries.sql` (or `database/queries.sql`) and highlight Steps 1–10 one by one to demonstrate every table, view, and all 10 triggers directly inside MySQL.
