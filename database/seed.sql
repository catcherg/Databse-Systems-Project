-- =====================================================================
--  MEDICAL CENTER MANAGEMENT SYSTEM - BAREBONES SAMPLE DATA
-- =====================================================================

USE medical_center;

-- 1. Staff
INSERT INTO users (user_id, username, password, full_name, email, role) VALUES
(1, 'reception', 'demo1234', 'Laura Reyes',       'reception@clinic.test', 'RECEPTION'),
(2, 'finance',   'demo1234', 'Frank Miller',      'finance@clinic.test',   'FINANCE'),
(3, 'brown',     'demo1234', 'Dr. Michael Brown', 'brown@clinic.test',     'SPECIALIST'),
(4, 'wilson',    'demo1234', 'Dr. Sarah Wilson',  'wilson@clinic.test',    'SPECIALIST'),
(5, 'garcia',    'demo1234', 'Dr. Elena Garcia',  'garcia@clinic.test',    'SPECIALIST');

-- 2. Specialties & specialists
INSERT INTO specialties (specialty_id, specialty_name, department_name) VALUES
(1, 'Dentistry',     'Dentistry'),
(2, 'Podiatry',      'Podiatry'),
(3, 'Physiotherapy', 'Rehabilitation');

INSERT INTO specialists (specialist_id, user_id, specialty_id, license_number, phone, payment_type, payment_rate) VALUES
(1, 3, 1, 'DEN-001', '600-100-001', 'PERCENTAGE',        60.00),
(2, 4, 2, 'POD-001', '600-100-002', 'PERCENTAGE',        60.00),
(3, 5, 3, 'PHY-001', '600-100-003', 'FIXED_PER_SESSION', 35.00);

-- 3. Shared patient records
INSERT INTO patients (patient_id, first_name, last_name, date_of_birth, phone, email, allergies) VALUES
(1, 'John', 'Smith', '1985-05-15', '600-000-001', 'john@example.com', 'Penicillin'),
(2, 'Mary', 'Jones', '1992-09-03', '600-000-002', 'mary@example.com', NULL);

-- 4. Medical cases (separate per specialty)
INSERT INTO medical_cases (case_id, patient_id, specialty_id, specialist_id, title, diagnosis, status, opened_date) VALUES
(1, 1, 1, 1, 'Molar cavities',     'Dental caries',       'IN_TREATMENT', '2026-11-21'),
(2, 1, 2, 2, 'Right heel pain',    'Plantar fasciitis',   'IN_TREATMENT', '2026-11-23'),
(3, 2, 3, 3, 'Shoulder stiffness', 'Rotator cuff strain', 'IN_TREATMENT', '2026-11-25'),
(4, 2, 1, 1, 'Cracked molar',      'Fractured tooth 36',  'IN_TREATMENT', '2026-12-01');

-- 5. Specialty-specific clinical records (1 per specialty)
INSERT INTO dental_records (case_id, visit_date, affected_teeth, treatment_type, pain_level, oral_hygiene, xray_taken, observations) VALUES
(1, '2026-11-21', '16, 17', 'Dental restoration', 4, 'Fair', TRUE, 'Two cavities on upper right molars.');

INSERT INTO podiatry_records (case_id, visit_date, affected_foot_area, treatment_type, gait_assessment, skin_condition, nail_condition, mobility, observations) VALUES
(2, '2026-11-23', 'Right heel', 'Physical therapy', 'Shortened right stride.', 'Normal', 'Normal', 'Painful', 'Heel pain while walking.');

INSERT INTO physio_records (case_id, visit_date, body_region, pain_level, range_of_motion, exercise_plan, observations) VALUES
(3, '2026-11-25', 'Left shoulder', 5, 'Abduction 110 deg', 'Daily wall-walk exercises.', 'Reduced shoulder mobility.');

-- 6. Treatment plans (ESTIMATED costs)
INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost, approval_status, approved_by) VALUES
(1, 'Dental restoration',   2, 200.00, 'APPROVED', 2),
(2, 'Foot therapy',         2, 140.00, 'APPROVED', 2),
(3, 'Shoulder physio',      2,  90.00, 'APPROVED', 2),
(4, 'Ceramic crown',        1, 300.00, 'PENDING',  NULL);

-- 7. Treatment sessions (ACTUAL costs)
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_performed, actual_cost, progress_notes) VALUES
(1, 1, '2026-11-25', 'Composite fillings, teeth 16-17', 180.00, 'Restorations completed.'),
(2, 2, '2026-11-28', 'Plantar therapy sessions',        120.00, 'Symptoms resolved.'),
(3, 3, '2026-11-27', 'Physio session 1',                 45.00, 'Mobility improving.'),
(3, 3, '2026-12-02', 'Physio session 2',                 45.00, 'Full mobility restored.');

-- 8. Complete finished cases & approve audits (fires trg_log_case_audit automatically)
UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-11-30',
    audit_status = 'APPROVED', approved_amount = 180.00, audited_by = 2, audited_at = '2026-12-04 10:00:00',
    audit_notes = 'Verified against session.'
WHERE case_id = 1;

UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-12-03',
    audit_status = 'APPROVED', approved_amount = 120.00, audited_by = 2, audited_at = '2026-12-05 11:00:00',
    audit_notes = 'Verified against session.'
WHERE case_id = 2;

UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-12-06', audit_status = 'PENDING',
    audit_notes = 'Ready for finance audit.'
WHERE case_id = 3;

-- 9. Case images
INSERT INTO case_images (case_id, file_name, file_path, category, description, uploaded_by) VALUES
(1, 'xray_teeth.png', 'uploads/xray_teeth.png', 'XRAY',  'Upper right molar X-ray', 3),
(2, 'foot_photo.png', 'uploads/foot_photo.png', 'PHOTO', 'Right heel assessment',   4);

-- 10. Appointments
INSERT INTO appointments (patient_id, specialist_id, case_id, room_name, appointment_date, start_time, end_time, appointment_type, status, reminder_method, reminder_sent) VALUES
(1, 1, 1, 'Dental Room 1', '2026-12-09', '09:00:00', '09:30:00', 'Follow-up',    'CONFIRMED', 'EMAIL', TRUE),
(2, 2, NULL, 'Podiatry Room', '2026-12-09', '10:30:00', '11:15:00', 'Consultation', 'CONFIRMED', 'EMAIL', FALSE),
(2, 3, 3, 'Physio Gym',    '2026-12-10', '11:00:00', '11:45:00', 'Follow-up',    'PENDING',   'SMS',   FALSE);

-- 11. Patient budgets
INSERT INTO budgets (patient_id, case_id, allocated_amount, approved_amount, status, effective_date, is_current, approved_by) VALUES
(1, NULL, 500.00, 500.00, 'APPROVED', '2026-11-18', TRUE, 2),
(2, NULL, 200.00, 200.00, 'APPROVED', '2026-11-24', TRUE, 2);

-- 12. Invoices & patient payments
INSERT INTO financial_transactions (case_id, transaction_type, amount, transaction_date, payment_method, recorded_by) VALUES
(1, 'INVOICE', 180.00, '2026-12-04', NULL,   2),
(2, 'INVOICE', 120.00, '2026-12-05', NULL,   2),
(1, 'PAYMENT', 180.00, '2026-12-05', 'CARD', 2),
(2, 'PAYMENT',  70.00, '2026-12-06', 'CASH', 2);

-- 13. Specialist payments (for completed & approved cases)
INSERT INTO specialist_payments (specialist_id, case_id, approved_case_amount, sessions_count, payment_amount, status, calculated_date, approved_by, payment_reference, paid_date) VALUES
(1, 1, 180.00, 1, 108.00, 'CALCULATED', '2026-12-05', NULL, NULL,      NULL),
(2, 2, 120.00, 1,  72.00, 'PAID',       '2026-12-05', 2,    'TRF-001', '2026-12-06');
