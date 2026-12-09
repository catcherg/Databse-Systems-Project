-- =====================================================================
--  MEDICAL CENTER MANAGEMENT SYSTEM - SIMPLE MYSQL SCHEMA
-- =====================================================================
--  Uses only basic SQL: CREATE TABLE, PRIMARY KEY, FOREIGN KEY,
--  UNIQUE, CHECK, two simple VIEWS, and 4 basic TRIGGERS.
--  No stored procedures, no JSON, no generated columns.
-- =====================================================================

DROP DATABASE IF EXISTS medical_center;
CREATE DATABASE medical_center;
USE medical_center;

-- =====================================================================
--  1. STAFF AND SPECIALTIES
-- =====================================================================

-- All staff accounts (reception, specialists, finance, admin)
CREATE TABLE users (
    user_id   INT AUTO_INCREMENT PRIMARY KEY,
    username  VARCHAR(50)  NOT NULL UNIQUE,
    password  VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    email     VARCHAR(120) NOT NULL UNIQUE,
    role      ENUM('ADMIN', 'RECEPTION', 'SPECIALIST', 'FINANCE') NOT NULL,
    is_active BOOLEAN      NOT NULL DEFAULT TRUE
);

-- Medical specialties and their departments
CREATE TABLE specialties (
    specialty_id    INT AUTO_INCREMENT PRIMARY KEY,
    specialty_name  VARCHAR(80) NOT NULL UNIQUE,
    department_name VARCHAR(80) NOT NULL
);

-- Specialists, their specialty, and their payment rule
--   PERCENTAGE        -> payment_rate is a percent of approved case cost (e.g. 60.00 = 60%)
--   FIXED_PER_SESSION -> payment_rate is a fixed euro amount per session (e.g. 35.00)
CREATE TABLE specialists (
    specialist_id  INT AUTO_INCREMENT PRIMARY KEY,
    user_id        INT           NOT NULL UNIQUE,
    specialty_id   INT           NOT NULL,
    license_number VARCHAR(40)   NOT NULL UNIQUE,
    phone          VARCHAR(30),
    payment_type   ENUM('PERCENTAGE', 'FIXED_PER_SESSION') NOT NULL,
    payment_rate   DECIMAL(10,2) NOT NULL CHECK (payment_rate >= 0),
    FOREIGN KEY (user_id)      REFERENCES users(user_id),
    FOREIGN KEY (specialty_id) REFERENCES specialties(specialty_id)
);

-- =====================================================================
--  2. SHARED PATIENT RECORD AND SIMPLE EDIT LOCK
-- =====================================================================

-- One shared record per patient, used by all departments and specialties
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
    registration_date DATE         NOT NULL DEFAULT (CURRENT_DATE)
);

-- Keeps track of who is currently editing a patient record.
-- Because patient_id is the PRIMARY KEY, only one user can lock a patient at a time.
CREATE TABLE record_locks (
    patient_id INT      PRIMARY KEY,
    locked_by  INT      NOT NULL,
    locked_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (locked_by)  REFERENCES users(user_id)
);

-- =====================================================================
--  3. SEPARATE SPECIALTY CASES, CLINICAL RECORDS, PLANS, COSTS & IMAGES
-- =====================================================================

-- One case per specialty episode (e.g. a patient can have separate Dental and Podiatry cases)
CREATE TABLE medical_cases (
    case_id         INT AUTO_INCREMENT PRIMARY KEY,
    patient_id      INT           NOT NULL,
    specialty_id    INT           NOT NULL,
    specialist_id   INT           NOT NULL,
    title           VARCHAR(150)  NOT NULL,
    diagnosis       TEXT,
    status          ENUM('OPEN', 'IN_TREATMENT', 'COMPLETED', 'CANCELLED') NOT NULL DEFAULT 'OPEN',
    opened_date     DATE          NOT NULL DEFAULT (CURRENT_DATE),
    completed_date  DATE,
    -- Cost audit fields filled in by finance/admin staff after the case is completed
    audit_status    ENUM('NOT_SUBMITTED', 'PENDING', 'APPROVED', 'REJECTED') NOT NULL DEFAULT 'NOT_SUBMITTED',
    approved_amount DECIMAL(10,2) CHECK (approved_amount IS NULL OR approved_amount >= 0),
    audited_by      INT,
    audited_at      DATETIME,
    audit_notes     VARCHAR(255),
    FOREIGN KEY (patient_id)    REFERENCES patients(patient_id),
    FOREIGN KEY (specialty_id)  REFERENCES specialties(specialty_id),
    FOREIGN KEY (specialist_id) REFERENCES specialists(specialist_id),
    FOREIGN KEY (audited_by)    REFERENCES users(user_id)
);

-- Specialty-specific clinical records: Dentistry
CREATE TABLE dental_records (
    record_id      INT AUTO_INCREMENT PRIMARY KEY,
    case_id        INT          NOT NULL,
    visit_date     DATE         NOT NULL,
    affected_teeth VARCHAR(100),
    treatment_type VARCHAR(80),
    pain_level     INT          CHECK (pain_level IS NULL OR pain_level BETWEEN 0 AND 10),
    oral_hygiene   ENUM('Good', 'Fair', 'Poor'),
    xray_taken     BOOLEAN      NOT NULL DEFAULT FALSE,
    observations   TEXT         NOT NULL,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

-- Specialty-specific clinical records: Podiatry
CREATE TABLE podiatry_records (
    record_id          INT AUTO_INCREMENT PRIMARY KEY,
    case_id            INT          NOT NULL,
    visit_date         DATE         NOT NULL,
    affected_foot_area VARCHAR(100),
    treatment_type     VARCHAR(80),
    gait_assessment    TEXT,
    skin_condition     VARCHAR(60),
    nail_condition     VARCHAR(60),
    mobility           VARCHAR(60),
    observations       TEXT         NOT NULL,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

-- Specialty-specific clinical records: Physiotherapy
CREATE TABLE physio_records (
    record_id       INT AUTO_INCREMENT PRIMARY KEY,
    case_id         INT          NOT NULL,
    visit_date      DATE         NOT NULL,
    body_region     VARCHAR(60),
    pain_level      INT          CHECK (pain_level IS NULL OR pain_level BETWEEN 0 AND 10),
    range_of_motion VARCHAR(150),
    exercise_plan   TEXT,
    observations    TEXT         NOT NULL,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

-- Treatment plans and ESTIMATED costs for each case
CREATE TABLE treatment_plans (
    plan_id          INT AUTO_INCREMENT PRIMARY KEY,
    case_id          INT           NOT NULL,
    procedure_name   VARCHAR(120)  NOT NULL,
    sessions_planned INT           NOT NULL DEFAULT 1 CHECK (sessions_planned >= 1),
    estimated_cost   DECIMAL(10,2) NOT NULL CHECK (estimated_cost >= 0),
    approval_status  ENUM('PENDING', 'APPROVED', 'REJECTED') NOT NULL DEFAULT 'PENDING',
    approved_by      INT,
    notes            VARCHAR(255),
    FOREIGN KEY (case_id)     REFERENCES medical_cases(case_id),
    FOREIGN KEY (approved_by) REFERENCES users(user_id)
);

-- Delivered sessions and ACTUAL costs for each case (kept separate from estimates)
CREATE TABLE treatment_sessions (
    session_id          INT AUTO_INCREMENT PRIMARY KEY,
    case_id             INT           NOT NULL,
    specialist_id       INT           NOT NULL,
    session_date        DATE          NOT NULL,
    procedure_performed VARCHAR(120)  NOT NULL,
    actual_cost         DECIMAL(10,2) NOT NULL CHECK (actual_cost >= 0),
    progress_notes      TEXT,
    FOREIGN KEY (case_id)       REFERENCES medical_cases(case_id),
    FOREIGN KEY (specialist_id) REFERENCES specialists(specialist_id)
);

-- Images and documents (X-rays, photos, reports) linked to a specific case
CREATE TABLE case_images (
    image_id    INT AUTO_INCREMENT PRIMARY KEY,
    case_id     INT          NOT NULL,
    file_name   VARCHAR(255) NOT NULL,
    file_path   VARCHAR(255) NOT NULL,
    category    ENUM('XRAY', 'PHOTO', 'REPORT', 'OTHER') NOT NULL DEFAULT 'OTHER',
    description VARCHAR(255),
    uploaded_by INT          NOT NULL,
    uploaded_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (case_id)     REFERENCES medical_cases(case_id),
    FOREIGN KEY (uploaded_by) REFERENCES users(user_id)
);

-- =====================================================================
--  4. ADMINISTRATION: APPOINTMENTS, BUDGETS, PAYMENTS & COST AUDITING
-- =====================================================================

-- Patient appointments managed by administrative staff
CREATE TABLE appointments (
    appointment_id   INT AUTO_INCREMENT PRIMARY KEY,
    patient_id       INT         NOT NULL,
    specialist_id    INT         NOT NULL,
    case_id          INT,
    room_name        VARCHAR(60),
    appointment_date DATE        NOT NULL,
    start_time       TIME        NOT NULL,
    end_time         TIME        NOT NULL,
    appointment_type VARCHAR(60) NOT NULL DEFAULT 'Consultation',
    status           ENUM('PENDING', 'CONFIRMED', 'COMPLETED', 'CANCELLED', 'MISSED') NOT NULL DEFAULT 'PENDING',
    reminder_method  ENUM('EMAIL', 'SMS', 'NONE') NOT NULL DEFAULT 'EMAIL',
    reminder_sent    BOOLEAN     NOT NULL DEFAULT FALSE,
    notes            VARCHAR(255),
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
    status           ENUM('PENDING', 'APPROVED', 'REJECTED') NOT NULL DEFAULT 'PENDING',
    effective_date   DATE          NOT NULL DEFAULT (CURRENT_DATE),
    is_current       BOOLEAN       NOT NULL DEFAULT TRUE,
    approved_by      INT,
    notes            VARCHAR(255),
    CHECK (approved_amount IS NULL OR (approved_amount >= 0 AND approved_amount <= allocated_amount)),
    FOREIGN KEY (patient_id)  REFERENCES patients(patient_id),
    FOREIGN KEY (case_id)     REFERENCES medical_cases(case_id),
    FOREIGN KEY (approved_by) REFERENCES users(user_id)
);

-- Invoices, patient payments, and refunds per case
CREATE TABLE financial_transactions (
    transaction_id   INT AUTO_INCREMENT PRIMARY KEY,
    case_id          INT           NOT NULL,
    transaction_type ENUM('INVOICE', 'PAYMENT', 'REFUND') NOT NULL,
    amount           DECIMAL(10,2) NOT NULL CHECK (amount > 0),
    transaction_date DATE          NOT NULL DEFAULT (CURRENT_DATE),
    payment_method   ENUM('CASH', 'CARD', 'TRANSFER', 'INSURANCE'),
    recorded_by      INT           NOT NULL,
    notes            VARCHAR(255),
    FOREIGN KEY (case_id)     REFERENCES medical_cases(case_id),
    FOREIGN KEY (recorded_by) REFERENCES users(user_id)
);

-- Calculated payments owed to specialists for completed and approved cases
-- UNIQUE (case_id) ensures a specialist cannot be paid twice for the same case
CREATE TABLE specialist_payments (
    payment_id           INT AUTO_INCREMENT PRIMARY KEY,
    specialist_id        INT           NOT NULL,
    case_id              INT           NOT NULL UNIQUE,
    approved_case_amount DECIMAL(10,2) NOT NULL CHECK (approved_case_amount >= 0),
    sessions_count       INT           NOT NULL DEFAULT 0,
    payment_amount       DECIMAL(10,2) NOT NULL CHECK (payment_amount >= 0),
    status               ENUM('CALCULATED', 'APPROVED', 'PAID') NOT NULL DEFAULT 'CALCULATED',
    calculated_date      DATE          NOT NULL DEFAULT (CURRENT_DATE),
    approved_by          INT,
    payment_reference    VARCHAR(60),
    paid_date            DATE,
    FOREIGN KEY (specialist_id) REFERENCES specialists(specialist_id),
    FOREIGN KEY (case_id)       REFERENCES medical_cases(case_id),
    FOREIGN KEY (approved_by)   REFERENCES users(user_id)
);

-- Simple log of cost audits, budget approvals, and financial changes
CREATE TABLE cost_audit_log (
    audit_id   INT AUTO_INCREMENT PRIMARY KEY,
    case_id    INT,
    patient_id INT,
    changed_by INT          NOT NULL,
    action     VARCHAR(60)  NOT NULL,
    old_amount DECIMAL(10,2),
    new_amount DECIMAL(10,2),
    notes      VARCHAR(255),
    changed_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (case_id)    REFERENCES medical_cases(case_id),
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id),
    FOREIGN KEY (changed_by) REFERENCES users(user_id)
);

-- =====================================================================
--  5. SIMPLE SUMMARY VIEWS (computed automatically, never go out of sync)
-- =====================================================================

-- Financial overview of every case: estimated vs actual, invoiced vs paid
CREATE VIEW v_case_summary AS
SELECT
    c.case_id,
    c.patient_id,
    CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
    sp.specialty_name,
    u.full_name AS specialist_name,
    c.title,
    c.status,
    c.audit_status,
    c.approved_amount,
    COALESCE((SELECT SUM(estimated_cost)
              FROM treatment_plans
              WHERE case_id = c.case_id), 0) AS estimated_cost,
    COALESCE((SELECT SUM(actual_cost)
              FROM treatment_sessions
              WHERE case_id = c.case_id), 0) AS actual_cost,
    COALESCE((SELECT SUM(amount)
              FROM financial_transactions
              WHERE case_id = c.case_id AND transaction_type = 'INVOICE'), 0) AS total_invoiced,
    COALESCE((SELECT SUM(CASE WHEN transaction_type = 'PAYMENT' THEN amount
                              WHEN transaction_type = 'REFUND'  THEN -amount
                              ELSE 0 END)
              FROM financial_transactions
              WHERE case_id = c.case_id), 0) AS total_paid
FROM medical_cases c
JOIN patients p     ON p.patient_id    = c.patient_id
JOIN specialties sp ON sp.specialty_id = c.specialty_id
JOIN specialists s  ON s.specialist_id = c.specialist_id
JOIN users u        ON u.user_id       = s.user_id;

-- Consolidated budget and balance summary per patient across all specialties
CREATE VIEW v_patient_budget_summary AS
SELECT
    p.patient_id,
    CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
    COALESCE((SELECT approved_amount
              FROM budgets
              WHERE patient_id = p.patient_id
                AND case_id IS NULL
                AND is_current = TRUE
                AND status = 'APPROVED'
              ORDER BY budget_id DESC
              LIMIT 1), 0) AS approved_budget,
    COALESCE((SELECT SUM(estimated_cost)
              FROM v_case_summary
              WHERE patient_id = p.patient_id AND status <> 'CANCELLED'), 0) AS total_estimated,
    COALESCE((SELECT SUM(actual_cost)
              FROM v_case_summary
              WHERE patient_id = p.patient_id), 0) AS total_actual,
    COALESCE((SELECT SUM(total_invoiced)
              FROM v_case_summary
              WHERE patient_id = p.patient_id), 0) AS total_invoiced,
    COALESCE((SELECT SUM(total_paid)
              FROM v_case_summary
              WHERE patient_id = p.patient_id), 0) AS total_paid
FROM patients p;

-- =====================================================================
--  6. BASIC TRIGGERS (4 simple database-level safety rules)
-- =====================================================================

DELIMITER //

-- Trigger 1: Prevent double-booking a specialist, room, or patient
CREATE TRIGGER trg_no_double_booking
BEFORE INSERT ON appointments
FOR EACH ROW
BEGIN
    IF NEW.status IN ('PENDING', 'CONFIRMED') AND EXISTS (
        SELECT 1
        FROM appointments
        WHERE appointment_date = NEW.appointment_date
          AND status IN ('PENDING', 'CONFIRMED')
          AND start_time < NEW.end_time
          AND end_time   > NEW.start_time
          AND (
              specialist_id = NEW.specialist_id
              OR patient_id = NEW.patient_id
              OR (NEW.room_name IS NOT NULL AND room_name = NEW.room_name)
          )
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Scheduling conflict: specialist, patient, or room is already booked.';
    END IF;
END//

-- Trigger 2: Do not allow adding new session costs to a completed or cancelled case
CREATE TRIGGER trg_lock_completed_case_costs
BEFORE INSERT ON treatment_sessions
FOR EACH ROW
BEGIN
    DECLARE v_status VARCHAR(20);

    SELECT status INTO v_status
    FROM medical_cases
    WHERE case_id = NEW.case_id;

    IF v_status IN ('COMPLETED', 'CANCELLED') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot add treatment sessions to a completed or cancelled case.';
    END IF;
END//

-- Trigger 3: Only allow specialist payments for COMPLETED and APPROVED cases
CREATE TRIGGER trg_only_pay_approved_case
BEFORE INSERT ON specialist_payments
FOR EACH ROW
BEGIN
    DECLARE v_status       VARCHAR(20);
    DECLARE v_audit_status VARCHAR(20);

    SELECT status, audit_status INTO v_status, v_audit_status
    FROM medical_cases
    WHERE case_id = NEW.case_id;

    IF v_status <> 'COMPLETED' OR v_audit_status <> 'APPROVED' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Specialist payment is only allowed for completed and approved cases.';
    END IF;
END//

-- Trigger 4: Automatically log cost audit decisions when a case is approved or rejected
CREATE TRIGGER trg_log_case_audit
AFTER UPDATE ON medical_cases
FOR EACH ROW
BEGIN
    IF NEW.audit_status <> OLD.audit_status
       AND NEW.audit_status IN ('APPROVED', 'REJECTED')
       AND NEW.audited_by IS NOT NULL THEN
        INSERT INTO cost_audit_log (case_id, patient_id, changed_by, action, old_amount, new_amount, notes)
        VALUES (
            NEW.case_id,
            NEW.patient_id,
            NEW.audited_by,
            CONCAT('CASE_AUDIT_', NEW.audit_status),
            OLD.approved_amount,
            NEW.approved_amount,
            NEW.audit_notes
        );
    END IF;
END//

DELIMITER ;
