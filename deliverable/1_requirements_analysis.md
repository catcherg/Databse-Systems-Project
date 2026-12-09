# 1. Requirements Analysis

## 1.1 Project Overview
The **Medical Center Management System** supports daily operations for a multi-specialty clinic (Dentistry, Podiatry, and Physiotherapy). It maintains **one shared patient record** per patient while keeping each specialty's clinical records, treatment plans, actual costs, images, and case histories organised separately.

---

## 1.2 Users and Roles

| Role | Demo Account | Main Responsibilities | Access Restrictions |
|---|---|---|---|
| **Administrator / Receptionist** | `reception` | Register/update patients, book/reschedule/cancel appointments, send reminders, set budgets, approve treatment plans | Cannot view private clinical diagnoses, specialty records, or clinical images; cannot audit costs or pay specialists |
| **Dentist** (`SPECIALIST`) | `brown` | Open and manage Dentistry cases, fill dental clinical records, attach X-rays, propose plans, record actual sessions | Can only open own dental cases; cannot view other specialists' cases or Finance screens |
| **Podiatrist** (`SPECIALIST`) | `wilson` | Open and manage Podiatry cases, fill podiatry clinical records (foot area, gait, skin, nail, mobility), attach photos, record sessions | Can only open own podiatry cases; cannot view dental/physio clinical records |
| **Physiotherapist** (`SPECIALIST`) | `garcia` | Open and manage Physiotherapy cases (body area, range of motion, exercise plan), paid fixed fee per session | Can only open own physio cases |
| **Finance / Accountant** | `finance` | Review completed case costs, approve/reject audits, issue invoices, record patient payments, configure payment rules, calculate specialist pay, run reports, view audit log | Cannot view private clinical notes or upload clinical images |
| **System Administrator** | `admin` | Full oversight of staff, locks (including force-release), budgets, audits, and configuration | Full system access |

---

## 1.3 Main Workflows
1. **Patient Registration:** Reception registers a patient once in `patients`, creating a unique `patient_id` shared by all departments.
2. **Appointments & Reminders:** Reception schedules appointments with a specialist, room, duration, type, and reminder preference (`EMAIL`/`SMS`). Triggers block overlapping bookings. Reminders are dispatched and logged (`PENDING` → `SENT`).
3. **Concurrent Record Editing:** Before editing a patient or opening a case, a user clicks **Open for Editing**, creating a 15-minute lease row in `record_locks`. Other users can still view the record **read-only** and click **Request Access** (`waiting_user_id`), but cannot write until the lock is released or expires.
4. **Specialty Clinical Cases:** Each specialist opens a separate row in `medical_cases`, records visits in their specialty's table (`dental_records`, `podiatry_records`, or `physio_records`), attaches files (`attachments`), enters estimated costs (`treatment_plans`), records actual delivered sessions (`treatment_sessions`), and marks the case `COMPLETED` with any variance explanation.
5. **Budgets, Auditing & Specialist Payments:** Reception/Finance monitors overall patient budgets (`budgets`) with automatic overrun warnings (`v_patient_summary`). Finance audits completed cases, issues distinct `INVOICE` and `PAYMENT` entries (`financial_transactions`), and calculates specialist remuneration (`specialist_payments`) from **completed and approved cases only**, using configurable `PERCENTAGE` or `FIXED` per-session rules.

---

## 1.4 Business Rules & Enforcement

| # | Business Rule | How Enforced |
|---|---|---|
| 1 | Every patient has a unique ID | `patients.patient_id` (`AUTO_INCREMENT PRIMARY KEY`) |
| 2 | A patient may have multiple appointments and clinical cases | 1:N foreign keys from `appointments` and `medical_cases` to `patients` |
| 3 | A case belongs to one patient, one specialty, and a responsible specialist of that specialty | `NOT NULL` FKs + composite FK `(specialist_id, specialty_id)` → `specialists(specialist_id, specialty_id)` |
| 4 | Multiple specialists can supervise the same patient concurrently | Separate rows in `medical_cases` per specialty/specialist |
| 5 | Each specialty uses its own clinical fields | Separate tables: `dental_records`, `podiatry_records`, `physio_records` |
| 6 | Estimated costs must be distinguishable from actual costs | Separate tables: `treatment_plans` (estimates) vs `treatment_sessions` (actuals) |
| 7 | Specialist payment only from completed and approved cases | Trigger `trg_only_pay_approved_case` + `UNIQUE (case_id)` on `specialist_payments` |
| 8 | Financial changes and approvals must be traceable | `audit_log` populated automatically by triggers (`trg_log_cost_audit`, `trg_log_estimate_change`, `trg_log_actual_cost`, `trg_log_budget_change`) and protected from deletion (`trg_protect_audit_log`) |
| 9 | Only one user may edit a patient record at a time | `record_locks.patient_id` as `PRIMARY KEY` + 15-minute expiry lease |
| 10 | Access follows role and specialty permissions | Server-side role & ownership checks in `app.py` (returns `403 Forbidden` on unauthorized access) |

---

## 1.5 Non-Functional Considerations
- **Read-only viewing while locked:** Allowed, so receptionists can still answer phone calls and other specialists can read allergies/medical history while a colleague edits. Only writes require holding the lock.
- **Data integrity:** `PRIMARY KEY`, `FOREIGN KEY`, composite FK, `UNIQUE`, `CHECK` constraints (non-negative money, `end_time > start_time`, `approved_amount <= allocated_amount`), and 10 MySQL triggers.
- **Maintainability:** Adding a new specialty requires inserting a row in `specialties` and adding one small clinical record table linked by `case_id`.
- **Backup & recovery:** Daily `mysqldump medical_center > backup.sql` plus copying the `uploads/` attachment directory to off-machine storage; restore by loading `backup.sql` and restoring `uploads/`.
