# 10-Step Demo Walkthrough (Fall 2026 Brief)

Follows **Section 8 (Example End-to-End Scenario)** and **Appendices A–I** in one browser tab using **Switch User**.

## Setup before presenting
1. `.venv/bin/python setup_db.py` (resets MySQL with `database/schema.sql`, `database/seed.sql`, and demo images)
2. `.venv/bin/python app.py` → open **http://127.0.0.1:5050**
3. On the login page, click **Use** next to any demo account (password `demo1234` is pre-filled).

## Live Walkthrough

1. **Dashboard & Patient Registration (`reception`):**
   - Show the **Dashboard** overview and Mary Jones's red **Budget Alert**.
   - Click **Patients** → register a new patient (e.g. *Alex Carter*).
2. **Book Appointments & Double-Booking Trigger (`reception`):**
   - Click **Appointments** → book **Dr. Michael Brown** (Dentistry) and **Dr. Sarah Wilson** (Podiatry).
   - Try booking **Dr. Brown** again at an overlapping time → blocked by `trg_no_double_booking`.
3. **Send Reminders (`reception`):**
   - Click **Send Pending Reminders** → status flips from `PENDING` to `SENT` and mock files are saved to `outbox/`.
4. **Lock Patient & Dental Case (`brown`):**
   - Click **Log out** → click **Use** for `brown` → open the patient → click **Open for Editing**.
   - Open a **Dentistry** case → fill dental fields → upload `database/sample_files/for_demo/sample_xray.png` → add €200 estimate. Leave the lock active.
5. **Concurrent Editing Lock (`wilson` → `brown`):**
   - Click **Switch User** (not Log out) → click **Use** for `wilson` → open the same patient → yellow banner shows *Locked by Dr. Michael Brown* (read-only allowed; edit forms hidden) → click **Request Access**.
   - Click **Switch User** back to `brown` → refresh patient page to show `Waiting user: Dr. Sarah Wilson`.
6. **Release Lock, Podiatry Case & Clinical Privacy (`brown` → `wilson`):**
   - As `brown`, click **Release Lock**, then **Log out** and sign in as `wilson`.
   - Open the patient → note Dr. Brown's dental case shows as *Private*.
   - Click **Open for Editing** → open a **Podiatry** case → fill podiatry fields → upload `database/sample_files/for_demo/sample_foot_photo.png` → add €140 estimate → click **Release Lock**.
7. **Budget Monitoring, Overrun Warning & Plan Approval (`reception`):**
   - Sign in as `reception` → open patient → save budget **€300** (red **Budget Warning** appears because estimates are €340) → update to **€500** (warning clears).
   - Open each case (clinical notes hidden from reception) and click **Approve** on each treatment plan.
8. **Actual Costs, Variance & Cost-Freeze Trigger (`brown` & `wilson`):**
   - Each specialist locks the patient, records delivered sessions (€180 dental, €120 podiatry), adds a variance note, and clicks **Mark Case Completed**.
   - *(Optional proof)* Try recording another session on the completed case → blocked by `trg_lock_completed_session`.
9. **Cost Audit, Invoices, Payments & Specialist Pay (`finance`):**
   - Sign in as `finance` → open completed cases → click **Approve Audit & Issue Invoice** (`trg_log_cost_audit` auto-logs) → record patient payments (€180 `CARD`, €70 `CASH`).
   - Click **Finance** → click **Calculate** for each approved case (€108 Dr. Brown, €72 Dr. Wilson, or €70 Dr. Garcia fixed fee) → enter a reference and click **Mark Paid**.
10. **Reports, Payment Rules & Audit Trail (`finance`):**
    - Show the consolidated patient summary (Budget €500, Est. €340, Actual €300, Remaining €200, Paid €250, Due €50).
    - On **Finance**, show **Payment Rules**, **Period Financial Report**, and **Audit Trail**.
