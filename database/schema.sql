-- =====================================================================
--  MEDICAL CENTER DATABASE - BEGINNER-FRIENDLY MYSQL SCHEMA
-- =====================================================================
--  15 simple tables, 2 summary views, and 4 basic triggers.
-- =====================================================================

DROP DATABASE IF EXISTS medical_center;
CREATE DATABASE medical_center;
USE medical_center;

-- =====================================================================
--  1. SPECIALTIES & STAFF
-- =====================================================================

CREATE TABLE specialties (
    specialty_id INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(50) NOT NULL UNIQUE
);

-- All clinic staff: RECEPTION, FINANCE, or SPECIALIST
-- payment_type is 'PERCENTAGE' (e.g. 60 = 60%) or 'FIXED' (e.g. 35 per session)
CREATE TABLE staff (
    staff_id     INT AUTO_INCREMENT PRIMARY KEY,
    full_name    VARCHAR(80) NOT NULL,
    role         VARCHAR(20) NOT NULL,
    specialty_id INT,
    payment_type VARCHAR(20),
    payment_rate DECIMAL(10,2),
    FOREIGN KEY (specialty_id) REFERENCES specialties(specialty_id)
);

-- =====================================================================
--  2. SHARED PATIENT RECORD
-- =====================================================================

-- One shared record per patient, used by every specialty
CREATE TABLE patients (
    patient_id    INT AUTO_INCREMENT PRIMARY KEY,
    first_name    VARCHAR(50) NOT NULL,
    last_name     VARCHAR(50) NOT NULL,
    date_of_birth DATE        NOT NULL,
    phone         VARCHAR(30) NOT NULL,
    email         VARCHAR(100),
    allergies     VARCHAR(200),
    notes         TEXT
);

-- =====================================================================
--  3. SEPARATE CASE HISTORIES, CLINICAL RECORDS, PLANS, COSTS & IMAGES
-- =====================================================================

-- One case per patient + specialty + specialist
CREATE TABLE medical_cases (
    case_id         INT AUTO_INCREMENT PRIMARY KEY,
    patient_id      INT          NOT NULL,
    specialty_id    INT          NOT NULL,
    specialist_id   INT          NOT NULL,
    title           VARCHAR(120) NOT NULL,
    diagnosis       VARCHAR(255),
    status          VARCHAR(20)  NOT NULL DEFAULT 'OPEN',          -- OPEN, IN_TREATMENT, COMPLETED
    opened_date     DATE         NOT NULL,
    audit_status    VARCHAR(20)  NOT NULL DEFAULT 'NOT_SUBMITTED', -- NOT_SUBMITTED, PENDING, APPROVED
    approved_amount DECIMAL(10,2),
    FOREIGN KEY (patient_id)    REFERENCES patients(patient_id),
    FOREIGN KEY (specialty_id)  REFERENCES specialties(specialty_id),
    FOREIGN KEY (specialist_id) REFERENCES staff(staff_id)
);

-- Specialty-specific clinical records (kept in separate tables)
CREATE TABLE dental_records (
    record_id      INT AUTO_INCREMENT PRIMARY KEY,
    case_id        INT         NOT NULL,
    visit_date     DATE        NOT NULL,
    affected_teeth VARCHAR(80),
    treatment_type VARCHAR(80),
    notes          TEXT,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

CREATE TABLE podiatry_records (
    record_id      INT AUTO_INCREMENT PRIMARY KEY,
    case_id        INT         NOT NULL,
    visit_date     DATE        NOT NULL,
    foot_area      VARCHAR(80),
    treatment_type VARCHAR(80),
    notes          TEXT,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

CREATE TABLE physio_records (
    record_id     INT AUTO_INCREMENT PRIMARY KEY,
    case_id       INT         NOT NULL,
    visit_date    DATE        NOT NULL,
    body_area     VARCHAR(80),
    exercise_plan VARCHAR(255),
    notes         TEXT,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

-- Treatment plans (ESTIMATED costs)
CREATE TABLE treatment_plans (
    plan_id        INT AUTO_INCREMENT PRIMARY KEY,
    case_id        INT           NOT NULL,
    procedure_name VARCHAR(100)  NOT NULL,
    estimated_cost DECIMAL(10,2) NOT NULL CHECK (estimated_cost >= 0),
    approved       BOOLEAN       NOT NULL DEFAULT FALSE,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

-- Delivered sessions (ACTUAL costs, kept separate from estimates)
CREATE TABLE treatment_sessions (
    session_id     INT AUTO_INCREMENT PRIMARY KEY,
    case_id        INT           NOT NULL,
    session_date   DATE          NOT NULL,
    procedure_done VARCHAR(100)  NOT NULL,
    actual_cost    DECIMAL(10,2) NOT NULL CHECK (actual_cost >= 0),
    notes          TEXT,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

-- Images & files per case (X-rays, photos, reports)
CREATE TABLE case_images (
    image_id      INT AUTO_INCREMENT PRIMARY KEY,
    case_id       INT          NOT NULL,
    file_name     VARCHAR(150) NOT NULL,
    category      VARCHAR(20)  NOT NULL, -- XRAY, PHOTO, REPORT
    description   VARCHAR(200),
    uploaded_date DATE         NOT NULL,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

-- =====================================================================
--  4. ADMINISTRATION: APPOINTMENTS, BUDGETS, PAYMENTS & COST AUDITS
-- =====================================================================

CREATE TABLE appointments (
    appointment_id   INT AUTO_INCREMENT PRIMARY KEY,
    patient_id       INT         NOT NULL,
    specialist_id    INT         NOT NULL,
    room             VARCHAR(50),
    appointment_date DATE        NOT NULL,
    start_time       TIME        NOT NULL,
    end_time         TIME        NOT NULL,
    status           VARCHAR(20) NOT NULL DEFAULT 'CONFIRMED', -- PENDING, CONFIRMED, COMPLETED, CANCELLED
    CHECK (end_time > start_time),
    FOREIGN KEY (patient_id)    REFERENCES patients(patient_id),
    FOREIGN KEY (specialist_id) REFERENCES staff(staff_id)
);

CREATE TABLE budgets (
    budget_id  INT AUTO_INCREMENT PRIMARY KEY,
    patient_id INT           NOT NULL,
    amount     DECIMAL(10,2) NOT NULL CHECK (amount >= 0),
    status     VARCHAR(20)   NOT NULL DEFAULT 'APPROVED', -- PENDING, APPROVED
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id)
);

CREATE TABLE patient_payments (
    payment_id   INT AUTO_INCREMENT PRIMARY KEY,
    case_id      INT           NOT NULL,
    amount       DECIMAL(10,2) NOT NULL CHECK (amount > 0),
    payment_date DATE          NOT NULL,
    method       VARCHAR(20)   NOT NULL, -- CASH, CARD, TRANSFER
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

-- One payment per completed & approved case (UNIQUE prevents paying twice)
CREATE TABLE specialist_payments (
    payment_id    INT AUTO_INCREMENT PRIMARY KEY,
    specialist_id INT           NOT NULL,
    case_id       INT           NOT NULL UNIQUE,
    amount        DECIMAL(10,2) NOT NULL CHECK (amount >= 0),
    status        VARCHAR(20)   NOT NULL DEFAULT 'CALCULATED', -- CALCULATED, PAID
    paid_date     DATE,
    FOREIGN KEY (specialist_id) REFERENCES staff(staff_id),
    FOREIGN KEY (case_id)       REFERENCES medical_cases(case_id)
);

-- Simple history table filled automatically by trg_log_cost_audit
CREATE TABLE cost_audit_log (
    audit_id   INT AUTO_INCREMENT PRIMARY KEY,
    case_id    INT           NOT NULL,
    old_amount DECIMAL(10,2),
    new_amount DECIMAL(10,2),
    action     VARCHAR(40)   NOT NULL,
    logged_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (case_id) REFERENCES medical_cases(case_id)
);

-- =====================================================================
--  5. SIMPLE SUMMARY VIEWS
-- =====================================================================

-- Estimated vs actual vs paid for each case
CREATE VIEW v_case_summary AS
SELECT
    c.case_id,
    c.patient_id,
    CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
    sp.name                                AS specialty,
    s.full_name                            AS specialist,
    c.status,
    c.audit_status,
    c.approved_amount,
    COALESCE((SELECT SUM(estimated_cost) FROM treatment_plans    WHERE case_id = c.case_id), 0) AS estimated_cost,
    COALESCE((SELECT SUM(actual_cost)    FROM treatment_sessions WHERE case_id = c.case_id), 0) AS actual_cost,
    COALESCE((SELECT SUM(amount)         FROM patient_payments   WHERE case_id = c.case_id), 0) AS total_paid
FROM medical_cases c
JOIN patients p     ON p.patient_id   = c.patient_id
JOIN specialties sp ON sp.specialty_id = c.specialty_id
JOIN staff s        ON s.staff_id     = c.specialist_id;

-- Budget, total costs, and balance per patient across all specialties
CREATE VIEW v_patient_summary AS
SELECT
    p.patient_id,
    CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
    COALESCE((SELECT SUM(amount)         FROM budgets        WHERE patient_id = p.patient_id AND status = 'APPROVED'), 0) AS budget,
    COALESCE((SELECT SUM(estimated_cost) FROM v_case_summary WHERE patient_id = p.patient_id), 0) AS total_estimated,
    COALESCE((SELECT SUM(actual_cost)    FROM v_case_summary WHERE patient_id = p.patient_id), 0) AS total_actual,
    COALESCE((SELECT SUM(total_paid)     FROM v_case_summary WHERE patient_id = p.patient_id), 0) AS total_paid
FROM patients p;

-- =====================================================================
--  6. BASIC TRIGGERS (4 simple safety rules)
-- =====================================================================

DELIMITER //

-- 1. Block overlapping appointments for the same specialist, patient, or room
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
          AND (specialist_id = NEW.specialist_id OR patient_id = NEW.patient_id OR room = NEW.room)
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Time slot already booked.';
    END IF;
END//

-- 2. Block adding new session costs to a completed case
CREATE TRIGGER trg_lock_completed_case
BEFORE INSERT ON treatment_sessions
FOR EACH ROW
BEGIN
    IF (SELECT status FROM medical_cases WHERE case_id = NEW.case_id) = 'COMPLETED' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot add sessions to a completed case.';
    END IF;
END//

-- 3. Only allow specialist payments for COMPLETED and APPROVED cases
CREATE TRIGGER trg_only_pay_approved_case
BEFORE INSERT ON specialist_payments
FOR EACH ROW
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM medical_cases
        WHERE case_id = NEW.case_id AND status = 'COMPLETED' AND audit_status = 'APPROVED'
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Case must be COMPLETED and APPROVED before paying specialist.';
    END IF;
END//

-- 4. Automatically log when a case cost is approved or rejected
CREATE TRIGGER trg_log_cost_audit
AFTER UPDATE ON medical_cases
FOR EACH ROW
BEGIN
    IF NEW.audit_status <> OLD.audit_status AND NEW.audit_status IN ('APPROVED', 'REJECTED') THEN
        INSERT INTO cost_audit_log (case_id, old_amount, new_amount, action)
        VALUES (NEW.case_id, OLD.approved_amount, NEW.approved_amount, NEW.audit_status);
    END IF;
END//

DELIMITER ;
