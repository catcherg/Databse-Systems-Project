-- =====================================================================
--  MEDICAL CENTER DATABASE - BAREBONES SAMPLE DATA
-- =====================================================================

USE medical_center;

-- 1. Specialties & staff
INSERT INTO specialties (specialty_id, name) VALUES
(1, 'Dentistry'),
(2, 'Podiatry'),
(3, 'Physiotherapy');

INSERT INTO staff (staff_id, full_name, role, specialty_id, payment_type, payment_rate) VALUES
(1, 'Laura Reyes',       'RECEPTION',  NULL, NULL,         NULL),
(2, 'Frank Miller',      'FINANCE',    NULL, NULL,         NULL),
(3, 'Dr. Michael Brown', 'SPECIALIST', 1,    'PERCENTAGE', 60.00),
(4, 'Dr. Sarah Wilson',  'SPECIALIST', 2,    'PERCENTAGE', 60.00),
(5, 'Dr. Elena Garcia',  'SPECIALIST', 3,    'FIXED',      35.00);

-- 2. Shared patient records
INSERT INTO patients (patient_id, first_name, last_name, date_of_birth, phone, email, allergies) VALUES
(1, 'John', 'Smith', '1985-05-15', '600-000-001', 'john@example.com', 'Penicillin'),
(2, 'Mary', 'Jones', '1992-09-03', '600-000-002', 'mary@example.com', NULL);

-- 3. Medical cases (separate per specialty)
INSERT INTO medical_cases (case_id, patient_id, specialty_id, specialist_id, title, diagnosis, status, opened_date) VALUES
(1, 1, 1, 3, 'Molar cavities',     'Dental caries',       'IN_TREATMENT', '2026-11-21'),
(2, 1, 2, 4, 'Right heel pain',    'Plantar fasciitis',   'IN_TREATMENT', '2026-11-23'),
(3, 2, 3, 5, 'Shoulder stiffness', 'Rotator cuff strain', 'IN_TREATMENT', '2026-11-25'),
(4, 2, 1, 3, 'Cracked molar',      'Fractured tooth 36',  'IN_TREATMENT', '2026-12-01');

-- 4. Specialty-specific clinical records
INSERT INTO dental_records (case_id, visit_date, affected_teeth, treatment_type, notes) VALUES
(1, '2026-11-21', '16, 17', 'Restoration', 'Two cavities on upper right molars.');

INSERT INTO podiatry_records (case_id, visit_date, foot_area, treatment_type, notes) VALUES
(2, '2026-11-23', 'Right heel', 'Physical therapy', 'Heel pain while walking.');

INSERT INTO physio_records (case_id, visit_date, body_area, exercise_plan, notes) VALUES
(3, '2026-11-25', 'Left shoulder', 'Daily stretching', 'Reduced shoulder mobility.');

-- 5. Treatment plans (estimated costs)
INSERT INTO treatment_plans (case_id, procedure_name, estimated_cost, approved) VALUES
(1, 'Dental restoration', 200.00, TRUE),
(2, 'Foot therapy',       140.00, TRUE),
(3, 'Shoulder physio',     90.00, TRUE),
(4, 'Ceramic crown',      300.00, FALSE);

-- 6. Delivered sessions (actual costs)
INSERT INTO treatment_sessions (case_id, session_date, procedure_done, actual_cost, notes) VALUES
(1, '2026-11-25', 'Composite fillings', 180.00, 'Completed.'),
(2, '2026-11-28', 'Plantar therapy',    120.00, 'Pain resolved.'),
(3, '2026-11-27', 'Physio session 1',    45.00, 'Improving.'),
(3, '2026-12-02', 'Physio session 2',    45.00, 'Full mobility.');

-- 7. Complete finished cases & approve costs (fires trg_log_cost_audit automatically)
UPDATE medical_cases SET status = 'COMPLETED', audit_status = 'APPROVED', approved_amount = 180.00 WHERE case_id = 1;
UPDATE medical_cases SET status = 'COMPLETED', audit_status = 'APPROVED', approved_amount = 120.00 WHERE case_id = 2;
UPDATE medical_cases SET status = 'COMPLETED', audit_status = 'PENDING'                            WHERE case_id = 3;

-- 8. Case images
INSERT INTO case_images (case_id, file_name, category, description, uploaded_date) VALUES
(1, 'xray_teeth.png', 'XRAY',  'Upper molar X-ray', '2026-11-21'),
(2, 'foot_photo.png', 'PHOTO', 'Right heel photo',  '2026-11-23');

-- 9. Appointments
INSERT INTO appointments (patient_id, specialist_id, room, appointment_date, start_time, end_time, status) VALUES
(1, 3, 'Dental Room 1', '2026-12-09', '09:00:00', '09:30:00', 'CONFIRMED'),
(2, 4, 'Podiatry Room', '2026-12-09', '10:30:00', '11:15:00', 'CONFIRMED'),
(2, 5, 'Physio Gym',    '2026-12-10', '11:00:00', '11:45:00', 'PENDING');

-- 10. Budgets & patient payments
INSERT INTO budgets (patient_id, amount, status) VALUES
(1, 500.00, 'APPROVED'),
(2, 200.00, 'APPROVED');

INSERT INTO patient_payments (case_id, amount, payment_date, method) VALUES
(1, 180.00, '2026-12-05', 'CARD'),
(2,  70.00, '2026-12-06', 'CASH');

-- 11. Specialist payments (for completed & approved cases)
INSERT INTO specialist_payments (specialist_id, case_id, amount, status, paid_date) VALUES
(3, 1, 108.00, 'CALCULATED', NULL),
(4, 2,  72.00, 'PAID',       '2026-12-06');
