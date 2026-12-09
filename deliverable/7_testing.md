# 7. Test Cases and Evidence of Testing

Tests are implemented in `7_test_app.py` (also at the repository root as `test_app.py`) and run live against the MySQL `medical_center` database and Flask web app using:

```bash
.venv/bin/python test_app.py
```

## Test Case Summary (14 / 14 Passing)

| # | Area | Test Case | Expected Result | Result |
|---|---|---|---|---|
| 01 | Access Control | Open `/patients` while logged out | Redirected (`302`) to `/login` | **PASS** |
| 02 | Clinical Privacy | Dr. Wilson opens Dr. Brown's dental case, X-ray, or `/finance` | Denied (`403 Forbidden`) | **PASS** |
| 03 | Role Separation | Reception opens Case #1 and attempts to audit costs | Sees costs only (no clinical notes); audit POST returns `403` | **PASS** |
| 04 | Financial Summary | Read John Smith in `v_patient_summary` (Appendix E) | Budget €500, Est. €340, Actual €300, Remaining €200, Invoiced €300, Paid €250, Due €50 | **PASS** |
| 05 | Specialist Pay (`%`) | Check seeded percentage specialist payments (Appendix F) | 60% of €180 = €108 (Dr. Brown); 60% of €120 = €72 (Dr. Wilson) | **PASS** |
| 06 | Specialist Pay (`FIXED`) | Finance approves Case #3 and calculates Dr. Garcia's pay | 2 sessions × €35 = €70.00 (`FIXED`) | **PASS** |
| 07 | Budget Overrun Alert | Open Mary Jones (`patient_id = 2`) | Displays red **Budget Warning** (€390 estimates > €200 budget) | **PASS** |
| 08 | Concurrent Lock | Dr. Brown locks patient #1; Dr. Wilson views, requests access, tries to edit; Dr. Brown releases; Dr. Wilson acquires | Dr. Wilson blocked from editing while locked, shown as waiting user, gains lock after release | **PASS** |
| 09 | Scheduling Trigger | Insert overlapping appointment for Dr. Brown | Blocked by `trg_no_double_booking` (MySQL error `1644`) | **PASS** |
| 10 | Cost Freeze Trigger | Insert session into completed Case #1 | Blocked by `trg_lock_completed_session` (`1644`) | **PASS** |
| 11 | Plan Freeze Trigger | Insert plan estimate into completed Case #1 | Blocked by `trg_lock_completed_plan` (`1644`) | **PASS** |
| 12 | Payment Eligibility Trigger | Insert specialist payment for unfinished Case #4 | Blocked by `trg_only_pay_approved_case` (`1644`) | **PASS** |
| 13 | Audit Immutability Trigger | Run `DELETE FROM audit_log LIMIT 1` | Blocked by `trg_protect_audit_log` (`1644`) | **PASS** |
| 14 | Auto-Audit Trigger | Check `audit_log` after Finance approves Case #3 | `AUDIT_APPROVED` row created automatically by `trg_log_cost_audit` | **PASS** |

## Actual Terminal Output (Evidence)

```text
Loaded schema.sql (32 statements) and seed.sql (19 statements).
Start the app with:  python3 app.py
PASS [01] Unauthenticated user is redirected to login
PASS [02] Specialist cannot view another specialist's case, image, or Finance
PASS [03] Reception sees case costs without private clinical notes and cannot audit
PASS [04] John Smith Appendix E totals: budget 500, actual 300, remaining 200, paid 250, due 50
PASS [05] Percentage specialist payments (Appendix F): 60% of 180=108, 60% of 120=72
PASS [06] Fixed-fee specialist payment: Dr. Garcia 2 sessions x 35 = 70.00
PASS [07] Budget overrun warning shown when estimates exceed approved budget
PASS [08] Concurrent patient lock blocks 2nd user, tracks waiting user, and transfers on release
PASS [09] Trigger trg_no_double_booking blocks overlapping appointment
PASS [10] Trigger trg_lock_completed_session blocks adding costs to completed case
PASS [11] Trigger trg_lock_completed_plan blocks adding estimates to completed case
PASS [12] Trigger trg_only_pay_approved_case blocks paying specialist on unfinished case
PASS [13] Trigger trg_protect_audit_log keeps audit_log append-only
PASS [14] Trigger trg_log_cost_audit automatically recorded Case #3 approval in audit_log
Loaded schema.sql (32 statements) and seed.sql (19 statements).
Start the app with:  python3 app.py

ALL 14 TESTS PASSED!
```
