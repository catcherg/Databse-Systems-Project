-- =====================================================================
--  DEMO SCRIPT FOR ALL 10 MYSQL TRIGGERS
-- =====================================================================
--  Run schema.sql and seed.sql first.
--  Then highlight and execute each trigger block one by one in MySQL
--  Workbench (or run each statement in the MySQL CLI).
-- =====================================================================

USE medical_center;

-- Check all 10 triggers exist in the database:
SHOW TRIGGERS;

-- =====================================================================
--  PART A: 6 BLOCKING TRIGGERS (each one intentionally raises an error)
-- =====================================================================

-- TRIGGER 1 (trg_no_double_booking):
-- Dr. Brown (specialist 1) already has 09:00-09:45 on 2026-12-09.
-- Expected error: "Scheduling conflict: time slot already booked."
INSERT INTO appointments (patient_id, specialist_id, room, appointment_date, start_time, duration_minutes, end_time, status)
VALUES (2, 1, 'Dental Room 2', '2026-12-09', '09:15:00', 30, '09:45:00', 'CONFIRMED');

-- TRIGGER 2 (trg_no_double_booking_update):
-- Rescheduling appointment #2 into Dental Room 1 at 09:15 conflicts with appointment #1.
-- Expected error: "Scheduling conflict: time slot already booked."
UPDATE appointments
SET room = 'Dental Room 1', start_time = '09:15:00', end_time = '10:00:00'
WHERE appointment_id = 2;

-- TRIGGER 3 (trg_lock_completed_session):
-- Case #1 is already COMPLETED.
-- Expected error: "Cannot add treatment sessions to a completed or cancelled case."
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost)
VALUES (1, 1, '2026-12-09', 'Extra visit', 50.00);

-- TRIGGER 4 (trg_lock_completed_plan):
-- Case #1 is already COMPLETED.
-- Expected error: "Cannot add treatment plan items to a completed or cancelled case."
INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost)
VALUES (1, 'Extra crown', 1, 200.00);

-- TRIGGER 5 (trg_only_pay_approved_case):
-- Case #4 is still IN_TREATMENT (not COMPLETED and APPROVED).
-- Expected error: "Specialist payment requires a COMPLETED and APPROVED case."
INSERT INTO specialist_payments (specialist_id, case_id, calculation_basis, rate_used, eligible_amount, sessions_count, amount, calculation_date)
VALUES (1, 4, 'PERCENTAGE', 60.00, 300.00, 0, 180.00, '2026-12-09');

-- TRIGGER 10 (trg_protect_audit_log):
-- Trying to delete any row from audit_log is blocked.
-- Expected error: "Audit log is append-only and cannot be deleted."
DELETE FROM audit_log LIMIT 1;


-- =====================================================================
--  PART B: 4 AUTO-AUDIT TRIGGERS (each one automatically logs a row)
-- =====================================================================

-- TRIGGER 7 (trg_log_estimate_change): Adding an estimate on open Case #4 logs an ESTIMATE row
INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost)
VALUES (4, 'Follow-up X-ray', 1, 40.00);

-- TRIGGER 8 (trg_log_actual_cost): Recording a session on open Case #4 logs an ACTUAL_COST row
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost)
VALUES (4, 1, '2026-12-09', 'Tooth preparation', 95.00);

-- TRIGGER 9 (trg_log_budget_change): Inserting a new budget for patient #2 logs a BUDGET row
INSERT INTO budgets (patient_id, allocated_amount, approved_amount, status, effective_from, approved_by, notes)
VALUES (2, 450.00, 450.00, 'APPROVED', '2026-12-09', 3, 'Increased budget for crown');

-- TRIGGER 6 (trg_log_cost_audit): Approving Case #3 logs an AUDIT_APPROVED row
UPDATE medical_cases
SET audit_status = 'APPROVED', approved_amount = 90.00, audited_by = 3, audited_at = NOW()
WHERE case_id = 3;

-- View the newest rows written automatically by Triggers 6, 7, 8, and 9:
SELECT audit_id, user_id, entity, record_id, action, old_value, new_value, created_at
FROM audit_log
ORDER BY audit_id DESC
LIMIT 10;
