# Simple Database Design Notes (Fall 2026 Brief)

This document maps every requirement in *Medical Center Management System — Project Description and Requirements (November 2026)* to our beginner-friendly MySQL schema in `database/schema.sql`, `database/seed.sql`, and `database/queries.sql`.

The database uses **plain SQL only** (`INT`, `VARCHAR`, `DATE`, `TIME`, `DATETIME`, `DECIMAL`, `TEXT`, `BOOLEAN`, `PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, `CHECK`, **2 simple views**, and **10 basic triggers** — no stored procedures, no `ENUM`, no `JSON`, no generated columns).

---

## 1. Requirements checklist (Sections 3–7 & Appendices A–I)

| Brief Section | Requirement | How it is met |
|---|---|---|
| **3. Users & Roles** | Receptionist, Dentist, Podiatrist, Other Specialist, Finance, System Admin | `users.role` (`SYSADMIN`, `RECEPTION`, `SPECIALIST`, `FINANCE`) + `specialists` linked to `specialties` so any new specialty works without adding new roles. |
| **4.1 Patient Management (Appendix A)** | Unique patient ID, personal/contact/address/emergency contact/medical info, registration date, search, multi-specialty view | `patients` table (`patient_id` PK) + `v_patient_summary` + queries in `queries.sql`. |
| **4.2 Specialty & Case Management (Appendices C & D)** | Departments & specialties, separate case per episode, 1 patient + 1 specialty + 1 responsible specialist, specialty-specific clinical forms, images/documents with date, description & uploader | `specialties` (`department_name`, `specialty_name`), `medical_cases` (composite FK ensures specialist practises the case's specialty), separate `dental_records`, `podiatry_records`, `physio_records`, and `attachments` (`file_path`, `file_type`, `description`, `uploaded_by`, `uploaded_at`). |
| **4.3 Appointments & Reminders (Appendix B)** | Create/reschedule/cancel, duration, type, status, reminder method/timing/status, no double-booking | `appointments` (`duration_minutes`, `appointment_type`, `status`, `reminder_method`, `reminder_hours_before`, `reminder_status`, `reminder_sent_at`) + triggers `trg_no_double_booking` (INSERT) and `trg_no_double_booking_update` (UPDATE). |
| **4.4 Patient Budget & Finance (Appendix E)** | Allocated & approved budgets (patient or case), estimates separate from actuals, variance explanations, distinct invoices vs payments, consolidated summary + overrun alerts | `budgets` (`allocated_amount`, `approved_amount`, `effective_from`/`effective_to`), `treatment_plans` (estimates), `treatment_sessions` (actuals), `medical_cases.variance_explanation`, `financial_transactions` (`INVOICE` / `PAYMENT` / `REFUND`), `v_case_summary`, `v_patient_summary`, and overrun alert query in `queries.sql`. |
| **4.5 Specialist Payment & Auditing (Appendix F)** | Pay only completed & approved cases, configurable `%` or fixed fee, status/date/approver/reference, audit trail, case & period reports | `specialists` (`payment_type`, `payment_rate`), `specialist_payments` (`UNIQUE(case_id)` + `calculation_basis`, `rate_used`, `eligible_amount`, `calculation_date`, `approved_by`, `payment_reference`), `trg_only_pay_approved_case`, `audit_log` + `trg_log_cost_audit`, and case/period report queries in `queries.sql`. |
| **4.6 Concurrent Editing Lock (Appendix G)** | Only one editor per patient record, DB-enforced lock, explicit release, timeout/expiry, waiting user, read-only policy | `record_locks` (`patient_id` PRIMARY KEY blocks a second lock at the database level; `lock_start`, `expires_at` lease timeout, `waiting_user_id`). |
| **5. Non-Functional Requirements** | Integrity, auditability, maintainability, backup & recovery | `PRIMARY KEY`, `FOREIGN KEY`, composite FK, `UNIQUE`, `CHECK` constraints, `audit_log`, separate specialty record tables, and simple `mysqldump` + `uploads/` backup strategy below. |

---

## 2. Design decisions requested by the brief

- **Read-only viewing while a record is locked (Section 4.6 & Appendix G): Allowed.** Receptionists and other specialists can still view a patient's shared details read-only while another user holds the row in `record_locks`. Only editing requires holding the active lock (`expires_at > NOW()`). Another user can record themselves in `waiting_user_id` and wait until the holder deletes the lock row or `expires_at` passes.
- **Budget, invoicing, and payment are modeled separately (Appendix E):** `budgets` stores allocated/approved spending limits; `financial_transactions` separates `'INVOICE'` rows (charges) from `'PAYMENT'`/`'REFUND'` rows (money received). Totals are computed in `v_case_summary` and `v_patient_summary`, never stored as redundant columns.
- **Adding a new specialty (Section 5 Maintainability):** Add a row to `specialties`, assign specialists to it in `specialists`, and create a dedicated clinical record table (e.g. `dermatology_records`) linked by `case_id`.
- **Backup & recovery strategy (Section 5):** Schedule daily `mysqldump medical_center > backup.sql` alongside copying the `uploads/` attachment directory to off-machine storage; restore by reloading `backup.sql` and restoring `uploads/`.

---

## 3. Basic Triggers (10)

1. **`trg_no_double_booking`** (`BEFORE INSERT ON appointments`) — Blocks overlapping `PENDING`/`CONFIRMED` bookings for the same specialist, patient, or room.
2. **`trg_no_double_booking_update`** (`BEFORE UPDATE ON appointments`) — Same conflict check when rescheduling an appointment.
3. **`trg_lock_completed_session`** (`BEFORE INSERT ON treatment_sessions`) — Blocks adding new session costs to a `COMPLETED` or `CANCELLED` case.
4. **`trg_lock_completed_plan`** (`BEFORE INSERT ON treatment_plans`) — Blocks adding new treatment plan estimates to a `COMPLETED` or `CANCELLED` case.
5. **`trg_only_pay_approved_case`** (`BEFORE INSERT ON specialist_payments`) — Blocks paying a specialist unless the case is `COMPLETED` and `APPROVED`.
6. **`trg_log_cost_audit`** (`AFTER UPDATE ON medical_cases`) — Automatically logs `APPROVED` / `REJECTED` audit decisions in `audit_log`.
7. **`trg_log_estimate_change`** (`AFTER INSERT ON treatment_plans`) — Automatically logs new treatment plan estimates in `audit_log`.
8. **`trg_log_actual_cost`** (`AFTER INSERT ON treatment_sessions`) — Automatically logs new delivered session costs in `audit_log`.
9. **`trg_log_budget_change`** (`AFTER INSERT ON budgets`) — Automatically logs new patient/case budgets in `audit_log`.
10. **`trg_protect_audit_log`** (`BEFORE DELETE ON audit_log`) — Keeps `audit_log` append-only by blocking `DELETE`.

---

## 4. Sample data (`seed.sql`)

Matches **Appendices A–F** for **John Smith (`patient_id = 1`)**:
- Dentistry (Case 1): estimated **€200**, actual **€180**, variance **-€20**, Dr. Brown payment (60%) = **€108**
- Podiatry (Case 2): estimated **€140**, actual **€120**, variance **-€20**, Dr. Wilson payment (60%) = **€72**
- Patient totals: budget **€500**, actual **€300**, remaining **€200**, invoiced **€300**, paid **€250**, outstanding **€50**
- **Mary Jones (`patient_id = 2`)** has Case 3 (Physiotherapy, completed & `PENDING` audit, 2 sessions × €35 = **€70** fixed-fee demo) and Case 4 (Dentistry, `IN_TREATMENT`, triggers the budget overrun warning).
