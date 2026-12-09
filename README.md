# Medical Center Management System

A simple, beginner-friendly **MySQL + Flask** web application implementing every requirement of the **Medical Center Management System (Fall 2026)** project brief.

## Project layout

| Path | Description |
|---|---|
| `database/schema.sql` | 17 small tables, 2 views (`v_case_summary`, `v_patient_summary`), and 5 basic triggers (no stored procedures, `ENUM`, `JSON`, or generated columns) |
| `database/seed.sql` | Barebones sample data matching Appendices A–F (John Smith + Mary Jones across Dentistry, Podiatry, and Physiotherapy) |
| `database/queries.sql` | 19 plain `SELECT` queries + interactive lock and trigger demos |
| `docs/ER_model.mmd` | Clean Mermaid ER diagram (dark-mode styled for GitHub) |
| `docs/DESIGN.md` | Requirement-by-requirement checklist, locking policy, and backup strategy |
| `docs/DEMO_SCRIPT.md` | Step-by-step live demo walkthrough in the web app |
| `app/` | Simplified Flask web app (`db.py`, `routes.py`, `app.css`, and 8 HTML templates) |
| `setup_db.py`, `run.py` | Load the MySQL database and start the web app |

## Quick start

```bash
# 1. Install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Load the MySQL schema and sample data (prompts for MySQL root password if needed)
python3 setup_db.py

# 3. Start the web app
python3 run.py
```

Open **<http://127.0.0.1:5050>** and sign in using any quick-fill demo account (password `demo1234`):
- `reception` — Laura Reyes (register patients, book appointments, send reminders, set budgets)
- `brown` — Dr. Michael Brown (Dentistry cases, dental records, X-ray uploads)
- `wilson` — Dr. Sarah Wilson (Podiatry cases, podiatry records, concurrent lock demo)
- `garcia` — Dr. Elena Garcia (Physiotherapy cases, fixed €35/session specialist pay)
- `finance` — Frank Miller (cost audits, invoices, payments, specialist remuneration, reports)
- `admin` — Alex Morgan (full access + force-release editing locks)
