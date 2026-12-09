# Medical Center Management System (Simple MySQL Edition)

A beginner-friendly MySQL database implementing every requirement in the **Medical Center Management System — Project Description and Requirements (Fall 2026)**.

## What is inside `database/`

- **17 small tables**, **2 summary views**, and **5 short triggers**
- Plain SQL types only (`INT`, `VARCHAR`, `DATE`, `TIME`, `DATETIME`, `DECIMAL`, `TEXT`, `BOOLEAN`) — no stored procedures, no `ENUM`, no `JSON`, no generated columns

| File | What it does |
|---|---|
| `database/schema.sql` | Creates `medical_center`, all 17 tables, 2 views (`v_case_summary`, `v_patient_summary`), and 5 triggers |
| `database/seed.sql` | Barebones sample data matching Appendices A–F (John Smith + Mary Jones across Dentistry, Podiatry, and Physiotherapy) |
| `database/queries.sql` | Basic `SELECT` queries for every requirement (4.1–4.6) + commented interactive lock & trigger demos |
| `docs/ER_model.mmd` | Mermaid ER diagram for all 17 tables and their relationships |
| `docs/DESIGN.md` | Requirement-by-requirement checklist, locking policy, and backup strategy |

## How to run (in order)

```bash
mysql -u root -p < database/schema.sql
mysql -u root -p < database/seed.sql
mysql -u root -p < database/queries.sql
```

Or open and run those three files in order inside MySQL Workbench / your SQL editor.
