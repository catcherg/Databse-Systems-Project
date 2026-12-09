# In-Class Demo Script (Simplified Web App)

Open two browser windows (**Window A** normal, **Window B** private/incognito) at **<http://127.0.0.1:5050>**.
All demo accounts use password **`demo1234`** (click any account card on the sign-in screen to fill it in).

1. **Register a shared patient (`reception`, Window A):** Go to **Patients** → register a new patient (or inspect **John Smith**, who already has the brief's Appendix E numbers).
2. **Schedule appointments & test double-booking trigger (`reception`, Window A):** Go to **Appointments** → book Dr. Brown and Dr. Wilson → try booking Dr. Brown at an overlapping time → MySQL trigger `trg_no_double_booking` rejects it.
3. **Send reminders (`reception`, Window A):** Click **Send Pending Reminders** → status updates to `SENT` and mock files are saved in `outbox/`.
4. **Open patient lock & Dental case (`brown`, Window A):** Open the patient → click **Open for Editing** → open a **Dentistry** case → fill the Dental form (affected teeth, observations) → add estimated plan item → upload `database/sample_files/for_demo/sample_xray.png`. Leave the lock active.
5. **Test concurrent editing lock (`wilson`, Window B):** Sign in as `wilson` → open the same patient → yellow lock banner shows *"Locked for editing by Dr. Michael Brown"* (read-only allowed, no edit/new-case controls) → click **Request Access** → refresh Window A to show Dr. Brown that Dr. Wilson is waiting.
6. **Release lock & Podiatry case (`brown` → `wilson`):** Dr. Brown clicks **Release Editing Lock**. Dr. Wilson clicks **Open for Editing** → opens a separate **Podiatry** case with Podiatry-specific fields (foot area, gait, skin, nail, mobility) → note that Dr. Brown's dental case is marked private and inaccessible to Dr. Wilson.
7. **Monitor budget & approve plan (`reception`, Window A):** Open the patient → set/approve a patient budget (budget warning appears if estimates exceed it) → open the case and approve the treatment plan.
8. **Record actual costs & complete case (`brown` / `wilson`):** Record delivered session(s) with actual cost → enter variance explanation → click **Mark Case Completed & Submit for Audit**. *(Trying to add another session afterward is blocked by `trg_lock_completed_case`.)*
9. **Audit costs, record payment & calculate specialist pay (`finance`, Window A):** Go to **Finance & Audits** → open the pending case (e.g. Mary Jones's Physiotherapy case #3) → click **Approve & Issue Invoice** (automatically logged in `audit_log` by `trg_log_cost_audit`) → record a patient payment → back on **Finance & Audits**, click **Calculate Payment** (60% for Dentistry/Podiatry, €35/session for Physiotherapy) → click **Mark Paid**.
10. **Reports & Audit Trail (`finance`, Window A):** Filter the **Period Financial Report** by date range and review the live **Audit Trail** at the bottom of **Finance & Audits**.
