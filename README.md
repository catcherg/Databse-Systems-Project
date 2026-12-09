# Medical Center Management System (Simple MySQL Edition)

Database Systems project — a clean, beginner-friendly MySQL database design for a multi-specialty medical center.

## What was simplified

The SQL files in `database/` use **basic SQL only**:
- **17 plain tables** (`CREATE TABLE`, `PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, simple `CHECK`)
- **2 simple summary views** (`v_case_summary` and `v_patient_budget_summary`)
- **4 basic triggers** (prevent double-booking, freeze completed case costs, only pay approved cases, auto-log cost audits)
- **0 stored procedures, 0 JSON columns, 0 generated columns**

## Files to use

| Path | Description |
|---|---|
| `database/schema.sql` | Creates the `medical_center` database, 17 tables, 2 summary views, and 4 basic triggers |
| `database/seed.sql` | Inserts sample staff, specialties, patients, cases, specialty records, plans, sessions, images, appointments, budgets, transactions, and payments |
| `database/queries.sql` | Ready-to-run basic `SELECT` queries (plus commented `INSERT`/`UPDATE` examples) demonstrating every requirement |
| `docs/DESIGN.md` | Plain-English explanation of every table and how it satisfies each requirement |

> **Note:** Only the SQL layer (`database/` and docs) was simplified. The older Flask web app in `app/` and `tests/` was left untouched and still expects the previous 28-table schema.

## How to run in MySQL

```bash
mysql -u root -p < database/schema.sql
mysql -u root -p < database/seed.sql
mysql -u root -p < database/queries.sql
```

Or inside MySQL Workbench / MySQL CLI, open and execute in order:
1. `database/schema.sql`
2. `database/seed.sql`
3. `database/queries.sql`

## Requirements covered

- **Shared patient record:** `patients` (one record per patient across all specialties) + `record_locks` (`patient_id` primary key ensures one editor at a time)
- **Specialty-specific clinical records:** separate tables `dental_records`, `podiatry_records`, `physio_records` linked to `medical_cases`
- **Treatment plans, actual costs, images, and case histories kept separate:** `medical_cases`, `treatment_plans`, `treatment_sessions`, `case_images`
- **Administrative management:**
  - Appointments & conflict checks (`appointments`)
  - Patient & case budgets (`budgets`, `financial_transactions`, `v_patient_budget_summary`)
  - Reviewing cases & auditing costs (`medical_cases`, `cost_audit_log`, `v_case_summary`)
  - Calculating specialist payments for completed & approved cases (`specialists`, `specialist_payments`)
