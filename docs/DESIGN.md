# Design notes

How the data model follows from the brief, and why each rule is enforced where it is.
Read this together with `ER_model.pdf` and `database/schema.sql`.

## 1. From the brief to the model

The brief suggests 14 entities. All 14 are in the schema; some were renamed or split.

| Suggested entity | In the schema | Change and reason |
|---|---|---|
| Patient | `patient` | Adds `patient_code` (PAT-0001) and `row_version` |
| User | `app_user`, `role`, `permission`, `role_permission` | Role is its own table; permissions are an M:N link so access rules are data, editable by the system administrator |
| Specialist | `specialist` | 1:1 with a user ("a specialist is a user") |
| Specialty | `specialty`, `department`, `template_field` | "Clinical template definition" became one row per form field |
| Case | `medical_case` | `CASE` is a reserved word in SQL |
| TreatmentPlan | `treatment_plan`, `treatment_plan_item` | "Proposed procedures" is a repeating group, so it gets its own table (1NF) |
| ClinicalRecord | `clinical_record`, `clinical_record_value` | Specialty-specific fields stored as (record, field, value) rows |
| Attachment | `attachment` | File metadata; the file itself is on disk under a random name |
| Appointment | `appointment`, `room`, `notification` | Reminder log is its own table: one appointment can have several attempts |
| Budget | `budget` | One table for patient-level and case-level budgets (`case_id` NULL or set) |
| FinancialTransaction | `financial_transaction` | Types INVOICE, PAYMENT, REFUND |
| SpecialistPayment | `specialist_payment`, `payment_rule` | The rule is a table so it can be configured |
| AuditLog | `audit_log` | As suggested |
| RecordLock | `record_lock`, `lock_request` | `lock_request` records who is waiting |

Two technical tables complete the list: `system_setting` (lock timeout, reminder defaults) and
`code_sequence` (counters behind PAT-0001, DEN-001, APT-1001, INV-0001).

## 2. Main relationships

- A **patient** has many **cases** and many **appointments** (rule 2).
- A **case** belongs to exactly one patient and one **specialty**, and has one responsible
  **specialist** (rule 3). All three are NOT NULL foreign keys.
- The same patient can have a dental case with Dr. Brown and a podiatry case with Dr. Wilson
  at the same time (rule 4): they are simply two rows in `medical_case`.
- A **specialty** defines many **template fields**; a **clinical record** stores one value per
  field (rule 5).
- A case has one **treatment plan** whose **items** hold the estimates, and many **treatment
  sessions** that hold the actual costs (rule 6). Estimate and actual cost live in different
  tables, so they cannot be confused.

## 3. Normalisation

The schema is in third normal form. Three places where that was a deliberate choice:

1. **No stored totals.** Estimated cost, actual cost, invoiced, paid, outstanding and remaining
   budget are not columns. They are computed by the views `v_case_financials` and
   `v_patient_financials`. A stored total could disagree with its detail rows; a view cannot.
2. **An appointment has no department column.** The brief lists "department" on the appointment
   form, but the department is determined by the specialist (specialist -> specialty ->
   department). Storing it again would be a transitive dependency. The view `v_appointment`
   shows it.
3. **An attachment has no patient column.** The patient follows from the case.

Two controlled exceptions, both snapshots of history rather than redundancy:

- `specialist_payment` copies the rate, fee and eligible amount that were used. If the rule
  changes next month, last month's payment must not change.
- `medical_case.approved_amount` fixes the amount the auditor approved.

## 4. Specialty-specific forms

Three designs were possible:

| Design | Problem |
|---|---|
| One wide table with every specialty's columns | Mostly NULLs; a new specialty means ALTER TABLE |
| One table per specialty (`dental_record`, `podiatry_record` ...) | Clean, but a new specialty means new tables and new code |
| **Template rows + value rows (chosen)** | A new specialty or field is an INSERT |

`template_field` describes each field (label, type, options, required, position).
`clinical_record_value` holds the answers with primary key (`record_id`, `field_id`).
Field types include `TOOTH_CHART` and `FOOT_CHART`, which the application draws as clickable
charts. Common fields that every specialty has (visit date, observations, notes) are ordinary
columns of `clinical_record`.

The cost of this design is that values are stored as text and checked by the application
(number, allowed option). The trigger `trg_record_value_bi` guarantees the one thing that must
never go wrong: a value can only use a field of the case's own specialty.

Physiotherapy in the sample data was added purely with INSERT statements, to show this.

## 5. Constraints: what the database refuses

| Rule | How |
|---|---|
| Unique patient ID | `UNIQUE (patient_code)`, generated by trigger from `code_sequence` |
| Case needs patient, specialty, specialist | NOT NULL foreign keys |
| The specialist must practise the case's specialty | Composite foreign key (`responsible_specialist_id`, `specialty_id`) -> `specialist (specialist_id, specialty_id)` |
| No negative money | `CHECK (amount > 0)`, `CHECK (estimated_cost >= 0)`, `CHECK (actual_cost >= 0)` ... |
| Approved budget cannot exceed allocated budget | `CHECK (approved_amount BETWEEN 0 AND allocated_amount)` |
| One current budget per patient / per case | UNIQUE on the generated column `budget.current_scope` |
| Only completed cases can be audited | `CHECK (audit_status = 'NOT_SUBMITTED' OR status = 'COMPLETED')` |
| One live specialist payment per case | UNIQUE on the generated column `specialist_payment.active_case_id` |
| A payment rule is a percentage or a fee, not both | `chk_rule_shape` |
| One lock per patient | `record_lock.patient_id` is the PRIMARY KEY |
| Valid email, duration 5 to 480 minutes, date of birth not after registration | CHECK constraints |

The generated-column trick: `current_scope` is `'patient:case'` while `effective_to IS NULL`
and NULL otherwise. UNIQUE ignores NULLs, so any number of closed budgets may exist but only
one current one.

## 6. Triggers and procedures

Triggers are used only for rules that must hold no matter which program writes to the database.

| Group | Triggers | Purpose |
|---|---|---|
| Identifiers | `trg_patient_bi`, `trg_case_bi`, `trg_tx_bi`, `trg_appointment_bi` | Give each new row its code (PAT-0001, DEN-001, INV-0001, APT-1001) |
| Scheduling | `trg_appointment_bi`, `trg_appointment_bu` | Refuse an overlapping PENDING or CONFIRMED appointment for the same specialist, room or patient |
| Template integrity | `trg_record_value_bi` | Field must belong to the case's specialty |
| Cost freeze | `trg_item_b*`, `trg_session_b*` | Estimates and actual costs cannot change once a case is completed or cancelled |
| Financial audit | `trg_item_a*`, `trg_session_a*`, `trg_budget_a*`, `trg_plan_au`, `trg_case_au`, `trg_tx_a*`, `trg_spay_a*` | Write who, when, old value, new value to `audit_log` |
| Ledger safety | `trg_tx_bu`, `trg_tx_bd` | A transaction can be voided, never edited or deleted |
| Audit safety | `trg_audit_bu`, `trg_audit_bd` | `audit_log` is append-only |

Overlap test used by the scheduling triggers: two slots overlap when
`A.start < B.end AND A.end > B.start`.

**Who is the user inside a trigger?** The application runs `SET @app_user_id = <id>` on its
connection after login. The procedure `sp_audit` reads that session variable.

**`sp_calculate_specialist_payment(case_id, user_id)`** locks the case row, refuses the case
unless it is COMPLETED and its audit is APPROVED, refuses a second live payment, then applies
the specialist's rule:

- PERCENTAGE: `approved_amount x rate / 100` (60% of 180 = 108)
- FIXED_PER_PROCEDURE: `fixed_fee x number of delivered sessions` (35 x 4 = 140)

It is a stored procedure so that business rule 7 holds for every client of the database.

## 7. Record locking

The requirement is that the lock is "managed reliably by the application or database, not only
by a visual interface check". Two mechanisms work together.

**Pessimistic lock (who may edit).** `record_lock` has one row per patient that is being edited.

1. *Open for editing* runs, in one transaction:
   `SELECT ... FROM patient WHERE patient_id = ? FOR UPDATE` (queues simultaneous requests),
   then reads the existing lock row, then either refuses (someone else holds a live lock),
   renews (it is mine), or inserts a new row with `expires_at = NOW() + timeout`.
2. Every write to the patient record first runs
   `SELECT ... FROM record_lock WHERE patient_id = ? AND locked_by = ? AND expires_at > NOW() FOR UPDATE`
   in the same transaction as the write. No row means no write. A user who bypasses the screen
   and posts directly to the server is refused the same way.
3. Each successful write pushes `expires_at` forward (a lease). A user who closes the laptop
   stops renewing, and the lock expires on its own after `lock_timeout_minutes`.
4. *Close record*, logout, session timeout and account deactivation delete the row.

Even with a bug in the application there could never be two locks: `patient_id` is the primary
key of `record_lock`.

**Optimistic check (no lost update).** `patient.row_version` is sent with the edit form and the
save is `UPDATE patient SET ..., row_version = row_version + 1 WHERE patient_id = ? AND
row_version = ?`. If the row changed since the form was loaded, zero rows match and the user is
told to reload. This covers the edge case where a lock expired, another user edited, and the
first user then presses Save on an old form.

**Read-only viewing while locked** is allowed (see README).

The connection uses isolation level READ COMMITTED so that each lock check sees the latest
committed state.

## 8. Money: budget, invoice, payment

The brief asks that these be distinct concepts.

- **Budget**: what the patient has allocated (`allocated_amount`) and what the center approved
  (`approved_amount`), for the patient overall or for one case. Budgets are versioned: a change
  closes the current row (`effective_to`) and inserts a new one.
- **Estimate**: sum of `treatment_plan_item.estimated_cost`.
- **Actual cost**: sum of `treatment_session.actual_cost`.
- **Invoice** and **payment**: rows in `financial_transaction`.
- **Outstanding** = invoiced - (payments - refunds). **Remaining budget** = budget - actual costs.

Appendix E of the brief, reproduced by John Smith in the sample data:

| | Estimated | Actual |
|---|---|---|
| Dentistry (DEN-001) | 200 | 180 |
| Podiatry (POD-001) | 140 | 120 |
| Total | 340 | 300 |

Budget 500, remaining 200, paid 250, outstanding 50. Specialist payments 108 and 72 (Appendix F).

Case life cycle: OPEN -> IN_TREATMENT -> COMPLETED (audit PENDING) -> audit APPROVED or
REJECTED. When actual differs from estimate the specialist must explain the difference before
completing. Approval fixes the eligible amount and issues the invoice. A rejected case can be
reopened and corrected; an approved one is final.

## 9. Security

- Passwords are stored as salted PBKDF2-SHA256 hashes.
- Every page checks a permission; the 24 permissions are assigned to roles in `role_permission`
  and can be changed on the Roles and permissions screen.
- Clinical content is limited to the responsible specialist (`services.case_access`).
- Attachments are stored outside the web folder under random names and served only through a
  route that checks access.
- All SQL uses parameters (`%s` placeholders), never string concatenation of user input.
- Every form carries a CSRF token.
- Failed logins and denied page requests are written to the audit log.

## 10. Questions you may be asked

**Why is there a separate `specialist` table instead of columns on `app_user`?**
Only some users are specialists. Columns such as license number and payment rule would be NULL
for everyone else, and cases need to reference "a specialist", not "any user".

**Why does `medical_case` store `specialty_id` if the specialist already has one?**
It is part of the composite foreign key that makes the database check that the two agree, and
it keeps the case's specialty fixed as the brief requires ("a case belongs to one specialty").

**Why views instead of total columns?** See section 3: totals that are computed cannot go stale.

**Why are triggers used for the audit instead of application code?** A trigger fires for every
change, including one made with a SQL client. The requirement is that financial changes "must
be traceable".

**What happens if two receptionists book the same slot at the same moment?** The application
locks the patient, specialist and room rows (`FOR UPDATE`) before inserting, so the second
booking waits, then the trigger sees the first and refuses.

**What is stored when a transaction is voided?** The row stays with status VOID, who voided it,
when and why. The views ignore void rows.
