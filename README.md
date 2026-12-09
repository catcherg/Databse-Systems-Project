# Medical Center Management System

A super simple **MySQL + single-file Flask** project covering all Fall 2026 project brief requirements.

## Files

| Path | Description |
|---|---|
| `database/schema.sql` | 17 small tables, 2 views (`v_case_summary`, `v_patient_summary`), and 5 basic triggers |
| `database/seed.sql` | Barebones sample data (John Smith + Mary Jones across Dentistry, Podiatry, Physiotherapy) |
| `database/queries.sql` | Plain `SELECT` queries + lock and trigger demos |
| `docs/ER_model.mmd` | Mermaid ER diagram (dark-mode white lines for GitHub) |
| `docs/DESIGN.md` | Requirement checklist, locking policy, and backup strategy |
| `docs/DEMO_SCRIPT.md` | In-class demo steps |
| `app.py` | Entire Flask web app in one simple file |
| `templates/`, `static/style.css` | 7 barebones HTML templates + tiny 25-line maroon/cream stylesheet (no JavaScript) |
| `setup_db.py` | Loads `schema.sql` + `seed.sql` into MySQL |

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 setup_db.py
python3 app.py
```

Open **http://127.0.0.1:5050** (all demo passwords: `demo1234` — `reception`, `brown`, `wilson`, `garcia`, `finance`, `admin`).
