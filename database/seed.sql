-- =====================================================================
--  MEDICAL CENTER MANAGEMENT SYSTEM - SIMPLE SAMPLE DATA
-- =====================================================================
--  Run after schema.sql:
--      mysql -u root -p < database/schema.sql
--      mysql -u root -p < database/seed.sql
--
--  John Smith (patient_id = 1) matches the project's financial example:
--    Dental case (case 1)  : estimated 200, actual 180, specialist pay 108 (60%)
--    Podiatry case (case 2): estimated 140, actual 120, specialist pay  72 (60%)
--    Patient total         : budget 500, actual 300, remaining 200, paid 250, due 50
-- =====================================================================

USE medical_center;

-- 1. Staff accounts
INSERT INTO users (user_id, username, password, full_name, email, role) VALUES
(1, 'admin',     'demo1234', 'Alex Morgan',       'admin@medcenter.example',     'ADMIN'),
(2, 'reception', 'demo1234', 'Laura Reyes',       'reception@medcenter.example', 'RECEPTION'),
(3, 'brown',     'demo1234', 'Dr. Michael Brown', 'brown@medcenter.example',     'SPECIALIST'),
(4, 'wilson',    'demo1234', 'Dr. Sarah Wilson',  'wilson@medcenter.example',    'SPECIALIST'),
(5, 'garcia',    'demo1234', 'Dr. Elena Garcia',  'garcia@medcenter.example',    'SPECIALIST'),
(6, 'finance',   'demo1234', 'Frank Miller',      'finance@medcenter.example',   'FINANCE'),
(7, 'clark',     'demo1234', 'Dr. Emma Clark',    'clark@medcenter.example',     'SPECIALIST');

-- 2. Specialties
INSERT INTO specialties (specialty_id, specialty_name, department_name) VALUES
(1, 'Dentistry',     'Dentistry'),
(2, 'Podiatry',      'Podiatry'),
(3, 'Physiotherapy', 'Rehabilitation');

-- 3. Specialists and their payment rules
INSERT INTO specialists (specialist_id, user_id, specialty_id, license_number, phone, payment_type, payment_rate) VALUES
(1, 3, 1, 'DEN-28-10021', '+34 600 100 001', 'PERCENTAGE',        60.00), -- Dr. Brown (60% of approved case)
(2, 4, 2, 'POD-28-20034', '+34 600 100 002', 'PERCENTAGE',        60.00), -- Dr. Wilson (60% of approved case)
(3, 5, 3, 'PHY-28-30007', '+34 600 100 003', 'FIXED_PER_SESSION', 35.00), -- Dr. Garcia (€35 per session)
(4, 7, 1, 'DEN-28-10088', '+34 600 100 004', 'PERCENTAGE',        60.00); -- Dr. Clark (60% of approved case)

-- 4. Shared patient records
INSERT INTO patients (patient_id, first_name, last_name, date_of_birth, phone, email, address, emergency_contact, allergies, medical_notes, registration_date) VALUES
(1, 'John',   'Smith',  '1985-05-15', '+34 600 000 000', 'john@example.com',   'Madrid, Spain',      'Jane Smith (+34 600 000 001)',  'Penicillin', 'Sample patient with two specialties.', '2026-11-18'),
(2, 'Mary',   'Jones',  '1992-09-03', '+34 600 000 010', 'mary@example.com',   'Alcobendas, Madrid', 'Tom Jones (+34 600 000 011)',   NULL,         'No relevant medical history.',         '2026-11-21'),
(3, 'Peter',  'White',  '1978-01-22', '+34 600 000 020', 'peter@example.com',  'Getafe, Madrid',     'Anna White (+34 600 000 021)',  'Latex',      NULL,                                   '2026-11-27'),
(4, 'Carlos', 'Ruiz',   '1969-11-30', '+34 600 000 030', 'carlos@example.com', 'Madrid, Spain',      'Lucia Ruiz (+34 600 000 031)',  NULL,         NULL,                                   '2026-10-10'),
(5, 'Sofia',  'Martin', '2001-03-14', '+34 600 000 040', 'sofia@example.com',  'Leganes, Madrid',    'Pablo Martin (+34 600 000 041)', NULL,        NULL,                                   '2026-12-06');

-- 5. Medical cases (started as OPEN / IN_TREATMENT before sessions are added)
INSERT INTO medical_cases (case_id, patient_id, specialty_id, specialist_id, title, diagnosis, status, opened_date) VALUES
-- John Smith: Dental case
(1, 1, 1, 1, 'Caries on upper right molars', 'Dental caries on teeth 16 and 17', 'IN_TREATMENT', '2026-11-21'),
-- John Smith: Podiatry case
(2, 1, 2, 2, 'Heel pain, right foot',        'Plantar fasciitis',                'IN_TREATMENT', '2026-11-23'),
-- Mary Jones: Dental case (stays in treatment)
(3, 2, 1, 1, 'Crown on lower left molar',    'Fractured cusp on tooth 36',       'IN_TREATMENT', '2026-11-29'),
-- Mary Jones: Physiotherapy case
(4, 2, 3, 3, 'Shoulder mobility',            'Rotator cuff strain',              'IN_TREATMENT', '2026-11-24'),
-- Peter White: Podiatry case (open, plan exceeds his pending budget)
(5, 3, 2, 2, 'Ingrown toenail, left foot',   'Onychocryptosis, left hallux',     'OPEN',         '2026-12-05'),
-- Carlos Ruiz: Dental case
(6, 4, 1, 4, 'Scale and polish',             'Gingivitis',                       'IN_TREATMENT', '2026-10-15');

-- 6. Specialty-specific clinical records (organised separately by specialty)

-- Dentistry clinical records
INSERT INTO dental_records (case_id, visit_date, affected_teeth, treatment_type, pain_level, oral_hygiene, xray_taken, observations) VALUES
(1, '2026-11-21', '16, 17', 'Dental restoration', 4, 'Fair', TRUE,  'Two cavities detected on upper right molars. Composite restorations planned.'),
(3, '2026-11-29', '36',     'Crown',              6, 'Good', TRUE,  'Fracture of the distal cusp, vital tooth. Ceramic crown recommended.'),
(6, '2026-10-15', 'All',    'Cleaning',           1, 'Poor', FALSE, 'Generalised plaque and mild gingival inflammation.');

-- Podiatry clinical records
INSERT INTO podiatry_records (case_id, visit_date, affected_foot_area, treatment_type, gait_assessment, skin_condition, nail_condition, mobility, observations) VALUES
(2, '2026-11-23', 'Right heel and arch', 'Physical therapy', 'Shortened stance phase on the right side.', 'Normal',    'Normal',  'Painful', 'Heel pain during walking. Three therapy sessions proposed.'),
(5, '2026-12-05', 'Left big toe',        'Nail care',        'Normal gait.',                              'Infection', 'Ingrown', 'Painful', 'Inflammation at the lateral nail fold. Partial nail avulsion proposed.');

-- Physiotherapy clinical records
INSERT INTO physio_records (case_id, visit_date, body_region, pain_level, range_of_motion, exercise_plan, observations) VALUES
(4, '2026-11-24', 'Left shoulder', 5, 'Abduction 110 degrees', 'Pendulum and wall-walk exercises twice daily.', 'Reduced abduction of the left shoulder. Four sessions planned.');

-- 7. Treatment plans (ESTIMATED costs)
INSERT INTO treatment_plans (case_id, procedure_name, sessions_planned, estimated_cost, approval_status, approved_by, notes) VALUES
-- Case 1 (John Smith - Dental): total estimated = 200.00
(1, 'Examination and X-ray',           1,  40.00, 'APPROVED', 6, 'Within patient budget'),
(1, 'Dental restoration, teeth 16-17', 2, 140.00, 'APPROVED', 6, 'Within patient budget'),
(1, 'Follow-up review',                1,  20.00, 'APPROVED', 6, 'Within patient budget'),
-- Case 2 (John Smith - Podiatry): total estimated = 140.00
(2, 'Initial assessment',              1,  30.00, 'APPROVED', 6, 'Within patient budget'),
(2, 'Physical therapy sessions',       3,  90.00, 'APPROVED', 6, 'Within patient budget'),
(2, 'Follow-up review',                1,  20.00, 'APPROVED', 6, 'Within patient budget'),
-- Case 3 (Mary Jones - Dental): total estimated = 320.00
(3, 'Tooth preparation and impression', 1,  90.00, 'APPROVED', 6, NULL),
(3, 'Ceramic crown',                    1, 230.00, 'APPROVED', 6, NULL),
-- Case 4 (Mary Jones - Physio): total estimated = 160.00
(4, 'Physiotherapy sessions',          4, 160.00, 'APPROVED', 6, NULL),
-- Case 5 (Peter White - Podiatry): total estimated = 220.00 (waiting for approval)
(5, 'Partial nail avulsion',           1, 160.00, 'PENDING',  NULL, 'Awaiting budget approval'),
(5, 'Dressing changes',                2,  60.00, 'PENDING',  NULL, 'Awaiting budget approval'),
-- Case 6 (Carlos Ruiz - Dental): total estimated = 150.00
(6, 'Scale and polish',                2, 150.00, 'APPROVED', 6, NULL);

-- 8. Treatment sessions (ACTUAL delivered costs)
INSERT INTO treatment_sessions (case_id, specialist_id, session_date, procedure_performed, actual_cost, progress_notes) VALUES
-- Case 1 (John Smith - Dental): total actual = 180.00
(1, 1, '2026-11-21', 'Examination and X-ray',      40.00, 'Bitewing X-ray taken.'),
(1, 1, '2026-11-25', 'Restoration, tooth 16',      60.00, 'Composite filling placed.'),
(1, 1, '2026-11-28', 'Restoration, tooth 17',      60.00, 'Composite filling placed.'),
(1, 1, '2026-11-30', 'Follow-up review',           20.00, 'Both restorations stable, no pain.'),
-- Case 2 (John Smith - Podiatry): total actual = 120.00
(2, 2, '2026-11-23', 'Initial assessment',         30.00, 'Gait and pressure assessment completed.'),
(2, 2, '2026-11-26', 'Physical therapy session 1', 25.00, 'Stretching programme started.'),
(2, 2, '2026-11-29', 'Physical therapy session 2', 25.00, 'Pain reduced when walking.'),
(2, 2, '2026-12-01', 'Physical therapy session 3', 25.00, 'Good progress.'),
(2, 2, '2026-12-03', 'Follow-up review',           15.00, 'Symptoms resolved.'),
-- Case 3 (Mary Jones - Dental): partial actual = 95.00
(3, 1, '2026-12-02', 'Tooth preparation',          95.00, 'Temporary crown fitted.'),
-- Case 4 (Mary Jones - Physio): 4 sessions, total actual = 180.00
(4, 3, '2026-11-25', 'Physiotherapy session 1',    45.00, 'Baseline measurements.'),
(4, 3, '2026-11-28', 'Physiotherapy session 2',    45.00, 'Mobility improving.'),
(4, 3, '2026-12-02', 'Physiotherapy session 3',    45.00, 'Strength exercises added.'),
(4, 3, '2026-12-07', 'Physiotherapy session 4',    45.00, 'Full range of motion restored.'),
-- Case 6 (Carlos Ruiz - Dental): total actual = 150.00
(6, 4, '2026-10-18', 'Scale and polish, upper arch', 75.00, 'Completed without issue.'),
(6, 4, '2026-10-25', 'Scale and polish, lower arch', 75.00, 'Completed without issue.');

-- 8b. Complete finished cases and record cost audits
--     (Updating audit_status to APPROVED fires trg_log_case_audit automatically)
UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-11-30',
    audit_status = 'APPROVED', approved_amount = 180.00,
    audited_by = 6, audited_at = '2026-12-04 10:00:00',
    audit_notes = 'Actual cost 180 verified (20 below estimate).'
WHERE case_id = 1;

UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-12-03',
    audit_status = 'APPROVED', approved_amount = 120.00,
    audited_by = 6, audited_at = '2026-12-05 11:30:00',
    audit_notes = 'Actual cost 120 verified (20 below estimate).'
WHERE case_id = 2;

UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-12-07',
    audit_status = 'PENDING',
    audit_notes = 'Waiting for cost review.'
WHERE case_id = 4;

UPDATE medical_cases
SET status = 'COMPLETED', completed_date = '2026-10-25',
    audit_status = 'APPROVED', approved_amount = 150.00,
    audited_by = 6, audited_at = '2026-10-27 09:15:00',
    audit_notes = 'No variance between estimate and actual.'
WHERE case_id = 6;

-- 9. Case images and files (organised separately per case)
INSERT INTO case_images (case_id, file_name, file_path, category, description, uploaded_by) VALUES
(1, 'xray_upper_right.png',      'uploads/11111111-1111-4111-8111-111111111111', 'XRAY',  'Bitewing X-ray, upper right molars', 3),
(1, 'after_restoration.png',     'uploads/22222222-2222-4222-8222-222222222222', 'PHOTO', 'Photo after composite restoration',  3),
(2, 'right_foot_assessment.png', 'uploads/33333333-3333-4333-8333-333333333333', 'PHOTO', 'Right foot plantar assessment',      4);

-- 10. Appointments
INSERT INTO appointments (patient_id, specialist_id, case_id, room_name, appointment_date, start_time, end_time, appointment_type, status, reminder_method, reminder_sent, notes) VALUES
(1, 1, 1,    'Dental Room 1', '2026-11-21', '10:30:00', '11:15:00', 'Initial consultation', 'COMPLETED', 'EMAIL', TRUE,  'First dental visit'),
(1, 2, 2,    'Podiatry Room', '2026-11-23', '12:00:00', '12:40:00', 'Initial consultation', 'COMPLETED', 'EMAIL', TRUE,  'First podiatry visit'),
(1, 1, 1,    'Dental Room 1', '2026-12-09', '09:00:00', '09:30:00', 'Follow-up',            'CONFIRMED', 'EMAIL', TRUE,  'Final check-up'),
(2, 2, NULL, 'Podiatry Room', '2026-12-09', '10:30:00', '11:15:00', 'Initial consultation', 'CONFIRMED', 'EMAIL', FALSE, NULL),
(3, 1, NULL, 'Dental Room 1', '2026-12-09', '11:30:00', '12:15:00', 'Initial consultation', 'PENDING',   'EMAIL', FALSE, NULL),
(2, 3, 4,    'Physio Gym',    '2026-12-09', '16:00:00', '16:45:00', 'Follow-up',            'CONFIRMED', 'SMS',   FALSE, NULL),
(5, 1, NULL, 'Dental Room 1', '2026-12-10', '10:00:00', '10:45:00', 'Initial consultation', 'CONFIRMED', 'EMAIL', FALSE, NULL),
(2, 1, 3,    'Dental Room 2', '2026-12-11', '09:30:00', '10:30:00', 'Treatment session',    'CONFIRMED', 'EMAIL', FALSE, 'Final crown fitting');

-- 11. Patient budgets (case_id NULL) and case budgets (case_id set)
INSERT INTO budgets (patient_id, case_id, allocated_amount, approved_amount, status, effective_date, is_current, approved_by, notes) VALUES
(1, NULL, 500.00, 500.00, 'APPROVED', '2026-11-18', TRUE, 6,    'John Smith overall patient budget'),
(1, 1,    250.00, 200.00, 'APPROVED', '2026-11-22', TRUE, 6,    'Budget for Dental case'),
(1, 2,    200.00, 140.00, 'APPROVED', '2026-11-24', TRUE, 6,    'Budget for Podiatry case'),
(2, NULL, 600.00, 600.00, 'APPROVED', '2026-11-21', TRUE, 6,    'Mary Jones overall patient budget'),
(2, 3,    300.00, 300.00, 'APPROVED', '2026-11-30', TRUE, 6,    'Budget for Dental crown case'),
(3, NULL, 150.00, NULL,   'PENDING',  '2026-11-27', TRUE, NULL, 'Awaiting approval (estimated case cost is 220)'),
(4, NULL, 400.00, 400.00, 'APPROVED', '2026-10-10', TRUE, 6,    'Carlos Ruiz overall patient budget');

-- 12. Financial transactions (invoices and patient payments)
INSERT INTO financial_transactions (case_id, transaction_type, amount, transaction_date, payment_method, recorded_by, notes) VALUES
-- John Smith: invoiced 300 (180 + 120), paid 250 (100 + 80 + 70), outstanding 50
(1, 'INVOICE', 180.00, '2026-12-04', NULL,       6, 'Invoice for Dental case'),
(2, 'INVOICE', 120.00, '2026-12-05', NULL,       6, 'Invoice for Podiatry case'),
(1, 'PAYMENT', 100.00, '2026-12-04', 'CARD',     6, 'Part payment'),
(1, 'PAYMENT',  80.00, '2026-12-06', 'TRANSFER', 6, 'Balance for Dental case'),
(2, 'PAYMENT',  70.00, '2026-12-06', 'CASH',     6, 'Part payment for Podiatry case'),
-- Mary Jones: deposit on case 3
(3, 'PAYMENT', 100.00, '2026-12-02', 'CARD',     6, 'Deposit'),
-- Carlos Ruiz: invoiced 150, paid 150
(6, 'INVOICE', 150.00, '2026-10-27', NULL,       6, 'Invoice for Dental case'),
(6, 'PAYMENT', 150.00, '2026-10-30', 'CARD',     6, 'Paid in full');

-- 13. Specialist payments (only for COMPLETED and APPROVED cases)
INSERT INTO specialist_payments (specialist_id, case_id, approved_case_amount, sessions_count, payment_amount, status, calculated_date, approved_by, payment_reference, paid_date) VALUES
(1, 1, 180.00, 4, 108.00, 'CALCULATED', '2026-12-05', NULL, NULL,            NULL),         -- 60% of 180 = 108
(2, 2, 120.00, 5,  72.00, 'CALCULATED', '2026-12-05', NULL, NULL,            NULL),         -- 60% of 120 =  72
(4, 6, 150.00, 2,  90.00, 'PAID',       '2026-10-28', 6,    'TRF-2026-0042', '2026-11-04'); -- 60% of 150 =  90

-- 14. Additional audit log entry (the 3 case approvals above were logged automatically by trg_log_case_audit)
INSERT INTO cost_audit_log (case_id, patient_id, changed_by, action, old_amount, new_amount, notes) VALUES
(6, 4, 6, 'SPECIALIST_PAID', NULL, 90.00, 'Paid Dr. Emma Clark via TRF-2026-0042.');
