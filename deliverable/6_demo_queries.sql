-- 10-step MySQL demo walkthrough (run schema.sql and seed.sql first, then highlight and run each step or trigger test one at a time)

USE medical_center;

-- Step 1: Register a shared patient (Section 4.1, Appendix A)
-- Inserts a new patient with a unique patient_id that all specialties will share, then displays all registered patients.
INSERT INTO patients (patient_id, first_name, last_name, date_of_birth, phone, email, address, emergency_contact, allergies, medical_notes, registration_date)
VALUES (3, 'Alex', 'Carter', '1990-04-12', '+34 600 000 099', 'alex@example.com', 'Madrid, Spain', 'Sam Carter', 'None', 'New demo patient', '2026-12-09');

SELECT patient_id, first_name, last_name, date_of_birth, phone, email, registration_date
FROM patients;

-- Step 2: Schedule appointments across specialties and test double-booking triggers (Section 4.3, Appendix B)
-- Books a Dentistry consultation with Dr. Brown and a Podiatry consultation with Dr. Wilson for the same patient, then lists the day's schedule.
INSERT INTO appointments (appointment_id, patient_id, specialist_id, room, appointment_date, start_time, duration_minutes, end_time, appointment_type, status, reminder_method, reminder_hours_before)
VALUES
(4, 3, 1, 'Dental Room 1', '2026-12-12', '09:00:00', 45, '09:45:00', 'Initial consultation', 'CONFIRMED', 'EMAIL', 24),
(5, 3, 2, 'Podiatry Room', '2026-12-12', '10:30:00', 45, '11:15:00', 'Initial consultation', 'CONFIRMED', 'SMS',   24);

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

-- Demo Trigger 1 (trg_no_double_booking): highlight and run alone -> EXPECTED ERROR because Dr. Brown already has 09:00-09:45 on 2026-12-12.
INSERT INTO appointments (patient_id, specialist_id, room, appointment_date, start_time, duration_minutes, end_time, status)
VALUES (2, 1, 'Dental Room 2', '2026-12-12', '09:15:00', 30, '09:45:00', 'CONFIRMED');

-- Demo Trigger 2 (trg_no_double_booking_update): highlight and run alone -> EXPECTED ERROR because rescheduling into Dental Room 1 at 09:15 overlaps appointment #4.
UPDATE appointments
SET room = 'Dental Room 1', start_time = '09:15:00', end_time = '10:00:00'
WHERE appointment_id = 5;

-- Step 3: Send appointment reminders and track notification status (Section 4.3)
-- Lists upcoming appointments whose reminders are still PENDING, marks Alex Carter's reminders as SENT with a timestamp, and verifies the update.
SELECT appointment_id, patient_id, appointment_date, start_time, reminder_method, reminder_status
FROM appointments
WHERE reminder_status = 'PENDING' AND status IN ('PENDING', 'CONFIRMED');

UPDATE appointments
SET reminder_status = 'SENT', reminder_sent_at = NOW()
WHERE appointment_id IN (4, 5);

SELECT appointment_id, reminder_method, reminder_status, reminder_sent_at
FROM appointments
WHERE appointment_id IN (4, 5);

-- Step 4: Lock shared patient record and create a Dentistry case (Sections 4.2 & 4.6, Appendix C)
-- Dr. Brown (user_id 4) acquires a 15-minute editing lock, opens Dentistry case #5, fills the dental-specific record, attaches an X-ray, and proposes a €200 plan (automatically logged by Trigger 7: trg_log_estimate_change).
INSERT INTO record_locks (patient_id, locked_by, expires_at)
VALUES (3, 4, NOW() + INTERVAL 15 MINUTE);

INSERT INTO medical_cases (case_id, patient_id, specialty_id, specialist_id, title, diagnosis, status, opened_date)
VALUES (5, 3, 1, 1, 'Upper molar cavities', 'Dental caries', 'IN_TREATMENT', '2026-12-09');

INSERT INTO dental_records (case_id, visit_date, affected_teeth, treatment_type, observations, doctors_notes)
VALUES (5, '2026-12-09', '16, 17', 'Dental restoration', 'Two cavities detected.', 'Two restorations proposed.');

INSERT INTO attachments (case_id, file_name, file_path, file_type, description, uploaded_by)
VALUES (5, 'alex_xray.png', 'uploads/xray_teeth.png', 'XRAY', 'Upper right bitewing X-ray', 4);

INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost, approval_status)
VALUES (5, 'Exam, X-ray, restorations, follow-up', 2, 200.00, 'PENDING');

-- Step 5: Concurrent record-editing protection demo (Section 4.6, Appendix G)
-- Demo Lock Conflict: highlight and run alone -> EXPECTED ERROR (Duplicate PRIMARY KEY) because Dr. Brown already holds the lock on patient #3.
INSERT INTO record_locks (patient_id, locked_by, expires_at)
VALUES (3, 5, NOW() + INTERVAL 15 MINUTE);

-- Dr. Wilson (user_id 5) records herself as waiting for access, and the query shows who currently holds the lock, when it expires, and who is waiting.
UPDATE record_locks
SET waiting_user_id = 5
WHERE patient_id = 3;

SELECT l.patient_id, u.full_name AS locked_by, l.lock_start, l.expires_at, w.full_name AS waiting_user
FROM record_locks l
JOIN users u      ON u.user_id = l.locked_by
LEFT JOIN users w ON w.user_id = l.waiting_user_id
WHERE l.patient_id = 3;

-- Step 6: Release lock and create a separate Podiatry case for the same patient (Section 4.2, Appendix D)
-- Dr. Brown releases the lock so Dr. Wilson can acquire it, open Podiatry case #6 with podiatry-specific assessment fields, attach a foot photo, propose a €140 plan, and release the lock.
DELETE FROM record_locks WHERE patient_id = 3 AND locked_by = 4;

INSERT INTO record_locks (patient_id, locked_by, expires_at)
VALUES (3, 5, NOW() + INTERVAL 15 MINUTE);

INSERT INTO medical_cases (case_id, patient_id, specialty_id, specialist_id, title, diagnosis, status, opened_date)
VALUES (6, 3, 2, 2, 'Right heel pain', 'Plantar fasciitis', 'IN_TREATMENT', '2026-12-09');

INSERT INTO podiatry_records (case_id, visit_date, affected_area, treatment_type, gait_notes, skin_condition, nail_condition, mobility, observations, doctors_notes)
VALUES (6, '2026-12-09', 'Right heel', 'Physical therapy', 'Shortened right stride', 'Normal', 'Normal', 'Painful', 'Heel pain while walking.', 'Three sessions proposed.');

INSERT INTO attachments (case_id, file_name, file_path, file_type, description, uploaded_by)
VALUES (6, 'alex_foot.png', 'uploads/foot_photo.png', 'PHOTO', 'Right heel assessment', 5);

INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost, approval_status)
VALUES (6, 'Assessment, foot therapy, follow-up', 3, 140.00, 'PENDING');

DELETE FROM record_locks WHERE patient_id = 3 AND locked_by = 5;

-- Confirm patient #3 now has two separate specialty cases supervised by two different specialists.
SELECT c.case_id, sp.specialty_name, u.full_name AS specialist, c.title, c.status
FROM medical_cases c
JOIN specialties sp ON sp.specialty_id = c.specialty_id
JOIN specialists s  ON s.specialist_id = c.specialist_id
JOIN users u        ON u.user_id       = s.user_id
WHERE c.patient_id = 3;

-- Step 7: Monitor patient budgets and budget overrun warnings (Section 4.4, Appendix E)
-- Sets an initial €300 budget (auto-logged by Trigger 9: trg_log_budget_change), runs the overrun warning query (flags Alex Carter because €340 estimates > €300), then raises the budget to €500 and approves both plans.
INSERT INTO budgets (patient_id, allocated_amount, approved_amount, status, effective_from, approved_by, notes)
VALUES (3, 300.00, 300.00, 'APPROVED', '2026-12-09', 3, 'Initial budget');

SELECT patient_id, patient_name, budget, total_estimated, total_actual
FROM v_patient_summary
WHERE budget > 0 AND (total_estimated > budget OR total_actual > budget);

UPDATE budgets SET effective_to = '2026-12-09' WHERE patient_id = 3 AND effective_to IS NULL;

INSERT INTO budgets (patient_id, allocated_amount, approved_amount, status, effective_from, approved_by, notes)
VALUES (3, 500.00, 500.00, 'APPROVED', '2026-12-09', 3, 'Increased budget to cover both cases');

UPDATE treatment_plans SET approval_status = 'APPROVED', approved_by = 3 WHERE case_id IN (5, 6);

-- Step 8: Record actual costs, explain variances, complete cases, and test cost-freeze triggers (Section 4.4)
-- Records delivered sessions (€180 dental, €120 podiatry — auto-logged by Trigger 8: trg_log_actual_cost) and marks both cases COMPLETED with -€20 variance explanations.
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost, progress_notes)
VALUES
(5, 1, '2026-12-09', 'Composite restorations, teeth 16-17', 180.00, 'Completed with less material.'),
(6, 2, '2026-12-09', 'Plantar therapy sessions',            120.00, 'Symptoms resolved.');

UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-12-09', audit_status = 'PENDING',
    variance_explanation = 'Less material needed (-20).'
WHERE case_id = 5;

UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-12-09', audit_status = 'PENDING',
    variance_explanation = 'Follow-up discounted (-20).'
WHERE case_id = 6;

-- Demo Trigger 3 (trg_lock_completed_session): highlight and run alone -> EXPECTED ERROR because Case #5 is already COMPLETED.
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost)
VALUES (5, 1, '2026-12-09', 'Extra visit', 50.00);

-- Demo Trigger 4 (trg_lock_completed_plan): highlight and run alone -> EXPECTED ERROR because plan estimates are frozen once Case #5 is COMPLETED.
INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost)
VALUES (5, 'Extra crown', 1, 200.00);

-- Step 9: Audit costs, issue invoices/payments, and calculate specialist remuneration (Section 4.5, Appendix F)
-- Reviews completed cases in the audit queue, approves both (auto-logged by Trigger 6: trg_log_cost_audit), posts distinct INVOICE (€300) and PAYMENT (€250) rows, and calculates 60% specialist payments (€108 and €72).
SELECT case_id, patient_name, specialty_name, estimated_cost, actual_cost,
       actual_cost - estimated_cost AS difference
FROM v_case_summary
WHERE status = 'COMPLETED' AND audit_status = 'PENDING';

UPDATE medical_cases
SET audit_status = 'APPROVED', approved_amount = 180.00, audited_by = 3,
    audited_at = NOW(), audit_notes = 'Dental costs verified.'
WHERE case_id = 5;

UPDATE medical_cases
SET audit_status = 'APPROVED', approved_amount = 120.00, audited_by = 3,
    audited_at = NOW(), audit_notes = 'Podiatry costs verified.'
WHERE case_id = 6;

INSERT INTO financial_transactions (case_id, reference_code, transaction_type, amount, transaction_date, payment_method, recorded_by)
VALUES
(5, 'INV-DEMO-1', 'INVOICE', 180.00, '2026-12-09', NULL,   3),
(6, 'INV-DEMO-2', 'INVOICE', 120.00, '2026-12-09', NULL,   3),
(5, 'PAY-DEMO-1', 'PAYMENT', 180.00, '2026-12-09', 'CARD', 3),
(6, 'PAY-DEMO-2', 'PAYMENT',  70.00, '2026-12-09', 'CASH', 3);

-- Demo Trigger 5 (trg_only_pay_approved_case): highlight and run alone -> EXPECTED ERROR because Case #4 is still IN_TREATMENT and not approved.
INSERT INTO specialist_payments (specialist_id, case_id, calculation_basis, rate_used, eligible_amount, sessions_count, amount, calculation_date)
VALUES (1, 4, 'PERCENTAGE', 60.00, 300.00, 0, 180.00, '2026-12-09');

-- Calculate and save specialist payments for completed and approved cases #5 and #6 using each specialist's configured payment rule.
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

SELECT sp.payment_id, u.full_name AS specialist, sp.case_id, sp.eligible_amount, sp.rate_used, sp.amount, sp.status
FROM specialist_payments sp
JOIN specialists s ON s.specialist_id = sp.specialist_id
JOIN users u       ON u.user_id       = s.user_id
WHERE sp.case_id IN (5, 6);

-- Step 10: Consolidated financial reports, audit trail, and append-only audit trigger (Sections 4.4 & 4.5, Appendix E)
-- Shows the consolidated patient financial summary (Alex Carter: budget 500, est 340, actual 300, remaining 200, invoiced 300, paid 250, due 50).
SELECT patient_id, patient_name, budget, total_estimated, total_actual,
       budget - total_actual       AS remaining_budget,
       total_invoiced, total_paid,
       total_invoiced - total_paid AS outstanding_balance
FROM v_patient_summary;

-- Period-based financial report summing posted invoices and payments across a date range.
SELECT transaction_type, COUNT(*) AS tx_count, SUM(amount) AS total_amount
FROM financial_transactions
WHERE status = 'POSTED' AND transaction_date BETWEEN '2026-11-01' AND '2026-12-31'
GROUP BY transaction_type;

-- Inspect the audit trail populated automatically by Triggers 6, 7, 8, and 9.
SELECT audit_id, user_id, entity, record_id, action, old_value, new_value, created_at
FROM audit_log
ORDER BY audit_id DESC
LIMIT 15;

-- Demo Trigger 10 (trg_protect_audit_log): highlight and run alone -> EXPECTED ERROR because audit_log is append-only and rows cannot be deleted.
DELETE FROM audit_log LIMIT 1;
