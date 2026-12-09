-- =====================================================================
--  MEDICAL CENTER MANAGEMENT SYSTEM - 10-STEP MYSQL DEMO WALKTHROUGH
-- =====================================================================
--  Run schema.sql and seed.sql first so the database starts clean.
--  Then highlight and execute each step (or statement) individually
--  in MySQL Workbench to demonstrate every requirement & trigger.
-- =====================================================================

USE medical_center;


-- =====================================================================
--  STEP 1: REGISTER A SHARED PATIENT (Section 4.1, Appendix A)
--  Shows: Centralized patient registration with a unique patient_id
--         shared across all specialties.
-- =====================================================================

INSERT INTO patients (patient_id, first_name, last_name, date_of_birth, phone, email, address, emergency_contact, allergies, medical_notes, registration_date)
VALUES (3, 'Alex', 'Carter', '1990-04-12', '+34 600 000 099', 'alex@example.com', 'Madrid, Spain', 'Sam Carter', 'None', 'New demo patient', '2026-12-09');

SELECT patient_id, first_name, last_name, date_of_birth, phone, email, registration_date
FROM patients;


-- =====================================================================
--  STEP 2: BOOK APPOINTMENTS & TEST CONFLICT TRIGGERS (Section 4.3, App B)
--  Shows: Scheduling across Dentistry and Podiatry + Triggers 1 & 2
--         preventing double-booking of specialist, room, or patient.
-- =====================================================================

-- Book Dentistry (Dr. Brown) and Podiatry (Dr. Wilson) for Alex Carter
INSERT INTO appointments (appointment_id, patient_id, specialist_id, room, appointment_date, start_time, duration_minutes, end_time, appointment_type, status, reminder_method, reminder_hours_before)
VALUES
(4, 3, 1, 'Dental Room 1', '2026-12-12', '09:00:00', 45, '09:45:00', 'Initial consultation', 'CONFIRMED', 'EMAIL', 24),
(5, 3, 2, 'Podiatry Room', '2026-12-12', '10:30:00', 45, '11:15:00', 'Initial consultation', 'CONFIRMED', 'SMS',   24);

-- View appointments for 2026-12-12
SELECT a.appointment_id, a.appointment_date, a.start_time, a.end_time,
       CONCAT(p.first_name, ' ', p.last_name) AS patient,
       u.full_name AS specialist, sp.department_name, a.room, a.status
FROM appointments a
JOIN patients p     ON p.patient_id    = a.patient_id
JOIN specialists s  ON s.specialist_id = a.specialist_id
JOIN users u        ON u.user_id       = s.user_id
JOIN specialties sp ON sp.specialty_id = s.specialty_id
WHERE a.appointment_date = '2026-12-12'
ORDER BY a.start_time;

-- [DEMO TRIGGER 1 - trg_no_double_booking] Highlight & run alone -> EXPECTED ERROR!
INSERT INTO appointments (patient_id, specialist_id, room, appointment_date, start_time, duration_minutes, end_time, status)
VALUES (2, 1, 'Dental Room 2', '2026-12-12', '09:15:00', 30, '09:45:00', 'CONFIRMED');

-- [DEMO TRIGGER 2 - trg_no_double_booking_update] Highlight & run alone -> EXPECTED ERROR!
UPDATE appointments
SET room = 'Dental Room 1', start_time = '09:15:00', end_time = '10:00:00'
WHERE appointment_id = 5;


-- =====================================================================
--  STEP 3: SEND APPOINTMENT REMINDERS (Section 4.3)
--  Shows: Finding pending reminders, sending them, and recording status.
-- =====================================================================

-- Check appointments with PENDING reminders
SELECT appointment_id, patient_id, appointment_date, start_time, reminder_method, reminder_status
FROM appointments
WHERE reminder_status = 'PENDING' AND status IN ('PENDING', 'CONFIRMED');

-- Mark reminders for Alex Carter's appointments as SENT
UPDATE appointments
SET reminder_status = 'SENT', reminder_sent_at = NOW()
WHERE appointment_id IN (4, 5);

SELECT appointment_id, reminder_method, reminder_status, reminder_sent_at
FROM appointments
WHERE appointment_id IN (4, 5);


-- =====================================================================
--  STEP 4: LOCK PATIENT & CREATE DENTAL CASE (Section 4.2 & 4.6, App C)
--  Shows: Dr. Brown locks Alex Carter, opens a Dentistry case, fills the
--         dental-specific record, attaches an X-ray, and proposes €200 plan.
--         (Trigger 7 auto-logs the estimate into audit_log!)
-- =====================================================================

-- Dr. Brown (user_id = 4) acquires the editing lock for patient #3
INSERT INTO record_locks (patient_id, locked_by, expires_at)
VALUES (3, 4, NOW() + INTERVAL 15 MINUTE);

-- Create Dentistry case #5
INSERT INTO medical_cases (case_id, patient_id, specialty_id, specialist_id, title, diagnosis, status, opened_date)
VALUES (5, 3, 1, 1, 'Upper molar cavities', 'Dental caries', 'IN_TREATMENT', '2026-12-09');

-- Dental-specific clinical record
INSERT INTO dental_records (case_id, visit_date, affected_teeth, treatment_type, observations, doctors_notes)
VALUES (5, '2026-12-09', '16, 17', 'Dental restoration', 'Two cavities detected.', 'Two restorations proposed.');

-- Attach X-ray image
INSERT INTO attachments (case_id, file_name, file_path, file_type, description, uploaded_by)
VALUES (5, 'alex_xray.png', 'uploads/xray_teeth.png', 'XRAY', 'Upper right bitewing X-ray', 4);

-- Propose treatment plan (€200 estimated) -> fires Trigger 7 (trg_log_estimate_change)
INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost, approval_status)
VALUES (5, 'Exam, X-ray, restorations, follow-up', 2, 200.00, 'PENDING');


-- =====================================================================
--  STEP 5: CONCURRENT EDITING LOCK DEMO (Section 4.6, Appendix G)
--  Shows: Database PRIMARY KEY blocks Dr. Wilson from locking patient #3
--         while Dr. Brown holds the lock, and logs her as waiting.
-- =====================================================================

-- [DEMO LOCK CONFLICT] Highlight & run alone -> EXPECTED ERROR (Duplicate PRIMARY KEY)!
INSERT INTO record_locks (patient_id, locked_by, expires_at)
VALUES (3, 5, NOW() + INTERVAL 15 MINUTE);

-- Dr. Wilson (user_id = 5) requests access while waiting
UPDATE record_locks
SET waiting_user_id = 5
WHERE patient_id = 3;

-- Show active lock status (who holds it, expiry, who is waiting)
SELECT l.patient_id, u.full_name AS locked_by, l.lock_start, l.expires_at, w.full_name AS waiting_user
FROM record_locks l
JOIN users u      ON u.user_id = l.locked_by
LEFT JOIN users w ON w.user_id = l.waiting_user_id
WHERE l.patient_id = 3;


-- =====================================================================
--  STEP 6: RELEASE LOCK & CREATE PODIATRY CASE (Section 4.2, Appendix D)
--  Shows: Dr. Brown releases the lock; Dr. Wilson acquires it and opens
--         a separate Podiatry case with podiatry-specific fields & €140 plan.
-- =====================================================================

-- Dr. Brown releases the lock; Dr. Wilson acquires it
DELETE FROM record_locks WHERE patient_id = 3 AND locked_by = 4;

INSERT INTO record_locks (patient_id, locked_by, expires_at)
VALUES (3, 5, NOW() + INTERVAL 15 MINUTE);

-- Create separate Podiatry case #6 for the same patient
INSERT INTO medical_cases (case_id, patient_id, specialty_id, specialist_id, title, diagnosis, status, opened_date)
VALUES (6, 3, 2, 2, 'Right heel pain', 'Plantar fasciitis', 'IN_TREATMENT', '2026-12-09');

-- Podiatry-specific clinical record
INSERT INTO podiatry_records (case_id, visit_date, affected_area, treatment_type, gait_notes, skin_condition, nail_condition, mobility, observations, doctors_notes)
VALUES (6, '2026-12-09', 'Right heel', 'Physical therapy', 'Shortened right stride', 'Normal', 'Normal', 'Painful', 'Heel pain while walking.', 'Three sessions proposed.');

-- Attach foot photo & propose €140 treatment plan
INSERT INTO attachments (case_id, file_name, file_path, file_type, description, uploaded_by)
VALUES (6, 'alex_foot.png', 'uploads/foot_photo.png', 'PHOTO', 'Right heel assessment', 5);

INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost, approval_status)
VALUES (6, 'Assessment, foot therapy, follow-up', 3, 140.00, 'PENDING');

-- Dr. Wilson releases the lock
DELETE FROM record_locks WHERE patient_id = 3 AND locked_by = 5;

-- Confirm patient #3 has two separate specialty cases
SELECT c.case_id, sp.specialty_name, u.full_name AS specialist, c.title, c.status
FROM medical_cases c
JOIN specialties sp ON sp.specialty_id = c.specialty_id
JOIN specialists s  ON s.specialist_id = c.specialist_id
JOIN users u        ON u.user_id       = s.user_id
WHERE c.patient_id = 3;


-- =====================================================================
--  STEP 7: MONITOR BUDGETS & OVERRUN WARNING (Section 4.4, Appendix E)
--  Shows: Recording a €300 budget triggers a budget alert (estimates = €340),
--         then updating to €500 clears it and plans are approved.
--         (Trigger 9 auto-logs budgets into audit_log!)
-- =====================================================================

-- Set initial budget to €300 -> fires Trigger 9 (trg_log_budget_change)
INSERT INTO budgets (patient_id, allocated_amount, approved_amount, status, effective_from, approved_by, notes)
VALUES (3, 300.00, 300.00, 'APPROVED', '2026-12-09', 3, 'Initial budget');

-- Budget overrun alert query (Alex Carter appears because €340 > €300!)
SELECT patient_id, patient_name, budget, total_estimated, total_actual
FROM v_patient_summary
WHERE budget > 0 AND (total_estimated > budget OR total_actual > budget);

-- Close old budget, approve €500 budget, and approve both treatment plans
UPDATE budgets SET effective_to = '2026-12-09' WHERE patient_id = 3 AND effective_to IS NULL;

INSERT INTO budgets (patient_id, allocated_amount, approved_amount, status, effective_from, approved_by, notes)
VALUES (3, 500.00, 500.00, 'APPROVED', '2026-12-09', 3, 'Increased budget to cover both cases');

UPDATE treatment_plans SET approval_status = 'APPROVED', approved_by = 3 WHERE case_id IN (5, 6);


-- =====================================================================
--  STEP 8: ACTUAL COSTS, COMPLETE CASES & COST-FREEZE TRIGGERS (Sec 4.4)
--  Shows: Recording actual costs separately from estimates (Trigger 8),
--         explaining -€20 variances, completing cases, and Triggers 3 & 4.
-- =====================================================================

-- Record actual delivered sessions -> fires Trigger 8 (trg_log_actual_cost)
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost, progress_notes)
VALUES
(5, 1, '2026-12-09', 'Composite restorations, teeth 16-17', 180.00, 'Completed with less material.'),
(6, 2, '2026-12-09', 'Plantar therapy sessions',            120.00, 'Symptoms resolved.');

-- Mark both cases COMPLETED and submit for Finance audit
UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-12-09', audit_status = 'PENDING',
    variance_explanation = 'Less material needed (-20).'
WHERE case_id = 5;

UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-12-09', audit_status = 'PENDING',
    variance_explanation = 'Follow-up discounted (-20).'
WHERE case_id = 6;

-- [DEMO TRIGGER 3 - trg_lock_completed_session] Highlight & run alone -> EXPECTED ERROR!
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost)
VALUES (5, 1, '2026-12-09', 'Extra visit', 50.00);

-- [DEMO TRIGGER 4 - trg_lock_completed_plan] Highlight & run alone -> EXPECTED ERROR!
INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost)
VALUES (5, 'Extra crown', 1, 200.00);


-- =====================================================================
--  STEP 9: AUDIT COSTS, INVOICES, PAYMENTS & SPECIALIST PAY (Sec 4.5, App F)
--  Shows: Finance audits completed cases (Trigger 6 auto-logs), issues
--         invoices, records patient payments, tests Trigger 5 on an open
--         case, and calculates specialist payments (60% -> €108 and €72).
-- =====================================================================

-- View completed cases waiting in the audit queue
SELECT case_id, patient_name, specialty_name, estimated_cost, actual_cost,
       actual_cost - estimated_cost AS difference
FROM v_case_summary
WHERE status = 'COMPLETED' AND audit_status = 'PENDING';

-- Approve both cases -> fires Trigger 6 (trg_log_cost_audit) automatically!
UPDATE medical_cases
SET audit_status = 'APPROVED', approved_amount = 180.00, audited_by = 3,
    audited_at = NOW(), audit_notes = 'Dental costs verified.'
WHERE case_id = 5;

UPDATE medical_cases
SET audit_status = 'APPROVED', approved_amount = 120.00, audited_by = 3,
    audited_at = NOW(), audit_notes = 'Podiatry costs verified.'
WHERE case_id = 6;

-- Issue distinct INVOICE and PAYMENT rows (€300 invoiced, €250 paid -> €50 outstanding)
INSERT INTO financial_transactions (case_id, reference_code, transaction_type, amount, transaction_date, payment_method, recorded_by)
VALUES
(5, 'INV-DEMO-1', 'INVOICE', 180.00, '2026-12-09', NULL,   3),
(6, 'INV-DEMO-2', 'INVOICE', 120.00, '2026-12-09', NULL,   3),
(5, 'PAY-DEMO-1', 'PAYMENT', 180.00, '2026-12-09', 'CARD', 3),
(6, 'PAY-DEMO-2', 'PAYMENT',  70.00, '2026-12-09', 'CASH', 3);

-- [DEMO TRIGGER 5 - trg_only_pay_approved_case] Highlight & run alone -> EXPECTED ERROR (Case 4 is unfinished)!
INSERT INTO specialist_payments (specialist_id, case_id, calculation_basis, rate_used, eligible_amount, sessions_count, amount, calculation_date)
VALUES (1, 4, 'PERCENTAGE', 60.00, 300.00, 0, 180.00, '2026-12-09');

-- Calculate & save specialist payments for completed + approved cases #5 and #6 (60% -> €108 and €72)
INSERT INTO specialist_payments (specialist_id, case_id, calculation_basis, rate_used, eligible_amount, sessions_count, amount, calculation_date)
SELECT c.specialist_id, c.case_id, s.payment_type, s.payment_rate, c.approved_amount,
       COUNT(ts.session_id),
       CASE WHEN s.payment_type = 'PERCENTAGE'
            THEN ROUND(c.approved_amount * s.payment_rate / 100, 2)
            ELSE ROUND(COUNT(ts.session_id) * s.payment_rate, 2) END,
       '2026-12-09'
FROM medical_cases c
JOIN specialists s ON s.specialist_id = c.specialist_id
LEFT JOIN treatment_sessions ts ON ts.case_id = c.case_id
WHERE c.case_id IN (5, 6) AND c.status = 'COMPLETED' AND c.audit_status = 'APPROVED'
GROUP BY c.specialist_id, c.case_id, s.payment_type, s.payment_rate, c.approved_amount;

-- View calculated specialist payments
SELECT sp.payment_id, u.full_name AS specialist, sp.case_id, sp.eligible_amount, sp.rate_used, sp.amount, sp.status
FROM specialist_payments sp
JOIN specialists s ON s.specialist_id = sp.specialist_id
JOIN users u       ON u.user_id       = s.user_id
WHERE sp.case_id IN (5, 6);


-- =====================================================================
--  STEP 10: REPORTS, AUDIT TRAIL & APPEND-ONLY TRIGGER (Sec 4.4 & 4.5)
--  Shows: Consolidated patient summary (Appendix E), period financial
--         report, automatic audit trail, and Trigger 10 blocking deletes.
-- =====================================================================

-- 10a. Consolidated patient financial summary (Alex Carter: Budget 500, Actual 300, Remaining 200, Paid 250, Due 50)
SELECT patient_id, patient_name, budget, total_estimated, total_actual,
       budget - total_actual       AS remaining_budget,
       total_invoiced, total_paid,
       total_invoiced - total_paid AS outstanding_balance
FROM v_patient_summary;

-- 10b. Period-based financial report
SELECT transaction_type, COUNT(*) AS tx_count, SUM(amount) AS total_amount
FROM financial_transactions
WHERE status = 'POSTED' AND transaction_date BETWEEN '2026-11-01' AND '2026-12-31'
GROUP BY transaction_type;

-- 10c. Audit trail (populated automatically by Triggers 6, 7, 8, and 9!)
SELECT audit_id, user_id, entity, record_id, action, old_value, new_value, created_at
FROM audit_log
ORDER BY audit_id DESC
LIMIT 15;

-- [DEMO TRIGGER 10 - trg_protect_audit_log] Highlight & run alone -> EXPECTED ERROR!
DELETE FROM audit_log LIMIT 1;
