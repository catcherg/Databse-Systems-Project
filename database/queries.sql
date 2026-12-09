-- =====================================================================
--  MEDICAL CENTER MANAGEMENT SYSTEM - BASIC SQL QUERIES
-- =====================================================================
--  Covers every functional requirement (Sections 4.1 to 4.6 & Appendices).
-- =====================================================================

USE medical_center;

-- 1. SHARED PATIENT RECORD (4.1)
SELECT * FROM patients WHERE patient_id = 1;

SELECT c.case_id, sp.department_name, sp.specialty_name, u.full_name AS specialist,
       c.title, c.status, c.audit_status
FROM medical_cases c
JOIN specialties sp ON sp.specialty_id = c.specialty_id
JOIN specialists s  ON s.specialist_id = c.specialist_id
JOIN users u        ON u.user_id       = s.user_id
WHERE c.patient_id = 1;

-- 2. SPECIALTY-SPECIFIC CLINICAL RECORDS, PLANS, COSTS & ATTACHMENTS (4.2)
SELECT * FROM dental_records   WHERE case_id = 1;
SELECT * FROM podiatry_records WHERE case_id = 2;
SELECT * FROM physio_records   WHERE case_id = 3;

SELECT * FROM treatment_plans    WHERE case_id = 1;
SELECT * FROM treatment_sessions WHERE case_id = 1;

SELECT a.attachment_id, a.file_type, a.file_name, a.description,
       u.full_name AS uploaded_by, a.uploaded_at
FROM attachments a
JOIN users u ON u.user_id = a.uploaded_by
WHERE a.case_id = 1;

-- 3. APPOINTMENTS & REMINDERS (4.3, Appendix B & H)
SELECT a.appointment_date, a.start_time, a.duration_minutes, a.end_time,
       CONCAT(p.first_name, ' ', p.last_name) AS patient,
       u.full_name AS specialist, sp.department_name, a.room, a.status,
       a.reminder_method, a.reminder_hours_before, a.reminder_status
FROM appointments a
JOIN patients p     ON p.patient_id    = a.patient_id
JOIN specialists s  ON s.specialist_id = a.specialist_id
JOIN users u        ON u.user_id       = s.user_id
JOIN specialties sp ON sp.specialty_id = s.specialty_id
WHERE a.appointment_date = '2026-12-09'
ORDER BY a.start_time;

-- Upcoming appointments with pending reminders
SELECT a.appointment_id, a.appointment_date, a.start_time,
       CONCAT(p.first_name, ' ', p.last_name) AS patient,
       a.reminder_method, a.reminder_hours_before, p.email, p.phone
FROM appointments a
JOIN patients p ON p.patient_id = a.patient_id
WHERE a.status IN ('PENDING', 'CONFIRMED')
  AND a.reminder_method <> 'NONE'
  AND a.reminder_status = 'PENDING';

-- 4. PATIENT BUDGETS, BALANCES & OVERRUN ALERTS (4.4, Appendix E)
SELECT patient_id, patient_name, budget, total_estimated, total_actual,
       budget - total_actual         AS remaining_budget,
       total_invoiced, total_paid,
       total_invoiced - total_paid   AS outstanding_balance
FROM v_patient_summary;

-- Warning: patients whose estimated or actual costs exceed their approved budget
SELECT patient_id, patient_name, budget, total_estimated, total_actual
FROM v_patient_summary
WHERE total_estimated > budget OR total_actual > budget;

-- 5. CASE AUDITING, AUDIT TRAIL & PERIOD FINANCIAL REPORT (4.5, Appendix F)
SELECT case_id, patient_name, department_name, specialist_name, status, audit_status,
       estimated_cost, actual_cost, actual_cost - estimated_cost AS difference,
       approved_amount, invoiced, paid, invoiced - paid AS outstanding
FROM v_case_summary;

-- Audit queue: completed cases waiting for finance review
SELECT * FROM v_case_summary
WHERE status = 'COMPLETED' AND audit_status = 'PENDING';

-- Period-based financial report (transactions within a date range)
SELECT transaction_type, COUNT(*) AS tx_count, SUM(amount) AS total_amount
FROM financial_transactions
WHERE status = 'POSTED'
  AND transaction_date BETWEEN '2026-11-01' AND '2026-12-31'
GROUP BY transaction_type;

-- Audit trail (automatically populated when cases are audited)
SELECT a.audit_id, u.full_name AS changed_by, a.entity, a.record_id,
       a.action, a.old_value, a.new_value, a.created_at
FROM audit_log a
LEFT JOIN users u ON u.user_id = a.user_id
ORDER BY a.audit_id DESC;

-- 6. SPECIALIST PAYMENT CALCULATION (4.5, Appendix F)
-- Only COMPLETED and APPROVED cases are eligible (PERCENTAGE or FIXED per session)
SELECT c.case_id, u.full_name AS specialist, s.payment_type, s.payment_rate,
       c.approved_amount AS eligible_amount,
       COUNT(ts.session_id) AS sessions_count,
       CASE
           WHEN s.payment_type = 'PERCENTAGE' THEN ROUND(c.approved_amount * s.payment_rate / 100, 2)
           ELSE ROUND(COUNT(ts.session_id) * s.payment_rate, 2)
       END AS calculated_payment
FROM medical_cases c
JOIN specialists s ON s.specialist_id = c.specialist_id
JOIN users u       ON u.user_id       = s.user_id
LEFT JOIN treatment_sessions ts ON ts.case_id = c.case_id
WHERE c.status = 'COMPLETED' AND c.audit_status = 'APPROVED'
GROUP BY c.case_id, u.full_name, s.payment_type, s.payment_rate, c.approved_amount;

-- Recorded specialist payments
SELECT sp.payment_id, u.full_name AS specialist, sp.case_id, sp.calculation_basis,
       sp.rate_used, sp.eligible_amount, sp.amount, sp.status,
       sp.calculation_date, sp.payment_reference, sp.paid_date
FROM specialist_payments sp
JOIN specialists s ON s.specialist_id = sp.specialist_id
JOIN users u       ON u.user_id       = s.user_id;

-- 7. CONCURRENT EDITING LOCK CHECK (4.6, Appendix G)
SELECT l.patient_id, u.full_name AS locked_by, l.lock_start, l.expires_at,
       w.full_name AS waiting_user
FROM record_locks l
JOIN users u      ON u.user_id = l.locked_by
LEFT JOIN users w ON w.user_id = l.waiting_user_id
WHERE l.expires_at > NOW();

-- =====================================================================
--  8. INTERACTIVE DEMOS (commented out so this file stays read-only)
-- =====================================================================
/*
-- Demo A: Concurrent patient lock (Appendix G)
-- Dr. Brown (user 4) locks John Smith (patient 1) for 15 minutes:
INSERT INTO record_locks (patient_id, locked_by, expires_at)
VALUES (1, 4, NOW() + INTERVAL 15 MINUTE);
-- Dr. Wilson (user 5) tries to lock patient 1 -> blocked by PRIMARY KEY!
INSERT INTO record_locks (patient_id, locked_by, expires_at)
VALUES (1, 5, NOW() + INTERVAL 15 MINUTE);
-- Dr. Wilson records herself as waiting, then Dr. Brown releases the lock:
UPDATE record_locks SET waiting_user_id = 5 WHERE patient_id = 1;
DELETE FROM record_locks WHERE patient_id = 1 AND locked_by = 4;

-- Demo B: Trigger 1 (trg_no_double_booking) -> blocks overlapping booking
INSERT INTO appointments (patient_id, specialist_id, room, appointment_date, start_time, duration_minutes, end_time, status)
VALUES (2, 1, 'Dental Room 2', '2026-12-09', '09:15:00', 30, '09:45:00', 'CONFIRMED');

-- Demo C: Trigger 3 (trg_lock_completed_case) -> blocks adding costs to completed Case 1
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost)
VALUES (1, 1, '2026-12-09', 'Extra visit', 50.00);

-- Demo D: Trigger 4 (trg_only_pay_approved_case) -> blocks paying specialist for unfinished Case 4
INSERT INTO specialist_payments (specialist_id, case_id, calculation_basis, rate_used, eligible_amount, sessions_count, amount, calculation_date)
VALUES (1, 4, 'PERCENTAGE', 60.00, 300.00, 0, 180.00, '2026-12-09');

-- Demo E: Approve Case 3 (fires Trigger 5 trg_log_cost_audit) and save Dr. Garcia's fixed-fee payment (2 x 35 = 70)
UPDATE medical_cases
SET audit_status = 'APPROVED', approved_amount = 90.00, audited_by = 3,
    audited_at = NOW(), audit_notes = '2 physio sessions verified.'
WHERE case_id = 3;

INSERT INTO specialist_payments (specialist_id, case_id, calculation_basis, rate_used, eligible_amount, sessions_count, amount, calculation_date)
VALUES (3, 3, 'FIXED', 35.00, 90.00, 2, 70.00, '2026-12-09');
*/
