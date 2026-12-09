-- =====================================================================
--  MEDICAL CENTER MANAGEMENT SYSTEM - BAREBONES SAMPLE DATA
-- =====================================================================
--  John Smith (patient_id = 1) matches Appendices A-F of the brief:
--    Dental case 1  : estimated 200, actual 180, payment 108 (60%)
--    Podiatry case 2: estimated 140, actual 120, payment  72 (60%)
--    Patient summary: budget 500, actual 300, remaining 200, paid 250, due 50
-- =====================================================================

USE medical_center;

-- 1. Users (all 4 roles from Section 3)
INSERT INTO users (user_id, username, password, full_name, email, role) VALUES
(1, 'admin',     'demo1234', 'Alex Morgan',       'admin@clinic.test',     'SYSADMIN'),
(2, 'reception', 'demo1234', 'Laura Reyes',       'reception@clinic.test', 'RECEPTION'),
(3, 'finance',   'demo1234', 'Frank Miller',      'finance@clinic.test',   'FINANCE'),
(4, 'brown',     'demo1234', 'Dr. Michael Brown', 'brown@clinic.test',     'SPECIALIST'),
(5, 'wilson',    'demo1234', 'Dr. Sarah Wilson',  'wilson@clinic.test',    'SPECIALIST'),
(6, 'garcia',    'demo1234', 'Dr. Elena Garcia',  'garcia@clinic.test',    'SPECIALIST');

-- 2. Departments, specialties & specialists (percentage and fixed-fee rules)
INSERT INTO specialties (specialty_id, department_name, specialty_name, description) VALUES
(1, 'Dentistry',      'Dentistry',     'Dental care and oral health'),
(2, 'Podiatry',       'Podiatry',      'Foot and ankle care'),
(3, 'Rehabilitation', 'Physiotherapy', 'Movement and physical therapy');

INSERT INTO specialists (specialist_id, user_id, specialty_id, license_number, payment_type, payment_rate) VALUES
(1, 4, 1, 'DEN-001', 'PERCENTAGE', 60.00),
(2, 5, 2, 'POD-001', 'PERCENTAGE', 60.00),
(3, 6, 3, 'PHY-001', 'FIXED',      35.00);

-- 3. Shared patient records (Appendix A)
INSERT INTO patients (patient_id, first_name, last_name, date_of_birth, phone, email, address, emergency_contact, allergies, medical_notes, registration_date) VALUES
(1, 'John', 'Smith', '1985-05-15', '+34 600 000 000', 'john@example.com', 'Madrid, Spain',      'Jane Smith', 'Penicillin', 'Sample patient with two specialties.', '2026-11-17'),
(2, 'Mary', 'Jones', '1992-09-03', '+34 600 000 010', 'mary@example.com', 'Alcobendas, Madrid', 'Tom Jones',  NULL,         'No relevant medical history.',         '2026-11-21');

-- 4. Medical cases (separate per specialty)
INSERT INTO medical_cases (case_id, patient_id, specialty_id, specialist_id, title, diagnosis, status, opened_date) VALUES
(1, 1, 1, 1, 'Upper molar caries', 'Dental caries',       'IN_TREATMENT', '2026-11-20'),
(2, 1, 2, 2, 'Right heel pain',    'Plantar fasciitis',   'IN_TREATMENT', '2026-11-22'),
(3, 2, 3, 3, 'Shoulder stiffness', 'Rotator cuff strain', 'IN_TREATMENT', '2026-11-25'),
(4, 2, 1, 1, 'Cracked molar',      'Fractured tooth 36',  'IN_TREATMENT', '2026-12-01');

-- 5. Specialty-specific clinical records (Appendices C & D + Physio)
INSERT INTO dental_records (case_id, visit_date, affected_teeth, treatment_type, observations, doctors_notes) VALUES
(1, '2026-11-20', '16, 17', 'Dental restoration', 'Two cavities detected.', 'Two restoration procedures proposed.');

INSERT INTO podiatry_records (case_id, visit_date, affected_area, treatment_type, gait_notes, skin_condition, nail_condition, mobility, observations, doctors_notes) VALUES
(2, '2026-11-22', 'Right foot', 'Physical therapy', 'Shortened right stride.', 'Normal', 'Normal', 'Painful', 'Heel pain during walking.', 'Three sessions proposed.');

INSERT INTO physio_records (case_id, visit_date, body_area, range_of_motion, exercise_plan, observations, doctors_notes) VALUES
(3, '2026-11-25', 'Left shoulder', 'Abduction 110 deg', 'Daily stretching', 'Reduced shoulder mobility.', 'Two sessions planned.');

-- 6. Treatment plans (estimated costs)
INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost, approval_status, approved_by) VALUES
(1, 'Exam, X-ray, restoration, follow-up', 2, 200.00, 'APPROVED', 3),
(2, 'Assessment, foot therapy, follow-up', 3, 140.00, 'APPROVED', 3),
(3, 'Shoulder physiotherapy sessions',     2,  90.00, 'APPROVED', 3),
(4, 'Ceramic crown',                       1, 300.00, 'PENDING',  NULL);

-- 7. Delivered treatment sessions (actual costs)
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_done, actual_cost, progress_notes) VALUES
(1, 1, '2026-11-24', 'Composite restorations, teeth 16-17', 180.00, 'Both teeth restored.'),
(2, 2, '2026-11-28', 'Plantar therapy sessions',            120.00, 'Symptoms resolved.'),
(3, 3, '2026-11-27', 'Physio session 1',                     45.00, 'Mobility improving.'),
(3, 3, '2026-12-02', 'Physio session 2',                     45.00, 'Full mobility restored.');

-- 8. Complete finished cases & audit costs (fires trg_log_cost_audit automatically)
UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-11-25',
    variance_explanation = 'Less restorative material needed (-20).',
    audit_status = 'APPROVED', approved_amount = 180.00, audited_by = 3,
    audited_at = '2026-11-25 14:00:00', audit_notes = 'Costs verified.'
WHERE case_id = 1;

UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-11-29',
    variance_explanation = 'Follow-up discounted (-20).',
    audit_status = 'APPROVED', approved_amount = 120.00, audited_by = 3,
    audited_at = '2026-11-30 10:00:00', audit_notes = 'Costs verified.'
WHERE case_id = 2;

UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-12-02',
    audit_status = 'PENDING', audit_notes = 'Waiting for finance audit.'
WHERE case_id = 3;

-- 9. Attachments (images/documents with date, description, uploader)
INSERT INTO attachments (case_id, file_name, file_path, file_type, description, uploaded_by) VALUES
(1, 'xray_teeth.png', 'uploads/xray_teeth.png', 'XRAY',  'Upper right molar X-ray', 4),
(2, 'foot_photo.png', 'uploads/foot_photo.png', 'PHOTO', 'Right foot assessment',   5);

-- 10. Appointments & reminders (Appendix B & H)
INSERT INTO appointments (patient_id, specialist_id, case_id, room, appointment_date, start_time, duration_minutes, end_time, appointment_type, status, reminder_method, reminder_hours_before, reminder_status, reminder_sent_at) VALUES
(1, 1, 1,    'Dental Room 1', '2026-12-09', '09:00:00', 45, '09:45:00', 'Follow-up',            'CONFIRMED', 'EMAIL', 24, 'SENT',    '2026-12-08 09:00:00'),
(2, 2, NULL, 'Podiatry Room', '2026-12-09', '10:30:00', 45, '11:15:00', 'Initial consultation', 'CONFIRMED', 'EMAIL', 24, 'PENDING', NULL),
(2, 3, 3,    'Physio Gym',    '2026-12-10', '11:00:00', 45, '11:45:00', 'Follow-up',            'PENDING',   'SMS',   12, 'PENDING', NULL);

-- 11. Budgets (patient-level and case-level, Appendices C, D, E)
INSERT INTO budgets (patient_id, case_id, allocated_amount, approved_amount, status, effective_from, approved_by, notes) VALUES
(1, NULL, 500.00, 500.00, 'APPROVED', '2026-11-17', 3, 'John Smith overall budget'),
(1, 1,    250.00, 200.00, 'APPROVED', '2026-11-20', 3, 'Dental case budget'),
(1, 2,    200.00, 140.00, 'APPROVED', '2026-11-22', 3, 'Podiatry case budget'),
(2, NULL, 200.00, 200.00, 'APPROVED', '2026-11-21', 3, 'Mary Jones overall budget');

-- 12. Financial transactions: distinct INVOICE and PAYMENT rows (Appendix E)
INSERT INTO financial_transactions (case_id, reference_code, transaction_type, amount, transaction_date, payment_method, status, recorded_by) VALUES
(1, 'INV-0001', 'INVOICE', 180.00, '2026-11-25', NULL,   'POSTED', 3),
(2, 'INV-0002', 'INVOICE', 120.00, '2026-11-30', NULL,   'POSTED', 3),
(1, 'PAY-0001', 'PAYMENT', 180.00, '2026-11-26', 'CARD', 'POSTED', 3),
(2, 'PAY-0002', 'PAYMENT',  70.00, '2026-12-01', 'CASH', 'POSTED', 3);

-- 13. Specialist payments (Appendix F: 60% of 180 = 108, 60% of 120 = 72)
INSERT INTO specialist_payments (specialist_id, case_id, calculation_basis, rate_used, eligible_amount, sessions_count, amount, status, calculation_date, approved_by, payment_reference, paid_date) VALUES
(1, 1, 'PERCENTAGE', 60.00, 180.00, 1, 108.00, 'CALCULATED', '2026-11-26', NULL, NULL,            NULL),
(2, 2, 'PERCENTAGE', 60.00, 120.00, 1,  72.00, 'PAID',       '2026-12-01', 3,    'TRF-2026-0001', '2026-12-02');
