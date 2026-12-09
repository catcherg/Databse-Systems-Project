-- =====================================================================
--  MEDICAL CENTER MANAGEMENT SYSTEM - SIMPLE MYSQL SCHEMA
-- =====================================================================
--  Covers every requirement in the Fall 2026 Project Description while
--  staying beginner-friendly:
--    - Plain SQL types only (no ENUM, no JSON, no generated columns)
--    - No stored procedures
--    - 17 small tables, 2 summary views, and 10 basic triggers
-- =====================================================================

DROP DATABASE IF EXISTS medical_center;
CREATE DATABASE medical_center;
USE medical_center;

-- =====================================================================
--  1. USERS, ROLES, DEPARTMENTS, SPECIALTIES & SPECIALISTS
-- =====================================================================

-- Login accounts and roles: SYSADMIN, RECEPTION, SPECIALIST, FINANCE
CREATE TABLE users (
    user_id   INT AUTO_INCREMENT PRIMARY KEY,
    username  VARCHAR(50)  NOT NULL UNIQUE,
    password  VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    email     VARCHAR(120) NOT NULL UNIQUE,
    role      VARCHAR(20)  NOT NULL, -- SYSADMIN, RECEPTION, SPECIALIST, FINANCE
    is_active BOOLEAN      NOT NULL DEFAULT TRUE
);

-- Medical departments and specialties (e.g. Dentistry, Podiatry, Physiotherapy)
CREATE TABLE specialties (
    specialty_id    INT AUTO_INCREMENT PRIMARY KEY,
    department_name VARCHAR(80) NOT NULL,
    specialty_name  VARCHAR(80) NOT NULL UNIQUE,
    description     VARCHAR(255)
);

-- Specialists linked 1:1 to a user account, with configurable payment rules
--   payment_type = 'PERCENTAGE' -> payment_rate is % of approved case amount (e.g. 60.00)
--   payment_type = 'FIXED'      -> payment_rate is euro amount per session (e.g. 35.00)
CREATE TABLE specialists (
    specialist_id  INT AUTO_INCREMENT PRIMARY KEY,
    user_id        INT           NOT NULL UNIQUE,
    specialty_id   INT           NOT NULL,
    license_number VARCHAR(40)   NOT NULL UNIQUE,
    payment_type   VARCHAR(20)   NOT NULL, -- PERCENTAGE or FIXED
    payment_rate   DECIMAL(10,2) NOT NULL CHECK (payment_rate >= 0),
    UNIQUE (specialist_id, specialty_id),
    FOREIGN KEY (user_id)      REFERENCES users(user_id),
    FOREIGN KEY (specialty_id) REFERENCES specialties(specialty_id)
);

-- =====================================================================
--  2. SHARED PATIENT RECORD & CONCURRENT EDITING LOCK
-- =====================================================================

-- One shared patient record used across all departments and specialties
CREATE TABLE patients (
    patient_id        INT AUTO_INCREMENT PRIMARY KEY,
    first_name        VARCHAR(60)  NOT NULL,
    last_name         VARCHAR(60)  NOT NULL,
    date_of_birth     DATE         NOT NULL,
    phone             VARCHAR(30)  NOT NULL,
    email             VARCHAR(120),
    address           VARCHAR(255),
    emergency_contact VARCHAR(120),
    allergies         VARCHAR(255),
    medical_notes     TEXT,
    registration_date DATE         NOT NULL
);

-- Enforces that only ONE user can edit a patient record at a time.
-- patient_id is PRIMARY KEY, so MySQL itself blocks a second active lock.
CREATE TABLE record_locks (
    patient_id      INT      PRIMARY KEY,
    locked_by       INT      NOT NULL,
    lock_start      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at      DATETIME NOT NULL,
    waiting_user_id INT,
    FOREIGN KEY (patient_id)      REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (locked_by)       REFERENCES users(user_id),
    FOREIGN KEY (waiting_user_id) REFERENCES users(user_id)
);

-- =====================================================================
--  3. SEPARATE SPECIALTY CASES, CLINICAL RECORDS, PLANS, COSTS & FILES
-- =====================================================================

-- Separate case history per patient + specialty + responsible specialist
CREATE TABLE medical_cases (
    case_id              INT AUTO_INCREMENT PRIMARY KEY,
    patient_id           INT           NOT NULL,
    specialty_id         INT           NOT NULL,
    specialist_id        INT           NOT NULL,
    title                VARCHAR(150)  NOT NULL,
    diagnosis            VARCHAR(255),
    status               VARCHAR(20)   NOT NULL DEFAULT 'OPEN',          -- OPEN, IN_TREATMENT, COMPLETED, CANCELLED
    opened_date          DATE          NOT NULL,
    completed_date       DATE,
    variance_explanation VARCHAR(255),
    audit_status         VARCHAR(20)   NOT NULL DEFAULT 'NOT_SUBMITTED', -- NOT_SUBMITTED, PENDING, APPROVED, REJECTED
    approved_amount      DECIMAL(10,2) CHECK (approved_amount IS NULL OR approved_amount >= 0),
    audited_by           INT,
    audited_at           DATETIME,
    audit_notes          VARCHAR(255),
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id),
    -- Composite FK guarantees the responsible specialist practises this case's specialty
    FOREIGN KEY (specialist_id, specialty_id) REFERENCES specialists(specialist_id, specialty_id),
    FOREIGN KEY (audited_by) REFERENCES users(user_id)
);

-- Specialty-specific clinical forms (kept in separate tables per specialty)
CREATE TABLE dental_records (
    record_id      INT AUTO_INCREMENT PRIMARY KEY,
    case_id        INT          NOT NULL,
    visit_date     DATE         NOT NULL,
    affected_teeth VARCHAR(100),
    treatment_type VARCHAR(80),
    observations   TEXT         NOT NULL,
    doctors_notes  TEXT,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

CREATE TABLE podiatry_records (
    record_id      INT AUTO_INCREMENT PRIMARY KEY,
    case_id        INT          NOT NULL,
    visit_date     DATE         NOT NULL,
    affected_area  VARCHAR(100),
    treatment_type VARCHAR(80),
    gait_notes     VARCHAR(255),
    skin_condition VARCHAR(60),
    nail_condition VARCHAR(60),
    mobility       VARCHAR(60),
    observations   TEXT         NOT NULL,
    doctors_notes  TEXT,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

CREATE TABLE physio_records (
    record_id       INT AUTO_INCREMENT PRIMARY KEY,
    case_id         INT          NOT NULL,
    visit_date      DATE         NOT NULL,
    body_area       VARCHAR(80),
    range_of_motion VARCHAR(150),
    exercise_plan   VARCHAR(255),
    observations    TEXT         NOT NULL,
    doctors_notes   TEXT,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

-- Treatment plans and ESTIMATED costs (separate from actual costs)
CREATE TABLE treatment_plans (
    plan_id          INT AUTO_INCREMENT PRIMARY KEY,
    case_id          INT           NOT NULL,
    procedure_name   VARCHAR(120)  NOT NULL,
    sessions_planned INT           NOT NULL DEFAULT 1 CHECK (sessions_planned >= 1),
    estimated_cost   DECIMAL(10,2) NOT NULL CHECK (estimated_cost >= 0),
    approval_status  VARCHAR(20)   NOT NULL DEFAULT 'PENDING', -- PENDING, APPROVED, REJECTED
    approved_by      INT,
    notes            VARCHAR(255),
    FOREIGN KEY (case_id)     REFERENCES medical_cases(case_id),
    FOREIGN KEY (approved_by) REFERENCES users(user_id)
);

-- Delivered sessions and ACTUAL costs (separate from estimates)
CREATE TABLE treatment_sessions (
    session_id     INT AUTO_INCREMENT PRIMARY KEY,
    case_id        INT           NOT NULL,
    specialist_id  INT           NOT NULL,
    session_date   DATE          NOT NULL,
    procedure_done VARCHAR(120)  NOT NULL,
    actual_cost    DECIMAL(10,2) NOT NULL CHECK (actual_cost >= 0),
    progress_notes TEXT,
    FOREIGN KEY (case_id)       REFERENCES medical_cases(case_id),
    FOREIGN KEY (specialist_id) REFERENCES specialists(specialist_id)
);

-- Medical images and documents linked to a case, with date, description, and uploader
CREATE TABLE attachments (
    attachment_id INT AUTO_INCREMENT PRIMARY KEY,
    case_id       INT          NOT NULL,
    file_name     VARCHAR(150) NOT NULL,
    file_path     VARCHAR(255) NOT NULL,
    file_type     VARCHAR(20)  NOT NULL, -- XRAY, PHOTO, REPORT, OTHER
    description   VARCHAR(255) NOT NULL,
    uploaded_by   INT          NOT NULL,
    uploaded_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (case_id)     REFERENCES medical_cases(case_id),
    FOREIGN KEY (uploaded_by) REFERENCES users(user_id)
);

-- =====================================================================
--  4. ADMINISTRATION: APPOINTMENTS, REMINDERS, BUDGETS, BILLING & AUDIT
-- =====================================================================

-- Appointments with duration, type, status, room, and reminder tracking
CREATE TABLE appointments (
    appointment_id        INT AUTO_INCREMENT PRIMARY KEY,
    patient_id            INT         NOT NULL,
    specialist_id         INT         NOT NULL,
    case_id               INT,
    room                  VARCHAR(60),
    appointment_date      DATE        NOT NULL,
    start_time            TIME        NOT NULL,
    duration_minutes      INT         NOT NULL DEFAULT 30 CHECK (duration_minutes > 0),
    end_time              TIME        NOT NULL,
    appointment_type      VARCHAR(60) NOT NULL DEFAULT 'Consultation',
    status                VARCHAR(20) NOT NULL DEFAULT 'PENDING',  -- PENDING, CONFIRMED, COMPLETED, CANCELLED, MISSED
    reminder_method       VARCHAR(20) NOT NULL DEFAULT 'EMAIL',    -- EMAIL, SMS, NONE
    reminder_hours_before INT         NOT NULL DEFAULT 24 CHECK (reminder_hours_before >= 0),
    reminder_status       VARCHAR(20) NOT NULL DEFAULT 'PENDING',  -- PENDING, SENT, FAILED
    reminder_sent_at      DATETIME,
    CHECK (end_time > start_time),
    FOREIGN KEY (patient_id)    REFERENCES patients(patient_id),
    FOREIGN KEY (specialist_id) REFERENCES specialists(specialist_id),
    FOREIGN KEY (case_id)       REFERENCES medical_cases(case_id)
);

-- Patient-level budgets (case_id IS NULL) and case-level budgets (case_id set)
CREATE TABLE budgets (
    budget_id        INT AUTO_INCREMENT PRIMARY KEY,
    patient_id       INT           NOT NULL,
    case_id          INT,
    allocated_amount DECIMAL(10,2) NOT NULL CHECK (allocated_amount >= 0),
    approved_amount  DECIMAL(10,2),
    status           VARCHAR(20)   NOT NULL DEFAULT 'PENDING', -- PENDING, APPROVED, REJECTED
    effective_from   DATE          NOT NULL,
    effective_to     DATE,                                     -- NULL means current budget
    approved_by      INT,
    notes            VARCHAR(255),
    CHECK (approved_amount IS NULL OR (approved_amount >= 0 AND approved_amount <= allocated_amount)),
    FOREIGN KEY (patient_id)  REFERENCES patients(patient_id),
    FOREIGN KEY (case_id)     REFERENCES medical_cases(case_id),
    FOREIGN KEY (approved_by) REFERENCES users(user_id)
);

-- Separate ledger for INVOICE, PAYMENT, and REFUND rows (distinct from budgets)
CREATE TABLE financial_transactions (
    transaction_id   INT AUTO_INCREMENT PRIMARY KEY,
    case_id          INT           NOT NULL,
    reference_code   VARCHAR(30)   NOT NULL UNIQUE,
    transaction_type VARCHAR(20)   NOT NULL, -- INVOICE, PAYMENT, REFUND
    amount           DECIMAL(10,2) NOT NULL CHECK (amount > 0),
    transaction_date DATE          NOT NULL,
    payment_method   VARCHAR(20),            -- CASH, CARD, TRANSFER, INSURANCE (NULL for INVOICE)
    status           VARCHAR(20)   NOT NULL DEFAULT 'POSTED', -- POSTED, VOID
    recorded_by      INT           NOT NULL,
    notes            VARCHAR(255),
    FOREIGN KEY (case_id)     REFERENCES medical_cases(case_id),
    FOREIGN KEY (recorded_by) REFERENCES users(user_id)
);

-- Specialist payments for completed & approved cases (UNIQUE prevents double-paying a case)
CREATE TABLE specialist_payments (
    payment_id        INT AUTO_INCREMENT PRIMARY KEY,
    specialist_id     INT           NOT NULL,
    case_id           INT           NOT NULL UNIQUE,
    calculation_basis VARCHAR(20)   NOT NULL, -- PERCENTAGE or FIXED
    rate_used         DECIMAL(10,2) NOT NULL CHECK (rate_used >= 0),
    eligible_amount   DECIMAL(10,2) NOT NULL CHECK (eligible_amount >= 0),
    sessions_count    INT           NOT NULL DEFAULT 0,
    amount            DECIMAL(10,2) NOT NULL CHECK (amount >= 0),
    status            VARCHAR(20)   NOT NULL DEFAULT 'CALCULATED', -- CALCULATED, APPROVED, PAID
    calculation_date  DATE          NOT NULL,
    approved_by       INT,
    payment_reference VARCHAR(60),
    paid_date         DATE,
    FOREIGN KEY (specialist_id) REFERENCES specialists(specialist_id),
    FOREIGN KEY (case_id)       REFERENCES medical_cases(case_id),
    FOREIGN KEY (approved_by)   REFERENCES users(user_id)
);

-- Audit trail of clinical, budget, cost, approval, and payment changes
CREATE TABLE audit_log (
    audit_id   INT AUTO_INCREMENT PRIMARY KEY,
    user_id    INT,
    entity     VARCHAR(40)  NOT NULL, -- CASE, ESTIMATE, ACTUAL_COST, BUDGET, PAYMENT, LOCK
    record_id  INT          NOT NULL,
    action     VARCHAR(40)  NOT NULL,
    old_value  VARCHAR(255),
    new_value  VARCHAR(255),
    created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

-- =====================================================================
--  5. SIMPLE SUMMARY VIEWS
-- =====================================================================

-- Case-level financial summary: estimate vs actual, invoiced vs paid
CREATE VIEW v_case_summary AS
SELECT
    c.case_id,
    c.patient_id,
    CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
    sp.department_name,
    sp.specialty_name,
    u.full_name                            AS specialist_name,
    c.status,
    c.audit_status,
    c.approved_amount,
    COALESCE((SELECT SUM(estimated_cost) FROM treatment_plans    WHERE case_id = c.case_id), 0) AS estimated_cost,
    COALESCE((SELECT SUM(actual_cost)    FROM treatment_sessions WHERE case_id = c.case_id), 0) AS actual_cost,
    COALESCE((SELECT SUM(amount)         FROM financial_transactions
              WHERE case_id = c.case_id AND transaction_type = 'INVOICE' AND status = 'POSTED'), 0) AS invoiced,
    COALESCE((SELECT SUM(CASE WHEN transaction_type = 'PAYMENT' THEN amount
                              WHEN transaction_type = 'REFUND'  THEN -amount
                              ELSE 0 END)
              FROM financial_transactions
              WHERE case_id = c.case_id AND status = 'POSTED'), 0) AS paid
FROM medical_cases c
JOIN patients p     ON p.patient_id    = c.patient_id
JOIN specialties sp ON sp.specialty_id = c.specialty_id
JOIN specialists s  ON s.specialist_id = c.specialist_id
JOIN users u        ON u.user_id       = s.user_id;

-- Consolidated patient financial summary across all cases (Appendix E)
CREATE VIEW v_patient_summary AS
SELECT
    p.patient_id,
    CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
    COALESCE((SELECT approved_amount FROM budgets
              WHERE patient_id = p.patient_id AND case_id IS NULL
                AND effective_to IS NULL AND status = 'APPROVED'
              ORDER BY budget_id DESC LIMIT 1), 0) AS budget,
    COALESCE((SELECT SUM(estimated_cost) FROM v_case_summary WHERE patient_id = p.patient_id AND status <> 'CANCELLED'), 0) AS total_estimated,
    COALESCE((SELECT SUM(actual_cost)    FROM v_case_summary WHERE patient_id = p.patient_id), 0) AS total_actual,
    COALESCE((SELECT SUM(invoiced)       FROM v_case_summary WHERE patient_id = p.patient_id), 0) AS total_invoiced,
    COALESCE((SELECT SUM(paid)           FROM v_case_summary WHERE patient_id = p.patient_id), 0) AS total_paid
FROM patients p;

-- =====================================================================
--  6. BASIC TRIGGERS (10 simple database-level safety & audit rules)
-- =====================================================================

DELIMITER //

-- 1. Block double-booking a specialist, room, or patient on INSERT
CREATE TRIGGER trg_no_double_booking
BEFORE INSERT ON appointments
FOR EACH ROW
BEGIN
    IF NEW.status IN ('PENDING', 'CONFIRMED') AND EXISTS (
        SELECT 1 FROM appointments
        WHERE appointment_date = NEW.appointment_date
          AND status IN ('PENDING', 'CONFIRMED')
          AND start_time < NEW.end_time
          AND end_time   > NEW.start_time
          AND (specialist_id = NEW.specialist_id OR patient_id = NEW.patient_id
               OR (NEW.room IS NOT NULL AND room = NEW.room))
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Scheduling conflict: time slot already booked.';
    END IF;
END//

-- 2. Block double-booking when rescheduling an appointment (UPDATE)
CREATE TRIGGER trg_no_double_booking_update
BEFORE UPDATE ON appointments
FOR EACH ROW
BEGIN
    IF NEW.status IN ('PENDING', 'CONFIRMED') AND EXISTS (
        SELECT 1 FROM appointments
        WHERE appointment_id <> NEW.appointment_id
          AND appointment_date = NEW.appointment_date
          AND status IN ('PENDING', 'CONFIRMED')
          AND start_time < NEW.end_time
          AND end_time   > NEW.start_time
          AND (specialist_id = NEW.specialist_id OR patient_id = NEW.patient_id
               OR (NEW.room IS NOT NULL AND room = NEW.room))
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Scheduling conflict: time slot already booked.';
    END IF;
END//

-- 3. Block adding new delivered session costs once a case is COMPLETED or CANCELLED
CREATE TRIGGER trg_lock_completed_session
BEFORE INSERT ON treatment_sessions
FOR EACH ROW
BEGIN
    IF (SELECT status FROM medical_cases WHERE case_id = NEW.case_id) IN ('COMPLETED', 'CANCELLED') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot add treatment sessions to a completed or cancelled case.';
    END IF;
END//

-- 4. Block adding new treatment plan estimates once a case is COMPLETED or CANCELLED
CREATE TRIGGER trg_lock_completed_plan
BEFORE INSERT ON treatment_plans
FOR EACH ROW
BEGIN
    IF (SELECT status FROM medical_cases WHERE case_id = NEW.case_id) IN ('COMPLETED', 'CANCELLED') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot add treatment plan items to a completed or cancelled case.';
    END IF;
END//

-- 5. Only allow specialist payments for COMPLETED and APPROVED cases
CREATE TRIGGER trg_only_pay_approved_case
BEFORE INSERT ON specialist_payments
FOR EACH ROW
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM medical_cases
        WHERE case_id = NEW.case_id AND status = 'COMPLETED' AND audit_status = 'APPROVED'
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Specialist payment requires a COMPLETED and APPROVED case.';
    END IF;
END//

-- 6. Automatically log cost audit approvals/rejections into audit_log
CREATE TRIGGER trg_log_cost_audit
AFTER UPDATE ON medical_cases
FOR EACH ROW
BEGIN
    IF NEW.audit_status <> OLD.audit_status AND NEW.audit_status IN ('APPROVED', 'REJECTED') THEN
        INSERT INTO audit_log (user_id, entity, record_id, action, old_value, new_value)
        VALUES (
            NEW.audited_by,
            'CASE',
            NEW.case_id,
            CONCAT('AUDIT_', NEW.audit_status),
            CONCAT('audit_status=', OLD.audit_status),
            CONCAT('audit_status=', NEW.audit_status, ', approved_amount=', COALESCE(NEW.approved_amount, 0))
        );
    END IF;
END//

-- 7. Automatically log new treatment plan estimates into audit_log
CREATE TRIGGER trg_log_estimate_change
AFTER INSERT ON treatment_plans
FOR EACH ROW
BEGIN
    INSERT INTO audit_log (user_id, entity, record_id, action, new_value)
    VALUES (
        NEW.approved_by,
        'ESTIMATE',
        NEW.plan_id,
        'CREATE',
        CONCAT('case=', NEW.case_id, ', procedure=', NEW.procedure_name, ', estimated=', NEW.estimated_cost)
    );
END//

-- 8. Automatically log new delivered session actual costs into audit_log
CREATE TRIGGER trg_log_actual_cost
AFTER INSERT ON treatment_sessions
FOR EACH ROW
BEGIN
    INSERT INTO audit_log (user_id, entity, record_id, action, new_value)
    VALUES (
        (SELECT user_id FROM specialists WHERE specialist_id = NEW.specialist_id),
        'ACTUAL_COST',
        NEW.session_id,
        'CREATE',
        CONCAT('case=', NEW.case_id, ', procedure=', NEW.procedure_done, ', actual=', NEW.actual_cost)
    );
END//

-- 9. Automatically log new patient/case budgets into audit_log
CREATE TRIGGER trg_log_budget_change
AFTER INSERT ON budgets
FOR EACH ROW
BEGIN
    INSERT INTO audit_log (user_id, entity, record_id, action, new_value)
    VALUES (
        NEW.approved_by,
        'BUDGET',
        NEW.budget_id,
        NEW.status,
        CONCAT('patient=', NEW.patient_id, ', allocated=', NEW.allocated_amount, ', approved=', COALESCE(NEW.approved_amount, 0))
    );
END//

-- 10. Keep audit_log append-only (block deleting audit records)
CREATE TRIGGER trg_protect_audit_log
BEFORE DELETE ON audit_log
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Audit log is append-only and cannot be deleted.';
END//

DELIMITER ;
