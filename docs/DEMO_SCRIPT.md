# 10-Step Demo Walkthrough (Fall 2026 Brief)

This script follows **Section 8 (Example End-to-End Scenario)** and **Appendices A–I** step by step. The exact same checklist is also built into the web app under **Demo Steps** (`/demo`).

## Setup before presenting
1. `python3 setup_db.py` (loads `database/schema.sql`, `database/seed.sql`, and demo attachments)
2. `python3 app.py` → open **http://127.0.0.1:5050**
3. Open **Window A** (normal browser) and **Window B** (Incognito/Private window) so two users can be signed in simultaneously.
4. On the sign-in screen, click **Use Account** next to any demo account (password `demo1234` is pre-filled).

## Live Walkthrough

1. **Dashboard & Patient Registration (`reception`, Window A — Section 4.1, Appendix A & H):**
   - Show the **Dashboard** indicators (*Registered Patients*, *Upcoming Appointments*, *Active Cases*, *Outstanding Balance*) and **Budget Alert** for Mary Jones.
   - Go to **Patients** → register a new patient (or inspect **John Smith**, who already has the exact Appendix E figures).
2. **Book Appointments & Trigger Conflict (`reception`, Window A — Section 4.3, Appendix B):**
   - Go to **Appointments** → schedule a Dentistry visit with **Dr. Brown** and a Podiatry visit with **Dr. Wilson**.
   - Try booking **Dr. Brown** again at an overlapping time → MySQL trigger `trg_no_double_booking` rejects the insert and displays a red error banner.
3. **Send Appointment Reminders (`reception`, Window A — Section 4.3):**
   - Click **Send Pending Reminders** → status switches from `PENDING` to `SENT` and mock reminder files are saved into `outbox/`.
4. **Lock Patient & Open Dental Case (`brown`, Window A — Section 4.2, Appendix C):**
   - Sign in as `brown` → open the patient → click **Open for Editing** (acquires 15-minute lock in `record_locks`).
   - Open a **Dentistry** case → fill the Dental form (affected teeth, treatment type, observations) → upload `database/sample_files/for_demo/sample_xray.png` → add treatment plan estimate (€200). Leave the lock active.
5. **Concurrent Editing Lock (`wilson`, Window B — Section 4.6, Appendix G):**
   - Sign in as `wilson` → open the same patient → yellow lock banner explains *"This patient's record is currently being edited by Dr. Michael Brown"* (read-only allowed, edit/new-case forms hidden).
   - Click **Request Access** → refresh Window A so Dr. Brown sees `Waiting user: Dr. Sarah Wilson`.
6. **Release Lock, Podiatry Case & Clinical Privacy (`brown` → `wilson` — Sections 4.2 & 5, Appendix D):**
   - Window A: Dr. Brown clicks **Release Editing Lock**.
   - Window B: Dr. Wilson clicks **Open for Editing** → opens a separate **Podiatry** case → fills Podiatry-specific fields (affected foot area, gait, skin, nail, mobility) → uploads `database/sample_files/for_demo/sample_foot_photo.png` → adds estimate (€140).
   - Point out that Dr. Brown's dental case appears as **Private** on the patient page (cannot be opened by Dr. Wilson).
7. **Budget Monitoring, Overrun Warning & Plan Approval (`reception`, Window A — Section 4.4, Appendix E):**
   - Open the patient → set budget to **€300** → red **Budget Warning** appears because total estimates (€340) exceed €300.
   - Update budget to **€500** → warning clears. Open each case (note clinical notes are hidden from reception!) and click **Approve** on the treatment plan.
8. **Actual Costs, Variance & Cost Freeze Trigger (`brown` / `wilson` — Section 4.4):**
   - Record delivered sessions (actual costs: e.g. €180 dental, €120 podiatry) → enter a **Variance Explanation** (-€20) → click **Mark Case Completed & Submit for Audit**.
   - *(Optional proof)* Try recording one more session on the completed case → MySQL trigger `trg_lock_completed_case` blocks it!
9. **Cost Audit, Invoice, Patient Payment & Specialist Remuneration (`finance`, Window A — Section 4.5, Appendix F):**
   - Sign in as `finance` → open the completed case waiting in the audit queue (e.g. Mary Jones's Physiotherapy case #3 or your new cases) → click **Approve Audit & Issue Invoice** (fires `trg_log_cost_audit` automatically).
   - Record a patient payment (Card/Cash/Transfer).
   - Go to **Finance & Audits** → click **Calculate Payment** (60% for Dentistry/Podiatry, fixed €35/session for Physiotherapy) → enter a transfer reference and click **Mark Paid**.
10. **Reports, Configurable Payment Rules & Audit Trail (`finance`, Window A — Sections 4.4 & 4.5):**
    - Open **John Smith** to show the exact Appendix E summary (Budget €500, Estimated €340, Actual €300, Remaining €200, Paid €250, Outstanding €50).
    - On **Finance & Audits**, demonstrate editing a specialist's **Payment Rule**, filtering the **Period Financial Report**, and reviewing the **Audit Trail**.
