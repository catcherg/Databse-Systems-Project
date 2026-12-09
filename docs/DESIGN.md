# Simple Database Design Notes

This project uses a beginner-friendly MySQL schema in `database/schema.sql`, `database/seed.sql`, and `database/queries.sql`.

It has **15 simple tables**, **2 summary views**, and **4 basic triggers** — using only plain SQL types (`INT`, `VARCHAR`, `DATE`, `TIME`, `DECIMAL`, `TEXT`, `BOOLEAN`), `PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, and basic `CHECK` constraints.

## Tables (15)

1. **`specialties`** — Clinic specialties (`Dentistry`, `Podiatry`, `Physiotherapy`).
2. **`staff`** — Clinic staff (`RECEPTION`, `FINANCE`, `SPECIALIST`), each specialist's `specialty_id`, and their payment rule (`PERCENTAGE` or `FIXED` per session).
3. **`patients`** — One shared patient record used across all specialties.
4. **`medical_cases`** — Separate case histories linking one patient, one specialty, and one responsible specialist, plus `status`, `audit_status`, and `approved_amount`.
5. **`dental_records`** — Dentistry-specific clinical visit records.
6. **`podiatry_records`** — Podiatry-specific clinical visit records.
7. **`physio_records`** — Physiotherapy-specific clinical visit records.
8. **`treatment_plans`** — Planned procedures and **estimated** costs per case.
9. **`treatment_sessions`** — Delivered sessions and **actual** costs per case (separate from estimates).
10. **`case_images`** — X-rays, clinical photos, and reports per case.
11. **`appointments`** — Scheduling table (patient, specialist, room, date, start/end time, status).
12. **`budgets`** — Approved patient budgets.
13. **`patient_payments`** — Payments made by patients toward their cases.
14. **`specialist_payments`** — Calculated specialist payouts (`UNIQUE (case_id)` prevents paying twice).
15. **`cost_audit_log`** — Simple audit log filled automatically when case costs are approved or rejected.

## Views (2)

- **`v_case_summary`** — Estimated cost, actual cost, and total paid for every case.
- **`v_patient_summary`** — Approved budget, total estimated, total actual, and total paid per patient across all specialties.

## Basic Triggers (4)

1. **`trg_no_double_booking`** (`BEFORE INSERT ON appointments`) — Blocks overlapping bookings for the same specialist, patient, or room.
2. **`trg_lock_completed_case`** (`BEFORE INSERT ON treatment_sessions`) — Blocks adding new session costs once a case is `COMPLETED`.
3. **`trg_only_pay_approved_case`** (`BEFORE INSERT ON specialist_payments`) — Blocks paying a specialist unless the case is `COMPLETED` and `APPROVED`.
4. **`trg_log_cost_audit`** (`AFTER UPDATE ON medical_cases`) — Automatically logs `APPROVED`/`REJECTED` cost audit decisions into `cost_audit_log`.
