# Medical Center Management System

A simple, beginner-friendly **MySQL + single-file Flask** web application built around the **Fall 2026 Medical Center Management System** project requirements and 10-step demo walkthrough.

## What's in the repository

| Path | Description |
|---|---|
| `database/schema.sql` | 17 small tables, 2 views (`v_case_summary`, `v_patient_summary`), and 5 basic triggers (plain SQL types only — no stored procedures, `ENUM`, `JSON`, or generated columns) |
| `database/seed.sql` | Barebones sample data matching Appendices A–F (John Smith + Mary Jones across Dentistry, Podiatry, Physiotherapy) |
| `database/queries.sql` | 19 plain `SELECT` queries + interactive lock and trigger demos |
| `docs/ER_model.mmd` | Simplified Mermaid ER diagram with white relationship lines for GitHub dark mode |
| `docs/DESIGN.md` | Requirement-by-requirement checklist, locking policy, and backup strategy |
| `docs/DEMO_SCRIPT.md` | Click-by-click 10-step live presentation guide (also built into `/demo` inside the web app) |
| `app.py` | Entire Flask web app in one clean, beginner-readable Python file (no JavaScript) |
| `templates/`, `static/style.css` | 9 clean HTML templates + burgundy, cream & slate-blue stylesheet |
| `setup_db.py`, `run.py` | Load MySQL schema/seed and start the web app |

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 setup_db.py
python3 app.py
```

Open **http://127.0.0.1:5050** — click **Use Account** on any demo role (`reception`, `brown`, `wilson`, `garcia`, `finance`, `admin`, all password `demo1234`), and click **Demo Steps** in the top nav bar to follow the 10-step walkthrough live.
