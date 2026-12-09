# Simple Database Design Notes

This document explains the simplified MySQL schema in `database/schema.sql`, `database/seed.sql`, and `database/queries.sql`.

The database is intentionally written with **basic SQL only** (`CREATE TABLE`, `PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, `CHECK`, 2 simple `VIEW`s, 4 short `TRIGGER`s, and standard `SELECT` / `INSERT` / `UPDATE` / `DELETE` queries) — **no stored procedures, no JSON columns, and no generated columns**.

---

## 1. How the schema fits every requirement

| Requirement | Tables / Views used | How it works |
|---|---|---|
| **Shared patient record** | `patients`, `record_locks` | Each patient has one row in `patients` shared by all specialties. `record_locks` has `patient_id` as its `PRIMARY KEY`, so only one user can lock a patient record at a time. |
| **Separate case histories per specialty** | `specialties`, `specialists`, `medical_cases` | Each row in `medical_cases` links one patient, one specialty, and one responsible specialist. The same patient can have separate Dental, Podiatry, and Physiotherapy cases at the same time. |
| **Specialty-specific clinical records** | `dental_records`, `podiatry_records`, `physio_records` | Each specialty has its own simple table with its own clinical columns (e.g. `affected_teeth` for Dentistry, `affected_foot_area` / `gait_assessment` for Podiatry, `body_region` / `exercise_plan` for Physiotherapy), linked to `medical_cases` by `case_id`. |
| **Treatment plans (estimated costs)** | `treatment_plans` | Planned procedures, number of sessions, estimated cost, and approval status per case. |
| **Delivered sessions (actual costs)** | `treatment_sessions` | Actual procedures delivered and actual cost per session, kept separate from estimates so both can be compared. |
| **Images & files per case** | `case_images` | Stores file metadata (`file_name`, `file_path`, `category`, `description`, `uploaded_by`, `uploaded_at`) linked to `case_id`. |
| **Manage appointments** | `appointments` | Date, start/end time, room, specialist, patient, optional case, status, and reminder fields. A simple `SELECT` query checks for overlapping bookings before inserting. |
| **Monitor patient budgets** | `budgets`, `financial_transactions`, `v_patient_budget_summary` | Patient budgets (`case_id IS NULL`) and case budgets (`case_id` set) are tracked alongside invoices and payments. `v_patient_budget_summary` shows budget, estimated, actual, invoiced, and paid totals per patient. |
| **Review cases & audit costs** | `medical_cases` (`audit_status`, `approved_amount`, `audited_by`, `audited_at`, `audit_notes`), `cost_audit_log`, `v_case_summary` | Completed cases move to `audit_status = 'PENDING'`. Admin/finance staff compare estimated vs actual cost in `v_case_summary`, approve the final amount, and log the review in `cost_audit_log`. |
| **Calculate specialist payments** | `specialists` (`payment_type`, `payment_rate`), `specialist_payments` | Supports `PERCENTAGE` (e.g. 60% of approved case cost) and `FIXED_PER_SESSION` (e.g. €35 per delivered session). Only `COMPLETED` and `APPROVED` cases qualify, and `UNIQUE (case_id)` prevents paying twice for the same case. |

---

## 2. Table overview (17 tables + 2 views)

1. **`users`** — Staff logins and roles (`ADMIN`, `RECEPTION`, `SPECIALIST`, `FINANCE`).
2. **`specialties`** — Specialties (`Dentistry`, `Podiatry`, `Physiotherapy`) and their department names.
3. **`specialists`** — Links a user to their specialty, license number, and payment rule (`PERCENTAGE` or `FIXED_PER_SESSION`).
4. **`patients`** — Shared patient demographic, contact, allergy, and general medical information.
5. **`record_locks`** — Simple lock table (`patient_id` as PK) so only one user edits a patient record at once.
6. **`medical_cases`** — One clinical case per patient + specialty + specialist, including case status and cost audit status.
7. **`dental_records`** — Dentistry-specific visit records.
8. **`podiatry_records`** — Podiatry-specific visit records.
9. **`physio_records`** — Physiotherapy-specific visit records.
10. **`treatment_plans`** — Planned procedures and **estimated** costs per case.
11. **`treatment_sessions`** — Delivered sessions and **actual** costs per case.
12. **`case_images`** — X-rays, clinical photos, and reports attached to a case.
13. **`appointments`** — Appointment schedule, room, status, and reminder tracking.
14. **`budgets`** — Patient-level (`case_id IS NULL`) and case-level budgets.
15. **`financial_transactions`** — Invoices, patient payments, and refunds per case.
16. **`specialist_payments`** — Calculated and paid specialist remuneration (one per completed & approved case).
17. **`cost_audit_log`** — Plain audit trail of cost reviews and payment actions.

**Views (2):**
- **`v_case_summary`** — Shows each case with its total estimated cost, total actual cost, total invoiced, and total paid.
- **`v_patient_budget_summary`** — Shows each patient's approved budget, total estimated, total actual, total invoiced, and total paid across all specialties.

**Basic Triggers (4):**
1. **`trg_no_double_booking`** (`BEFORE INSERT ON appointments`) — Blocks overlapping `PENDING`/`CONFIRMED` bookings for the same specialist, patient, or room.
2. **`trg_lock_completed_case_costs`** (`BEFORE INSERT ON treatment_sessions`) — Blocks adding new session costs once a case is `COMPLETED` or `CANCELLED`.
3. **`trg_only_pay_approved_case`** (`BEFORE INSERT ON specialist_payments`) — Blocks creating a specialist payment unless the case is both `COMPLETED` and `APPROVED`.
4. **`trg_log_case_audit`** (`AFTER UPDATE ON medical_cases`) — Automatically inserts a row into `cost_audit_log` whenever a case's `audit_status` changes to `APPROVED` or `REJECTED`.

---

## 3. Sample data numbers (`seed.sql`)

John Smith (`patient_id = 1`) demonstrates the main multi-specialty workflow:

| Case | Specialty | Estimated | Actual | Approved | Specialist Payment (60%) |
|---|---|---|---|---|---|
| Case 1 | Dentistry (Dr. Brown) | €200.00 | €180.00 | €180.00 | €108.00 |
| Case 2 | Podiatry (Dr. Wilson) | €140.00 | €120.00 | €120.00 | €72.00 |
| **Total** | | **€340.00** | **€300.00** | **€300.00** | **€180.00** |

- Overall patient budget: **€500.00** (remaining budget: **€200.00**)
- Invoiced: **€300.00**, Paid: **€250.00**, Outstanding balance: **€50.00**
- Mary Jones (`patient_id = 2`, Case 4, Physiotherapy) is ready in the audit queue (`status = 'COMPLETED'`, `audit_status = 'PENDING'`) to demonstrate approving a case and calculating Dr. Garcia's fixed-fee payment (`4 sessions × €35 = €140`).
