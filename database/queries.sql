-- =====================================================================
--  MEDICAL CENTER DATABASE - BASIC SQL QUERIES
-- =====================================================================

USE medical_center;

-- 1. Shared patient record + all their cases across specialties
SELECT * FROM patients WHERE patient_id = 1;

SELECT c.case_id, sp.name AS specialty, s.full_name AS specialist, c.title, c.status, c.audit_status
FROM medical_cases c
JOIN specialties sp ON sp.specialty_id = c.specialty_id
JOIN staff s        ON s.staff_id      = c.specialist_id
WHERE c.patient_id = 1;

-- 2. Specialty-specific clinical records (kept separate)
SELECT * FROM dental_records   WHERE case_id = 1;
SELECT * FROM podiatry_records WHERE case_id = 2;
SELECT * FROM physio_records   WHERE case_id = 3;

-- 3. Treatment plans (estimated) vs delivered sessions (actual) & images
SELECT * FROM treatment_plans    WHERE case_id = 1;
SELECT * FROM treatment_sessions WHERE case_id = 1;
SELECT * FROM case_images        WHERE case_id = 1;

-- 4. Manage appointments: daily schedule
SELECT a.appointment_date, a.start_time, a.end_time, a.room, a.status,
       CONCAT(p.first_name, ' ', p.last_name) AS patient,
       s.full_name AS specialist
FROM appointments a
JOIN patients p ON p.patient_id = a.patient_id
JOIN staff s    ON s.staff_id   = a.specialist_id
WHERE a.appointment_date = '2026-12-09'
ORDER BY a.start_time;

-- 5. Monitor patient budgets & balances
SELECT patient_id, patient_name, budget, total_estimated, total_actual,
       budget - total_actual       AS remaining_budget,
       total_paid,
       total_actual - total_paid   AS balance_due
FROM v_patient_summary;

-- Alert: patients whose estimated or actual costs exceed their budget
SELECT patient_name, budget, total_estimated, total_actual
FROM v_patient_summary
WHERE total_estimated > budget OR total_actual > budget;

-- 6. Review cases & audit costs
SELECT case_id, patient_name, specialty, specialist, status, audit_status,
       estimated_cost, actual_cost, actual_cost - estimated_cost AS variance, approved_amount
FROM v_case_summary;

-- Completed cases waiting for cost audit
SELECT * FROM v_case_summary
WHERE status = 'COMPLETED' AND audit_status = 'PENDING';

-- Cost audit history (populated automatically by trg_log_cost_audit)
SELECT * FROM cost_audit_log ORDER BY logged_at DESC;

-- 7. Calculate specialist payments (only COMPLETED + APPROVED cases)
SELECT c.case_id, s.full_name AS specialist, s.payment_type, s.payment_rate,
       c.approved_amount,
       COUNT(ts.session_id) AS sessions,
       CASE
           WHEN s.payment_type = 'PERCENTAGE' THEN ROUND(c.approved_amount * s.payment_rate / 100, 2)
           ELSE ROUND(COUNT(ts.session_id) * s.payment_rate, 2)
       END AS calculated_payment
FROM medical_cases c
JOIN staff s ON s.staff_id = c.specialist_id
LEFT JOIN treatment_sessions ts ON ts.case_id = c.case_id
WHERE c.status = 'COMPLETED' AND c.audit_status = 'APPROVED'
GROUP BY c.case_id, s.full_name, s.payment_type, s.payment_rate, c.approved_amount;

-- View recorded specialist payments
SELECT sp.payment_id, s.full_name AS specialist, sp.case_id, sp.amount, sp.status, sp.paid_date
FROM specialist_payments sp
JOIN staff s ON s.staff_id = sp.specialist_id;

-- =====================================================================
--  8. TRIGGER DEMOS (commented out - each one triggers an error)
-- =====================================================================
/*
-- Trigger 1 (trg_no_double_booking): Dr. Brown is already booked 09:00-09:30
INSERT INTO appointments (patient_id, specialist_id, room, appointment_date, start_time, end_time)
VALUES (2, 3, 'Dental Room 2', '2026-12-09', '09:15:00', '09:45:00');

-- Trigger 2 (trg_lock_completed_case): Case 1 is already COMPLETED
INSERT INTO treatment_sessions (case_id, session_date, procedure_done, actual_cost)
VALUES (1, '2026-12-09', 'Extra visit', 50.00);

-- Trigger 3 (trg_only_pay_approved_case): Case 4 is not COMPLETED/APPROVED yet
INSERT INTO specialist_payments (specialist_id, case_id, amount)
VALUES (3, 4, 180.00);

-- Trigger 4 (trg_log_cost_audit): Approving Case 3 auto-inserts into cost_audit_log
UPDATE medical_cases SET audit_status = 'APPROVED', approved_amount = 90.00 WHERE case_id = 3;
SELECT * FROM cost_audit_log;
*/
