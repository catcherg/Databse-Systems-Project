-- =====================================================================
--  MEDICAL CENTER MANAGEMENT SYSTEM - BASIC SQL QUERIES
-- =====================================================================
--  Plain, beginner-friendly SQL queries covering every project requirement.
--  You can run this whole file as a read-only demo, or copy individual
--  INSERT / UPDATE examples at the bottom when demonstrating changes.
-- =====================================================================

USE medical_center;

-- =====================================================================
--  1. SHARED PATIENT RECORD
-- =====================================================================

-- 1a. View a shared patient record (used across all specialties)
SELECT patient_id, first_name, last_name, date_of_birth, phone, email,
       emergency_contact, allergies, medical_notes, registration_date
FROM patients
WHERE patient_id = 1;

-- 1b. Search patients by name
SELECT patient_id, first_name, last_name, phone, email
FROM patients
WHERE last_name LIKE '%Smith%' OR first_name LIKE '%Smith%'
ORDER BY last_name, first_name;

-- 1c. View all cases for one patient across all specialties (kept separate by case)
SELECT c.case_id, sp.specialty_name, u.full_name AS specialist_name,
       c.title, c.status, c.opened_date, c.completed_date, c.audit_status
FROM medical_cases c
JOIN specialties sp ON sp.specialty_id = c.specialty_id
JOIN specialists s  ON s.specialist_id = c.specialist_id
JOIN users u        ON u.user_id       = s.user_id
WHERE c.patient_id = 1
ORDER BY c.opened_date DESC;

-- 1d. Check if a patient record is currently locked for editing
SELECT l.patient_id, u.full_name AS locked_by, l.locked_at, l.expires_at
FROM record_locks l
JOIN users u ON u.user_id = l.locked_by
WHERE l.patient_id = 1
  AND l.expires_at > NOW();


-- =====================================================================
--  2. SPECIALTY-SPECIFIC CLINICAL RECORDS, PLANS, IMAGES & COSTS
-- =====================================================================

-- 2a. Dentistry clinical records for John Smith's dental case (case 1)
SELECT d.record_id, d.visit_date, d.affected_teeth, d.treatment_type,
       d.pain_level, d.oral_hygiene, d.xray_taken, d.observations
FROM dental_records d
WHERE d.case_id = 1
ORDER BY d.visit_date;

-- 2b. Podiatry clinical records for John Smith's podiatry case (case 2)
SELECT pr.record_id, pr.visit_date, pr.affected_foot_area, pr.treatment_type,
       pr.gait_assessment, pr.skin_condition, pr.nail_condition, pr.mobility, pr.observations
FROM podiatry_records pr
WHERE pr.case_id = 2
ORDER BY pr.visit_date;

-- 2c. Physiotherapy clinical records for Mary Jones's physio case (case 4)
SELECT ph.record_id, ph.visit_date, ph.body_region, ph.pain_level,
       ph.range_of_motion, ph.exercise_plan, ph.observations
FROM physio_records ph
WHERE ph.case_id = 4
ORDER BY ph.visit_date;

-- 2d. Treatment plan (ESTIMATED costs) for a case
SELECT plan_id, procedure_name, sessions_planned, estimated_cost, approval_status
FROM treatment_plans
WHERE case_id = 1;

-- 2e. Delivered sessions (ACTUAL costs) for a case
SELECT session_id, session_date, procedure_performed, actual_cost, progress_notes
FROM treatment_sessions
WHERE case_id = 1
ORDER BY session_date;

-- 2f. Images and files attached to a specific case
SELECT i.image_id, i.category, i.file_name, i.description,
       u.full_name AS uploaded_by, i.uploaded_at
FROM case_images i
JOIN users u ON u.user_id = i.uploaded_by
WHERE i.case_id = 1
ORDER BY i.uploaded_at;


-- =====================================================================
--  3. ADMINISTRATIVE STAFF: MANAGE APPOINTMENTS
-- =====================================================================

-- 3a. View appointments for a specific day
SELECT a.appointment_id, a.appointment_date, a.start_time, a.end_time,
       CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
       u.full_name AS specialist_name,
       sp.specialty_name,
       sp.department_name,
       a.room_name,
       a.appointment_type,
       a.status
FROM appointments a
JOIN patients p     ON p.patient_id    = a.patient_id
JOIN specialists s  ON s.specialist_id = a.specialist_id
JOIN users u        ON u.user_id       = s.user_id
JOIN specialties sp ON sp.specialty_id = s.specialty_id
WHERE a.appointment_date = '2026-12-09'
ORDER BY a.start_time;

-- 3b. Check for double-booking conflicts BEFORE inserting an appointment
--     Example: checking Dr. Brown (specialist_id = 1), Dental Room 1, patient 3
--     on 2026-12-09 from 09:15 to 09:45 (overlaps John Smith's 09:00-09:30 slot).
--     If this query returns 1 or more rows, there is a conflict!
SELECT appointment_id, appointment_date, start_time, end_time, room_name, status
FROM appointments
WHERE appointment_date = '2026-12-09'
  AND status IN ('PENDING', 'CONFIRMED')
  AND start_time < '09:45:00'
  AND end_time   > '09:15:00'
  AND (specialist_id = 1 OR room_name = 'Dental Room 1' OR patient_id = 3);

-- 3c. Find upcoming appointments that still need a reminder sent
SELECT a.appointment_id, a.appointment_date, a.start_time,
       CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
       a.reminder_method, p.email, p.phone
FROM appointments a
JOIN patients p ON p.patient_id = a.patient_id
WHERE a.status IN ('PENDING', 'CONFIRMED')
  AND a.reminder_method <> 'NONE'
  AND a.reminder_sent = FALSE
ORDER BY a.appointment_date, a.start_time;


-- =====================================================================
--  4. ADMINISTRATIVE STAFF: MONITOR PATIENT BUDGETS
-- =====================================================================

-- 4a. Consolidated patient budget and payment summary (across all specialties)
SELECT patient_id,
       patient_name,
       approved_budget,
       total_estimated,
       total_actual,
       approved_budget - total_actual     AS remaining_budget,
       total_invoiced,
       total_paid,
       total_invoiced - total_paid        AS outstanding_balance
FROM v_patient_budget_summary
ORDER BY patient_id;

-- 4b. Budget alert: find patients whose estimated or actual costs exceed their budget
SELECT patient_id, patient_name, approved_budget, total_estimated, total_actual
FROM v_patient_budget_summary
WHERE total_estimated > approved_budget
   OR total_actual    > approved_budget;


-- =====================================================================
--  5. ADMINISTRATIVE STAFF: REVIEW CASES AND AUDIT COSTS
-- =====================================================================

-- 5a. Compare estimated cost vs actual cost (variance) for every case
SELECT case_id, patient_name, specialty_name, specialist_name,
       status, audit_status,
       estimated_cost,
       actual_cost,
       actual_cost - estimated_cost AS cost_variance,
       approved_amount
FROM v_case_summary
ORDER BY case_id;

-- 5b. Audit queue: completed cases waiting for administrative cost review
SELECT case_id, patient_name, specialty_name, specialist_name,
       estimated_cost, actual_cost,
       actual_cost - estimated_cost AS cost_variance
FROM v_case_summary
WHERE status = 'COMPLETED'
  AND audit_status = 'PENDING';

-- 5c. View cost audit history
SELECT l.audit_id, l.case_id, CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
       u.full_name AS reviewed_by, l.action, l.old_amount, l.new_amount, l.notes, l.changed_at
FROM cost_audit_log l
LEFT JOIN patients p ON p.patient_id = l.patient_id
JOIN users u         ON u.user_id    = l.changed_by
ORDER BY l.changed_at DESC;


-- =====================================================================
--  6. ADMINISTRATIVE STAFF: CALCULATE SPECIALIST PAYMENTS
-- =====================================================================

-- 6a. Preview specialist payment for completed AND approved cases not yet paid
--     Rule:
--       PERCENTAGE        -> approved_amount * (payment_rate / 100)
--       FIXED_PER_SESSION -> number of delivered sessions * payment_rate
SELECT c.case_id,
       u.full_name AS specialist_name,
       sp.specialty_name,
       s.payment_type,
       s.payment_rate,
       c.approved_amount AS approved_case_amount,
       COUNT(ts.session_id) AS sessions_count,
       CASE
           WHEN s.payment_type = 'PERCENTAGE'
               THEN ROUND(c.approved_amount * s.payment_rate / 100, 2)
           ELSE ROUND(COUNT(ts.session_id) * s.payment_rate, 2)
       END AS calculated_payment
FROM medical_cases c
JOIN specialists s        ON s.specialist_id = c.specialist_id
JOIN users u              ON u.user_id       = s.user_id
JOIN specialties sp       ON sp.specialty_id = c.specialty_id
LEFT JOIN treatment_sessions ts ON ts.case_id = c.case_id
WHERE c.status = 'COMPLETED'
  AND c.audit_status = 'APPROVED'
  AND c.case_id NOT IN (SELECT case_id FROM specialist_payments)
GROUP BY c.case_id, u.full_name, sp.specialty_name, s.payment_type, s.payment_rate, c.approved_amount;

-- 6b. View all calculated / approved / paid specialist payments
SELECT spay.payment_id, u.full_name AS specialist_name, spay.case_id,
       spay.approved_case_amount, spay.sessions_count, spay.payment_amount,
       spay.status, spay.calculated_date, spay.payment_reference, spay.paid_date
FROM specialist_payments spay
JOIN specialists s ON s.specialist_id = spay.specialist_id
JOIN users u       ON u.user_id       = s.user_id
ORDER BY spay.payment_id;

-- 6c. Total payments grouped by specialist
SELECT u.full_name AS specialist_name,
       COUNT(spay.payment_id) AS cases_counted,
       SUM(spay.payment_amount) AS total_payment
FROM specialist_payments spay
JOIN specialists s ON s.specialist_id = spay.specialist_id
JOIN users u       ON u.user_id       = s.user_id
GROUP BY u.full_name
ORDER BY total_payment DESC;


-- =====================================================================
--  7. EXAMPLE WRITE OPERATIONS (commented out so this file is safe to run)
-- =====================================================================

/*
-- Example A: Lock a patient record for editing (15 minutes) and release it
INSERT INTO record_locks (patient_id, locked_by, expires_at)
VALUES (1, 3, NOW() + INTERVAL 15 MINUTE);

DELETE FROM record_locks
WHERE patient_id = 1 AND locked_by = 3;

-- Example B: Approve the audited cost of case 4 (Mary Jones - Physiotherapy)
--            Note: trg_log_case_audit automatically writes the row into cost_audit_log!
UPDATE medical_cases
SET audit_status = 'APPROVED',
    approved_amount = 180.00,
    audited_by = 6,
    audited_at = NOW(),
    audit_notes = '4 physiotherapy sessions verified at 45.00 each.'
WHERE case_id = 4 AND status = 'COMPLETED';

INSERT INTO financial_transactions (case_id, transaction_type, amount, recorded_by, notes)
VALUES (4, 'INVOICE', 180.00, 6, 'Invoice for Physiotherapy case');

-- Example C: Save Dr. Garcia's fixed-fee specialist payment for case 4 (4 sessions x 35 = 140)
INSERT INTO specialist_payments (specialist_id, case_id, approved_case_amount, sessions_count, payment_amount, status)
SELECT c.specialist_id,
       c.case_id,
       c.approved_amount,
       COUNT(ts.session_id),
       CASE
           WHEN s.payment_type = 'PERCENTAGE'
               THEN ROUND(c.approved_amount * s.payment_rate / 100, 2)
           ELSE ROUND(COUNT(ts.session_id) * s.payment_rate, 2)
       END,
       'CALCULATED'
FROM medical_cases c
JOIN specialists s ON s.specialist_id = c.specialist_id
LEFT JOIN treatment_sessions ts ON ts.case_id = c.case_id
WHERE c.case_id = 4
  AND c.status = 'COMPLETED'
  AND c.audit_status = 'APPROVED'
GROUP BY c.specialist_id, c.case_id, c.approved_amount, s.payment_type, s.payment_rate;

-- Example D: Approve and mark a specialist payment as PAID
UPDATE specialist_payments
SET status = 'PAID',
    approved_by = 6,
    payment_reference = 'TRF-2026-0099',
    paid_date = CURRENT_DATE
WHERE payment_id = 1;

-- =====================================================================
--  8. TRIGGER DEMOS (each statement below is blocked by a trigger)
-- =====================================================================

-- Trigger 1 demo (trg_no_double_booking): Dr. Brown already has 09:00-09:30 on 2026-12-09
INSERT INTO appointments (patient_id, specialist_id, room_name, appointment_date, start_time, end_time, status)
VALUES (5, 1, 'Dental Room 2', '2026-12-09', '09:15:00', '09:45:00', 'CONFIRMED');

-- Trigger 2 demo (trg_lock_completed_case_costs): Case 1 is already COMPLETED
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_performed, actual_cost)
VALUES (1, 1, '2026-12-09', 'Extra cleaning', 50.00);

-- Trigger 3 demo (trg_only_pay_approved_case): Case 3 is still IN_TREATMENT (not completed/approved)
INSERT INTO specialist_payments (specialist_id, case_id, approved_case_amount, sessions_count, payment_amount)
VALUES (1, 3, 95.00, 1, 57.00);
*/
