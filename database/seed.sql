-- =====================================================================
--  MEDICAL CENTER MANAGEMENT SYSTEM  -  SAMPLE DATA
-- =====================================================================
--  Fictional data only. Dates are relative to the day this file is
--  loaded, so "today's appointments" always has content.
--
--  John Smith (PAT-0001) reproduces the figures of the project brief:
--    Appendix C/D : DEN-001 estimate 200, POD-001 estimate 140
--    Appendix E   : budget 500, actual 300, remaining 200, paid 250, due 50
--    Appendix F   : specialist payments 108 (Dr. Brown) and 72 (Dr. Wilson)
--
--  Every demo account uses the password:  demo1234
-- =====================================================================

SET NAMES utf8mb4;
SET @app_user_id = NULL;
SET @pw = 'pbkdf2:sha256:600000$qGSRQmZyOBRkKpCG$02002a13d1452b79b48d47d5e8d828deff8c88b3d8850ad4f36a54c37d030c22';
SET @today = CURDATE();

-- ---------- Roles and permissions -------------------------------------

INSERT INTO role (role_id, code, name, description) VALUES
 (1, 'SYSADMIN',   'System Administrator',         'User accounts, roles, permissions, configuration, access policies'),
 (2, 'RECEPTION',  'Administrator / Receptionist', 'Patient registration, appointments, reminders, departments and specialists'),
 (3, 'SPECIALIST', 'Specialist',                   'Dentist, podiatrist or other specialist: clinical cases of their own specialty'),
 (4, 'FINANCE',    'Finance / Accountant',         'Payments, cost audits, budgets, specialist payments, financial reports');

INSERT INTO permission (code, description) VALUES
 ('patient.view',       'Search and view patient administrative records'),
 ('patient.create',     'Register new patients'),
 ('patient.edit',       'Edit personal and contact details'),
 ('patient.medical',    'View and edit general medical information'),
 ('case.clinical',      'Create and maintain own clinical cases'),
 ('appointment.view',   'View appointments'),
 ('appointment.manage', 'Create, reschedule and cancel appointments'),
 ('reminder.manage',    'Configure and send appointment reminders'),
 ('org.manage',         'Maintain departments, specialties, clinical templates, specialists, rooms'),
 ('budget.view',        'View budgets and financial summaries'),
 ('budget.manage',      'Record patient and case budgets'),
 ('budget.approve',     'Approve budgets and treatment plans'),
 ('finance.view',       'View case costs and transactions'),
 ('finance.record',     'Record invoices, payments and refunds'),
 ('finance.audit',      'Audit the costs of completed cases'),
 ('payment.calculate',  'Calculate specialist payments'),
 ('payment.approve',    'Approve specialist payments and mark them paid'),
 ('payment.rules',      'Configure specialist payment rules'),
 ('report.view',        'Generate reports'),
 ('audit.view',         'View the audit trail'),
 ('user.manage',        'Manage user accounts'),
 ('role.manage',        'Manage roles and permissions'),
 ('setting.manage',     'Change system configuration'),
 ('lock.override',      'Force-release patient record locks');

INSERT INTO role_permission (role_id, permission_id)
SELECT 1, permission_id FROM permission
 WHERE code IN ('user.manage','role.manage','setting.manage','audit.view','lock.override','org.manage');

INSERT INTO role_permission (role_id, permission_id)
SELECT 2, permission_id FROM permission
 WHERE code IN ('patient.view','patient.create','patient.edit','patient.medical',
                'appointment.view','appointment.manage','reminder.manage','org.manage',
                'budget.view','budget.manage','budget.approve','report.view');

INSERT INTO role_permission (role_id, permission_id)
SELECT 3, permission_id FROM permission
 WHERE code IN ('patient.view','patient.medical','case.clinical','appointment.view','budget.view');

INSERT INTO role_permission (role_id, permission_id)
SELECT 4, permission_id FROM permission
 WHERE code IN ('patient.view','budget.view','budget.approve','finance.view','finance.record',
                'finance.audit','payment.calculate','payment.approve','payment.rules',
                'report.view','audit.view');

-- ---------- Users ------------------------------------------------------

INSERT INTO app_user (user_id, username, password_hash, full_name, email, role_id) VALUES
 (1, 'admin',     @pw, 'Alex Morgan',        'admin@medcenter.example',     1),
 (2, 'reception', @pw, 'Laura Reyes',        'reception@medcenter.example', 2),
 (3, 'brown',     @pw, 'Dr. Michael Brown',  'brown@medcenter.example',     3),
 (4, 'wilson',    @pw, 'Dr. Sarah Wilson',   'wilson@medcenter.example',    3),
 (5, 'garcia',    @pw, 'Dr. Elena Garcia',   'garcia@medcenter.example',    3),
 (6, 'finance',   @pw, 'Frank Miller',       'finance@medcenter.example',   4),
 (7, 'clark',     @pw, 'Dr. Emma Clark',     'clark@medcenter.example',     3);

-- ---------- Settings ---------------------------------------------------

INSERT INTO system_setting (setting_key, setting_value, description) VALUES
 ('center_name',             'Medical Center', 'Name shown in the header and in reminders'),
 ('lock_timeout_minutes',    '15',    'Minutes before an idle patient-record lock expires'),
 ('default_reminder_method', 'EMAIL', 'Default reminder channel for new appointments (EMAIL, SMS or NONE)'),
 ('default_reminder_hours',  '24',    'Default number of hours before an appointment to send the reminder'),
 ('session_timeout_minutes', '30',    'Minutes of inactivity before a user is signed out');

-- ---------- Departments, specialties, clinical templates ---------------

INSERT INTO department (department_id, name, description) VALUES
 (1, 'Dentistry',      'Dental care and oral health'),
 (2, 'Podiatry',       'Foot and ankle care'),
 (3, 'Rehabilitation', 'Physiotherapy and recovery');

INSERT INTO specialty (specialty_id, department_id, name, code_prefix, description) VALUES
 (1, 1, 'Dentistry',     'DEN', 'General dentistry'),
 (2, 2, 'Podiatry',      'POD', 'Assessment and treatment of the foot'),
 (3, 3, 'Physiotherapy', 'PHY', 'Movement and physical rehabilitation');

-- Dental clinical sheet (Appendix C)
INSERT INTO template_field (specialty_id, field_key, label, field_type, options, is_required, sort_order) VALUES
 (1, 'affected_teeth', 'Affected teeth',  'TOOTH_CHART', NULL, 0, 10),
 (1, 'treatment_type', 'Treatment type',  'SELECT', 'Dental restoration|Extraction|Root canal|Cleaning|Crown|Orthodontics|Other', 1, 20),
 (1, 'pain_level',     'Pain level (0-10)', 'NUMBER', NULL, 0, 30),
 (1, 'oral_hygiene',   'Oral hygiene',    'SELECT', 'Good|Fair|Poor', 0, 40),
 (1, 'xray_taken',     'X-ray taken',     'CHECKBOX', NULL, 0, 50);

-- Podiatry clinical sheet (Appendix D)
INSERT INTO template_field (specialty_id, field_key, label, field_type, options, is_required, sort_order) VALUES
 (2, 'affected_area',  'Affected area',   'FOOT_CHART', NULL, 0, 10),
 (2, 'treatment_type', 'Treatment type',  'SELECT', 'Physical therapy|Orthotics|Nail care|Wound care|Surgical referral|Other', 1, 20),
 (2, 'gait',           'Gait assessment', 'TEXTAREA', NULL, 0, 30),
 (2, 'skin_condition', 'Skin condition',  'SELECT', 'Normal|Dry|Callus|Ulcer|Infection', 0, 40),
 (2, 'nail_condition', 'Nail condition',  'SELECT', 'Normal|Ingrown|Fungal|Thickened', 0, 50),
 (2, 'mobility',       'Mobility',        'SELECT', 'Full|Reduced|Painful|Needs aid', 0, 60),
 (2, 'pressure_points','Pressure points', 'TEXT', NULL, 0, 70);

-- A third specialty shows that new forms need data, not new tables
INSERT INTO template_field (specialty_id, field_key, label, field_type, options, is_required, sort_order) VALUES
 (3, 'body_region',     'Body region',     'SELECT', 'Neck|Shoulder|Back|Hip|Knee|Ankle|Other', 1, 10),
 (3, 'pain_scale',      'Pain scale (0-10)', 'NUMBER', NULL, 0, 20),
 (3, 'range_of_motion', 'Range of motion', 'TEXT', NULL, 0, 30),
 (3, 'exercise_plan',   'Home exercise plan', 'TEXTAREA', NULL, 0, 40);

-- ---------- Payment rules, specialists, rooms --------------------------

INSERT INTO payment_rule (rule_id, name, rule_type, rate_percent, fixed_fee) VALUES
 (1, 'Standard: 60% of eligible case amount', 'PERCENTAGE',          60.00, NULL),
 (2, 'Fixed: 35.00 per delivered session',    'FIXED_PER_PROCEDURE', NULL,  35.00),
 (3, 'Senior: 70% of eligible case amount',   'PERCENTAGE',          70.00, NULL);

INSERT INTO specialist (specialist_id, user_id, specialty_id, license_number, phone, payment_rule_id) VALUES
 (1, 3, 1, 'DEN-28-10021', '+34 600 100 001', 1),   -- Dr. Brown, dentist
 (2, 4, 2, 'POD-28-20034', '+34 600 100 002', 1),   -- Dr. Wilson, podiatrist
 (3, 5, 3, 'PHY-28-30007', '+34 600 100 003', 2),   -- Dr. Garcia, physiotherapist
 (4, 7, 1, 'DEN-28-10088', '+34 600 100 004', 1);   -- Dr. Clark, dentist

INSERT INTO room (room_id, name, department_id) VALUES
 (1, 'Dental Room 1', 1),
 (2, 'Dental Room 2', 1),
 (3, 'Podiatry Room', 2),
 (4, 'Physio Gym',    3);

-- ---------- Patients (registered by the receptionist) ------------------

SET @app_user_id = 2;

INSERT INTO patient (patient_id, registration_date, first_name, last_name, date_of_birth, phone, email,
                     address, emergency_contact_name, emergency_contact_phone, allergies, medical_notes, created_by) VALUES
 (1, @today - INTERVAL 21 DAY, 'John',   'Smith',  '1985-05-15', '+34 600 000 000', 'john@example.com',
     'Madrid, Spain', 'Jane Smith', '+34 600 000 001', 'Penicillin (sample)', 'Relevant medical history / notes (sample data).', 2),
 (2, @today - INTERVAL 18 DAY, 'Mary',   'Jones',  '1992-09-03', '+34 600 000 010', 'mary@example.com',
     'Alcobendas, Madrid', 'Tom Jones', '+34 600 000 011', NULL, 'No relevant history (sample data).', 2),
 (3, @today - INTERVAL 12 DAY, 'Peter',  'White',  '1978-01-22', '+34 600 000 020', 'peter@example.com',
     'Getafe, Madrid', 'Anna White', '+34 600 000 021', 'Latex (sample)', NULL, 2),
 (4, @today - INTERVAL 60 DAY, 'Carlos', 'Ruiz',   '1969-11-30', '+34 600 000 030', 'carlos@example.com',
     'Madrid, Spain', 'Lucia Ruiz', '+34 600 000 031', NULL, NULL, 2),
 (5, @today - INTERVAL 3 DAY,  'Sofia',  'Martin', '2001-03-14', '+34 600 000 040', 'sofia@example.com',
     'Leganes, Madrid', 'Pablo Martin', '+34 600 000 041', NULL, NULL, 2),
 (6, @today - INTERVAL 2 DAY,  'Liam',   'Murphy', '1996-07-08', '+34 600 000 050', NULL,
     'Madrid, Spain', 'Erin Murphy', '+34 600 000 051', NULL, 'Prefers SMS contact (sample data).', 2);

-- Overall patient budgets
INSERT INTO budget (patient_id, case_id, allocated_amount, approved_amount, status, effective_from, notes, created_by, decided_by, decided_at) VALUES
 (1, NULL, 500.00, 500.00, 'APPROVED', @today - INTERVAL 21 DAY, 'Initial patient budget', 2, 6, NOW() - INTERVAL 20 DAY),
 (2, NULL, 600.00, 600.00, 'APPROVED', @today - INTERVAL 18 DAY, 'Initial patient budget', 2, 6, NOW() - INTERVAL 17 DAY),
 (3, NULL, 150.00, NULL,   'PENDING',  @today - INTERVAL 12 DAY, 'Awaiting approval',      2, NULL, NULL),
 (4, NULL, 400.00, 400.00, 'APPROVED', @today - INTERVAL 60 DAY, 'Initial patient budget', 2, 6, NOW() - INTERVAL 59 DAY);

-- =====================================================================
--  JOHN SMITH - two cases, two specialists (the brief's scenario)
-- =====================================================================

-- ---- DEN-001 : Dr. Brown ---------------------------------------------
SET @app_user_id = 3;

INSERT INTO medical_case (case_id, patient_id, specialty_id, responsible_specialist_id, title, diagnosis, status, opened_date, created_by)
VALUES (1, 1, 1, 1, 'Caries on upper right molars', 'Dental caries (illustrative)', 'IN_TREATMENT', @today - INTERVAL 18 DAY, 3);

INSERT INTO clinical_record (record_id, case_id, visit_date, observations, notes, recorded_by)
VALUES (1, 1, @today - INTERVAL 18 DAY, 'Two cavities detected (sample note).', 'Sample note: two restoration procedures proposed.', 3);
INSERT INTO clinical_record_value (record_id, field_id, value_text)
SELECT 1, field_id, CASE field_key WHEN 'affected_teeth' THEN '16,17'
                                   WHEN 'treatment_type' THEN 'Dental restoration'
                                   WHEN 'pain_level'     THEN '4'
                                   WHEN 'oral_hygiene'   THEN 'Fair'
                                   WHEN 'xray_taken'     THEN 'Yes' END
  FROM template_field WHERE specialty_id = 1;

INSERT INTO treatment_plan (plan_id, case_id, summary, approval_status, proposed_at, created_by)
VALUES (1, 1, 'Examination/X-ray; restoration; follow-up', 'PROPOSED', NOW() - INTERVAL 18 DAY, 3);
INSERT INTO treatment_plan_item (item_id, plan_id, procedure_name, sessions_planned, estimated_cost) VALUES
 (1, 1, 'Examination and X-ray',          1,  40.00),
 (2, 1, 'Dental restoration, teeth 16-17', 2, 140.00),
 (3, 1, 'Follow-up review',               1,  20.00);

INSERT INTO attachment (case_id, stored_name, original_name, mime_type, size_bytes, category, description, uploaded_by, uploaded_at) VALUES
 (1, '11111111-1111-4111-8111-111111111111', 'xray_upper_right.png', 'image/png', 9574, 'XRAY',  'Bitewing X-ray, upper right (sample image)', 3, NOW() - INTERVAL 18 DAY),
 (1, '22222222-2222-4222-8222-222222222222', 'after_restoration.png', 'image/png', 8783, 'PHOTO', 'After restoration (sample image)',           3, NOW() - INTERVAL 9 DAY);

-- administration approves the plan and sets the case budget
SET @app_user_id = 6;
UPDATE treatment_plan SET approval_status = 'APPROVED', decided_by = 6, decided_at = NOW() - INTERVAL 17 DAY,
       decision_notes = 'Within patient budget' WHERE plan_id = 1;
INSERT INTO budget (patient_id, case_id, allocated_amount, approved_amount, status, effective_from, notes, created_by, decided_by, decided_at)
VALUES (1, 1, 250.00, 200.00, 'APPROVED', @today - INTERVAL 17 DAY, 'Case budget DEN-001', 2, 6, NOW() - INTERVAL 17 DAY);

-- treatment delivered: actual costs
SET @app_user_id = 3;
INSERT INTO treatment_session (case_id, plan_item_id, session_date, procedure_performed, progress_notes, actual_cost, performed_by) VALUES
 (1, 1, @today - INTERVAL 18 DAY, 'Examination and X-ray',   'Bitewing X-ray taken.',              40.00, 1),
 (1, 2, @today - INTERVAL 14 DAY, 'Restoration, tooth 16',   'Composite filling placed.',          60.00, 1),
 (1, 2, @today - INTERVAL 11 DAY, 'Restoration, tooth 17',   'Composite filling placed.',          60.00, 1),
 (1, 3, @today - INTERVAL 9 DAY,  'Follow-up review',        'Both restorations stable, no pain.', 20.00, 1);

UPDATE medical_case SET status = 'COMPLETED', completed_date = @today - INTERVAL 9 DAY, audit_status = 'PENDING',
       variance_explanation = 'Restorations needed less material than estimated.' WHERE case_id = 1;

-- ---- POD-001 : Dr. Wilson --------------------------------------------
SET @app_user_id = 4;

INSERT INTO medical_case (case_id, patient_id, specialty_id, responsible_specialist_id, title, diagnosis, status, opened_date, created_by)
VALUES (2, 1, 2, 2, 'Heel pain, right foot', 'Plantar fasciitis (illustrative)', 'IN_TREATMENT', @today - INTERVAL 16 DAY, 4);

INSERT INTO clinical_record (record_id, case_id, visit_date, observations, notes, recorded_by)
VALUES (2, 2, @today - INTERVAL 16 DAY, 'Heel pain during walking (sample note).', 'Sample note: three sessions proposed.', 4);
INSERT INTO clinical_record_value (record_id, field_id, value_text)
SELECT 2, field_id, CASE field_key WHEN 'affected_area'   THEN 'R-heel,R-arch'
                                   WHEN 'treatment_type'  THEN 'Physical therapy'
                                   WHEN 'gait'            THEN 'Shortened stance phase on the right side.'
                                   WHEN 'skin_condition'  THEN 'Normal'
                                   WHEN 'nail_condition'  THEN 'Normal'
                                   WHEN 'mobility'        THEN 'Painful'
                                   WHEN 'pressure_points' THEN 'Medial heel' END
  FROM template_field WHERE specialty_id = 2;

INSERT INTO treatment_plan (plan_id, case_id, summary, approval_status, proposed_at, created_by)
VALUES (2, 2, 'Initial assessment; therapy; follow-up', 'PROPOSED', NOW() - INTERVAL 16 DAY, 4);
INSERT INTO treatment_plan_item (item_id, plan_id, procedure_name, sessions_planned, estimated_cost) VALUES
 (4, 2, 'Initial assessment',        1, 30.00),
 (5, 2, 'Physical therapy session',  3, 90.00),
 (6, 2, 'Follow-up review',          1, 20.00);

INSERT INTO attachment (case_id, stored_name, original_name, mime_type, size_bytes, category, description, uploaded_by, uploaded_at) VALUES
 (2, '33333333-3333-4333-8333-333333333333', 'right_foot_assessment.png', 'image/png', 11079, 'PHOTO', 'Right foot assessment (sample image)', 4, NOW() - INTERVAL 16 DAY);

SET @app_user_id = 6;
UPDATE treatment_plan SET approval_status = 'APPROVED', decided_by = 6, decided_at = NOW() - INTERVAL 15 DAY,
       decision_notes = 'Within patient budget' WHERE plan_id = 2;
INSERT INTO budget (patient_id, case_id, allocated_amount, approved_amount, status, effective_from, notes, created_by, decided_by, decided_at)
VALUES (1, 2, 200.00, 140.00, 'APPROVED', @today - INTERVAL 15 DAY, 'Case budget POD-001', 2, 6, NOW() - INTERVAL 15 DAY);

SET @app_user_id = 4;
INSERT INTO treatment_session (case_id, plan_item_id, session_date, procedure_performed, progress_notes, actual_cost, performed_by) VALUES
 (2, 4, @today - INTERVAL 16 DAY, 'Initial assessment',        'Gait and pressure assessment.',   30.00, 2),
 (2, 5, @today - INTERVAL 13 DAY, 'Physical therapy session 1', 'Stretching programme started.',  25.00, 2),
 (2, 5, @today - INTERVAL 10 DAY, 'Physical therapy session 2', 'Pain reduced when walking.',     25.00, 2),
 (2, 5, @today - INTERVAL 8 DAY,  'Physical therapy session 3', 'Good progress.',                 25.00, 2),
 (2, 6, @today - INTERVAL 6 DAY,  'Follow-up review',           'Symptoms resolved.',             15.00, 2);

UPDATE medical_case SET status = 'COMPLETED', completed_date = @today - INTERVAL 6 DAY, audit_status = 'PENDING',
       variance_explanation = 'Therapy sessions were shorter than planned; follow-up discounted.' WHERE case_id = 2;

-- ---- Finance: audit, invoices, patient payments, specialist payments --
SET @app_user_id = 6;

UPDATE medical_case SET audit_status = 'APPROVED', approved_amount = 180.00, audited_by = 6,
       audited_at = NOW() - INTERVAL 5 DAY, audit_notes = 'Costs verified against sessions.' WHERE case_id = 1;
UPDATE medical_case SET audit_status = 'APPROVED', approved_amount = 120.00, audited_by = 6,
       audited_at = NOW() - INTERVAL 4 DAY, audit_notes = 'Costs verified against sessions.' WHERE case_id = 2;

INSERT INTO financial_transaction (case_id, tx_type, amount, tx_date, method, notes, recorded_by) VALUES
 (1, 'INVOICE', 180.00, @today - INTERVAL 5 DAY, NULL,       'Invoice for DEN-001', 6),
 (2, 'INVOICE', 120.00, @today - INTERVAL 4 DAY, NULL,       'Invoice for POD-001', 6),
 (1, 'PAYMENT', 100.00, @today - INTERVAL 5 DAY, 'CARD',     'Part payment',        6),
 (1, 'PAYMENT',  80.00, @today - INTERVAL 3 DAY, 'TRANSFER', 'Balance DEN-001',     6),
 (2, 'PAYMENT',  70.00, @today - INTERVAL 3 DAY, 'CASH',     'Part payment',        6);

CALL sp_calculate_specialist_payment(1, 6);     -- 60% of 180 = 108
CALL sp_calculate_specialist_payment(2, 6);     -- 60% of 120 =  72

-- =====================================================================
--  OTHER PATIENTS - cases in different states for the dashboards
-- =====================================================================

-- ---- Mary Jones: DEN-002 in treatment, estimate above the approved case budget
SET @app_user_id = 3;
INSERT INTO medical_case (case_id, patient_id, specialty_id, responsible_specialist_id, title, diagnosis, status, opened_date, created_by)
VALUES (3, 2, 1, 1, 'Crown on lower left molar', 'Fractured cusp, tooth 36 (illustrative)', 'IN_TREATMENT', @today - INTERVAL 10 DAY, 3);
INSERT INTO clinical_record (record_id, case_id, visit_date, observations, notes, recorded_by)
VALUES (3, 3, @today - INTERVAL 10 DAY, 'Fracture of the distal cusp, vital tooth (sample note).', 'Crown recommended.', 3);
INSERT INTO clinical_record_value (record_id, field_id, value_text)
SELECT 3, field_id, CASE field_key WHEN 'affected_teeth' THEN '36'
                                   WHEN 'treatment_type' THEN 'Crown'
                                   WHEN 'pain_level'     THEN '6'
                                   WHEN 'oral_hygiene'   THEN 'Good'
                                   WHEN 'xray_taken'     THEN 'Yes' END
  FROM template_field WHERE specialty_id = 1;
INSERT INTO treatment_plan (plan_id, case_id, summary, approval_status, proposed_at, created_by)
VALUES (3, 3, 'Preparation; temporary crown; final crown', 'PROPOSED', NOW() - INTERVAL 10 DAY, 3);
INSERT INTO treatment_plan_item (plan_id, procedure_name, sessions_planned, estimated_cost) VALUES
 (3, 'Tooth preparation and impression', 1,  90.00),
 (3, 'Ceramic crown',                    1, 230.00);
SET @app_user_id = 6;
UPDATE treatment_plan SET approval_status = 'APPROVED', decided_by = 6, decided_at = NOW() - INTERVAL 9 DAY WHERE plan_id = 3;
INSERT INTO budget (patient_id, case_id, allocated_amount, approved_amount, status, effective_from, notes, created_by, decided_by, decided_at)
VALUES (2, 3, 300.00, 300.00, 'APPROVED', @today - INTERVAL 9 DAY, 'Case budget DEN-002', 2, 6, NOW() - INTERVAL 9 DAY);
SET @app_user_id = 3;
INSERT INTO treatment_session (case_id, session_date, procedure_performed, progress_notes, actual_cost, performed_by)
VALUES (3, @today - INTERVAL 7 DAY, 'Tooth preparation and impression', 'Temporary crown fitted.', 95.00, 1);
SET @app_user_id = 6;
INSERT INTO financial_transaction (case_id, tx_type, amount, tx_date, method, notes, recorded_by)
VALUES (3, 'PAYMENT', 100.00, @today - INTERVAL 7 DAY, 'CARD', 'Deposit', 6);

-- ---- Mary Jones: PHY-001 completed, waiting in the audit queue (fixed-fee specialist)
SET @app_user_id = 5;
INSERT INTO medical_case (case_id, patient_id, specialty_id, responsible_specialist_id, title, diagnosis, status, opened_date, created_by)
VALUES (4, 2, 3, 3, 'Shoulder mobility', 'Rotator cuff strain (illustrative)', 'IN_TREATMENT', @today - INTERVAL 15 DAY, 5);
INSERT INTO clinical_record (record_id, case_id, visit_date, observations, notes, recorded_by)
VALUES (4, 4, @today - INTERVAL 15 DAY, 'Reduced abduction of the left shoulder (sample note).', 'Four sessions planned.', 5);
INSERT INTO clinical_record_value (record_id, field_id, value_text)
SELECT 4, field_id, CASE field_key WHEN 'body_region'     THEN 'Shoulder'
                                   WHEN 'pain_scale'      THEN '5'
                                   WHEN 'range_of_motion' THEN 'Abduction 110 degrees'
                                   WHEN 'exercise_plan'   THEN 'Pendulum and wall-walk exercises twice a day.' END
  FROM template_field WHERE specialty_id = 3;
INSERT INTO treatment_plan (plan_id, case_id, summary, approval_status, proposed_at, decided_by, decided_at, created_by)
VALUES (4, 4, 'Four physiotherapy sessions', 'APPROVED', NOW() - INTERVAL 15 DAY, 6, NOW() - INTERVAL 14 DAY, 5);
INSERT INTO treatment_plan_item (plan_id, procedure_name, sessions_planned, estimated_cost)
VALUES (4, 'Physiotherapy session', 4, 160.00);
INSERT INTO treatment_session (case_id, session_date, procedure_performed, progress_notes, actual_cost, performed_by) VALUES
 (4, @today - INTERVAL 14 DAY, 'Physiotherapy session 1', 'Baseline measurements.',      45.00, 3),
 (4, @today - INTERVAL 11 DAY, 'Physiotherapy session 2', 'Mobility improving.',         45.00, 3),
 (4, @today - INTERVAL 7 DAY,  'Physiotherapy session 3', 'Strength exercises added.',   45.00, 3),
 (4, @today - INTERVAL 2 DAY,  'Physiotherapy session 4', 'Full range of motion.',       45.00, 3);
UPDATE medical_case SET status = 'COMPLETED', completed_date = @today - INTERVAL 2 DAY, audit_status = 'PENDING',
       variance_explanation = 'Sessions extended to 50 minutes at the patient''s request.' WHERE case_id = 4;

-- ---- Peter White: POD-002 open, plan waiting for approval, above his budget
SET @app_user_id = 4;
INSERT INTO medical_case (case_id, patient_id, specialty_id, responsible_specialist_id, title, diagnosis, status, opened_date, created_by)
VALUES (5, 3, 2, 2, 'Ingrown toenail, left foot', 'Onychocryptosis, left hallux (illustrative)', 'OPEN', @today - INTERVAL 4 DAY, 4);
INSERT INTO clinical_record (record_id, case_id, visit_date, observations, notes, recorded_by)
VALUES (5, 5, @today - INTERVAL 4 DAY, 'Inflammation at the lateral nail fold (sample note).', 'Partial nail avulsion proposed.', 4);
INSERT INTO clinical_record_value (record_id, field_id, value_text)
SELECT 5, field_id, CASE field_key WHEN 'affected_area'   THEN 'L-toes'
                                   WHEN 'treatment_type'  THEN 'Nail care'
                                   WHEN 'gait'            THEN 'Normal.'
                                   WHEN 'skin_condition'  THEN 'Infection'
                                   WHEN 'nail_condition'  THEN 'Ingrown'
                                   WHEN 'mobility'        THEN 'Painful'
                                   WHEN 'pressure_points' THEN 'Hallux' END
  FROM template_field WHERE specialty_id = 2;
INSERT INTO treatment_plan (plan_id, case_id, summary, approval_status, proposed_at, created_by)
VALUES (5, 5, 'Partial nail avulsion; two dressing changes', 'PROPOSED', NOW() - INTERVAL 4 DAY, 4);
INSERT INTO treatment_plan_item (plan_id, procedure_name, sessions_planned, estimated_cost) VALUES
 (5, 'Partial nail avulsion', 1, 160.00),
 (5, 'Dressing change',       2,  60.00);

-- ---- Carlos Ruiz: DEN-003 finished last month, specialist payment already paid
SET @app_user_id = 7;
INSERT INTO medical_case (case_id, patient_id, specialty_id, responsible_specialist_id, title, diagnosis, status, opened_date, created_by)
VALUES (6, 4, 1, 4, 'Scale and polish', 'Gingivitis (illustrative)', 'IN_TREATMENT', @today - INTERVAL 55 DAY, 7);
INSERT INTO clinical_record (record_id, case_id, visit_date, observations, notes, recorded_by)
VALUES (6, 6, @today - INTERVAL 55 DAY, 'Generalised plaque and mild gingival inflammation (sample note).', NULL, 7);
INSERT INTO clinical_record_value (record_id, field_id, value_text)
SELECT 6, field_id, CASE field_key WHEN 'treatment_type' THEN 'Cleaning' WHEN 'oral_hygiene' THEN 'Poor' END
  FROM template_field WHERE specialty_id = 1 AND field_key IN ('treatment_type', 'oral_hygiene');
INSERT INTO treatment_plan (plan_id, case_id, summary, approval_status, proposed_at, decided_by, decided_at, created_by)
VALUES (6, 6, 'Cleaning in two visits', 'APPROVED', NOW() - INTERVAL 55 DAY, 6, NOW() - INTERVAL 54 DAY, 7);
INSERT INTO treatment_plan_item (plan_id, procedure_name, sessions_planned, estimated_cost)
VALUES (6, 'Scale and polish', 2, 150.00);
INSERT INTO treatment_session (case_id, session_date, procedure_performed, progress_notes, actual_cost, performed_by) VALUES
 (6, @today - INTERVAL 52 DAY, 'Scale and polish, upper arch', NULL, 75.00, 4),
 (6, @today - INTERVAL 45 DAY, 'Scale and polish, lower arch', NULL, 75.00, 4);
UPDATE medical_case SET status = 'COMPLETED', completed_date = @today - INTERVAL 45 DAY, audit_status = 'PENDING' WHERE case_id = 6;
SET @app_user_id = 6;
UPDATE medical_case SET audit_status = 'APPROVED', approved_amount = 150.00, audited_by = 6,
       audited_at = NOW() - INTERVAL 43 DAY, audit_notes = 'No variance.' WHERE case_id = 6;
INSERT INTO financial_transaction (case_id, tx_type, amount, tx_date, method, notes, recorded_by) VALUES
 (6, 'INVOICE', 150.00, @today - INTERVAL 43 DAY, NULL,   'Invoice for DEN-003', 6),
 (6, 'PAYMENT', 150.00, @today - INTERVAL 40 DAY, 'CARD', 'Paid in full',        6);
CALL sp_calculate_specialist_payment(6, 6);     -- 60% of 150 = 90
UPDATE specialist_payment SET status = 'APPROVED', approved_by = 6, approved_at = NOW() - INTERVAL 38 DAY WHERE case_id = 6;
UPDATE specialist_payment SET status = 'PAID', payment_reference = 'TRF-2026-0042', paid_at = NOW() - INTERVAL 35 DAY WHERE case_id = 6;

-- =====================================================================
--  APPOINTMENTS  (codes start at APT-1001 as in Appendix B)
-- =====================================================================
SET @app_user_id = 2;
INSERT INTO code_sequence (prefix, last_number) VALUES ('APT', 1000);

INSERT INTO appointment (patient_id, specialist_id, room_id, case_id, start_at, duration_minutes, appointment_type, status, reminder_method, reminder_hours_before, created_by) VALUES
 -- history
 (1, 1, 1, 1,    TIMESTAMP(@today - INTERVAL 18 DAY, '10:30:00'), 45, 'Initial consultation', 'COMPLETED', 'EMAIL', 24, 2),
 (1, 2, 3, 2,    TIMESTAMP(@today - INTERVAL 16 DAY, '12:00:00'), 40, 'Initial consultation', 'COMPLETED', 'EMAIL', 24, 2),
 (1, 1, 1, 1,    TIMESTAMP(@today - INTERVAL 14 DAY, '09:00:00'), 60, 'Treatment session',    'COMPLETED', 'EMAIL', 24, 2),
 (4, 4, 2, 6,    TIMESTAMP(@today - INTERVAL 52 DAY, '16:00:00'), 45, 'Treatment session',    'COMPLETED', 'EMAIL', 24, 2),
 (3, 2, 3, NULL, TIMESTAMP(@today - INTERVAL 8 DAY,  '11:00:00'), 30, 'Initial consultation', 'MISSED',    'EMAIL', 24, 2),
 (6, 3, 4, NULL, TIMESTAMP(@today - INTERVAL 1 DAY,  '17:00:00'), 45, 'Initial consultation', 'CANCELLED', 'SMS',   24, 2),
 -- today (Appendix H)
 (1, 1, 1, 1,    TIMESTAMP(@today, '09:00:00'), 30, 'Follow-up',            'CONFIRMED', 'EMAIL', 24, 2),
 (2, 2, 3, NULL, TIMESTAMP(@today, '10:30:00'), 45, 'Initial consultation', 'CONFIRMED', 'EMAIL', 24, 2),
 (3, 1, 1, NULL, TIMESTAMP(@today, '11:30:00'), 45, 'Initial consultation', 'PENDING',   'EMAIL', 24, 2),
 (2, 3, 4, 4,    TIMESTAMP(@today, '16:00:00'), 45, 'Follow-up',            'CONFIRMED', 'SMS',   2,  2),
 -- coming days (reminders become due as the dates approach)
 (5, 1, 1, NULL, TIMESTAMP(@today + INTERVAL 1 DAY, '10:00:00'), 45, 'Initial consultation', 'CONFIRMED', 'EMAIL', 24, 2),
 (6, 2, 3, NULL, TIMESTAMP(@today + INTERVAL 1 DAY, '12:30:00'), 30, 'Initial consultation', 'PENDING',   'SMS',   24, 2),
 (2, 1, 2, 3,    TIMESTAMP(@today + INTERVAL 2 DAY, '09:30:00'), 60, 'Treatment session',    'CONFIRMED', 'EMAIL', 48, 2),
 (3, 2, 3, 5,    TIMESTAMP(@today + INTERVAL 3 DAY, '11:00:00'), 45, 'Treatment session',    'PENDING',   'EMAIL', 24, 2),
 (4, 4, 2, NULL, TIMESTAMP(@today + INTERVAL 5 DAY, '15:00:00'), 30, 'Review',               'PENDING',   'EMAIL', 24, 2);

-- Reminders already sent for appointments that have started
INSERT INTO notification (appointment_id, channel, recipient, for_start_at, subject, body, status, created_at, sent_at)
SELECT a.appointment_id, 'EMAIL', p.email, a.start_at,
       CONCAT('Appointment reminder ', a.appointment_code),
       CONCAT('Dear ', p.first_name, ', this is a reminder of your appointment on ',
              DATE_FORMAT(a.start_at, '%d/%m/%Y at %H:%i'), '.'),
       'SENT', a.start_at - INTERVAL 24 HOUR, a.start_at - INTERVAL 24 HOUR
  FROM appointment a JOIN patient p ON p.patient_id = a.patient_id
 WHERE a.start_at < NOW() AND a.status <> 'CANCELLED' AND a.reminder_method = 'EMAIL' AND p.email IS NOT NULL;

SET @app_user_id = NULL;
