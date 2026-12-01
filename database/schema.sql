-- =====================================================================
--  MEDICAL CENTER MANAGEMENT SYSTEM  -  DATABASE SCHEMA  (MySQL 8.0+)
-- =====================================================================
--  Contents
--    1. Tables        (security, organisation, patients, clinical,
--                      scheduling, finance, audit, configuration)
--    2. Views         (financial summaries, appointment list, eligibility)
--    3. Procedures    (code generation, audit helper, payment calculation)
--    4. Triggers      (generated IDs, scheduling conflicts, cost freeze,
--                      financial audit trail, append-only audit log)
--
--  How to load
--    python setup_db.py                 (creates the database, loads this
--                                        file and seed.sql)
--  or by hand
--    mysql -u root -p -e "CREATE DATABASE medical_center CHARACTER SET utf8mb4"
--    mysql -u root -p medical_center < database/schema.sql
--    mysql -u root -p medical_center < database/seed.sql
-- =====================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

DROP VIEW IF EXISTS v_payment_eligible_case;
DROP VIEW IF EXISTS v_appointment;
DROP VIEW IF EXISTS v_patient_financials;
DROP VIEW IF EXISTS v_case_financials;

DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS specialist_payment;
DROP TABLE IF EXISTS financial_transaction;
DROP TABLE IF EXISTS budget;
DROP TABLE IF EXISTS notification;
DROP TABLE IF EXISTS appointment;
DROP TABLE IF EXISTS attachment;
DROP TABLE IF EXISTS treatment_session;
DROP TABLE IF EXISTS treatment_plan_item;
DROP TABLE IF EXISTS treatment_plan;
DROP TABLE IF EXISTS clinical_record_value;
DROP TABLE IF EXISTS clinical_record;
DROP TABLE IF EXISTS medical_case;
DROP TABLE IF EXISTS lock_request;
DROP TABLE IF EXISTS record_lock;
DROP TABLE IF EXISTS patient;
DROP TABLE IF EXISTS room;
DROP TABLE IF EXISTS specialist;
DROP TABLE IF EXISTS payment_rule;
DROP TABLE IF EXISTS template_field;
DROP TABLE IF EXISTS specialty;
DROP TABLE IF EXISTS department;
DROP TABLE IF EXISTS app_user;
DROP TABLE IF EXISTS role_permission;
DROP TABLE IF EXISTS permission;
DROP TABLE IF EXISTS role;
DROP TABLE IF EXISTS system_setting;
DROP TABLE IF EXISTS code_sequence;

DROP PROCEDURE IF EXISTS sp_next_code;
DROP PROCEDURE IF EXISTS sp_audit;
DROP PROCEDURE IF EXISTS sp_assert_case_open;
DROP PROCEDURE IF EXISTS sp_calculate_specialist_payment;

SET FOREIGN_KEY_CHECKS = 1;


-- =====================================================================
--  1. TABLES
-- =====================================================================

-- ---------- 1.1 Security: roles, permissions, users -------------------

CREATE TABLE role (
    role_id      INT          NOT NULL AUTO_INCREMENT,
    code         VARCHAR(30)  NOT NULL,
    name         VARCHAR(60)  NOT NULL,
    description  VARCHAR(255) NULL,
    PRIMARY KEY (role_id),
    UNIQUE KEY uq_role_code (code)
) ENGINE=InnoDB;

CREATE TABLE permission (
    permission_id INT          NOT NULL AUTO_INCREMENT,
    code          VARCHAR(40)  NOT NULL,
    description   VARCHAR(255) NOT NULL,
    PRIMARY KEY (permission_id),
    UNIQUE KEY uq_permission_code (code)
) ENGINE=InnoDB;

-- M:N between role and permission
CREATE TABLE role_permission (
    role_id       INT NOT NULL,
    permission_id INT NOT NULL,
    PRIMARY KEY (role_id, permission_id),
    CONSTRAINT fk_rp_role FOREIGN KEY (role_id)
        REFERENCES role (role_id) ON DELETE CASCADE,
    CONSTRAINT fk_rp_permission FOREIGN KEY (permission_id)
        REFERENCES permission (permission_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE app_user (
    user_id        INT          NOT NULL AUTO_INCREMENT,
    username       VARCHAR(40)  NOT NULL,
    password_hash  VARCHAR(255) NOT NULL,          -- salted PBKDF2 hash, never plain text
    full_name      VARCHAR(100) NOT NULL,
    email          VARCHAR(120) NOT NULL,
    role_id        INT          NOT NULL,
    is_active      BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at  DATETIME     NULL,
    PRIMARY KEY (user_id),
    UNIQUE KEY uq_user_username (username),
    UNIQUE KEY uq_user_email (email),
    CONSTRAINT fk_user_role FOREIGN KEY (role_id) REFERENCES role (role_id),
    CONSTRAINT chk_user_email CHECK (email LIKE '_%@_%._%')
) ENGINE=InnoDB;


-- ---------- 1.2 Organisation: departments, specialties, specialists ---

CREATE TABLE department (
    department_id INT          NOT NULL AUTO_INCREMENT,
    name          VARCHAR(80)  NOT NULL,
    description   VARCHAR(255) NULL,
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    PRIMARY KEY (department_id),
    UNIQUE KEY uq_department_name (name)
) ENGINE=InnoDB;

CREATE TABLE specialty (
    specialty_id  INT          NOT NULL AUTO_INCREMENT,
    department_id INT          NOT NULL,
    name          VARCHAR(80)  NOT NULL,
    code_prefix   CHAR(3)      NOT NULL,           -- used for case IDs: DEN-001, POD-001
    description   VARCHAR(255) NULL,
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    PRIMARY KEY (specialty_id),
    UNIQUE KEY uq_specialty_name (name),
    UNIQUE KEY uq_specialty_prefix (code_prefix),
    CONSTRAINT fk_specialty_department FOREIGN KEY (department_id)
        REFERENCES department (department_id),
    CONSTRAINT chk_specialty_prefix CHECK (code_prefix REGEXP '^[A-Z]{3}$')
) ENGINE=InnoDB;

-- The clinical template of a specialty: one row per form field.
-- Adding a specialty or a field is an INSERT, not a schema change.
CREATE TABLE template_field (
    field_id     INT          NOT NULL AUTO_INCREMENT,
    specialty_id INT          NOT NULL,
    field_key    VARCHAR(40)  NOT NULL,
    label        VARCHAR(80)  NOT NULL,
    field_type   ENUM('TEXT','TEXTAREA','NUMBER','SELECT','CHECKBOX',
                      'TOOTH_CHART','FOOT_CHART') NOT NULL DEFAULT 'TEXT',
    options      VARCHAR(500) NULL,                -- choices for SELECT, separated by |
    is_required  BOOLEAN      NOT NULL DEFAULT FALSE,
    sort_order   INT          NOT NULL DEFAULT 0,
    is_active    BOOLEAN      NOT NULL DEFAULT TRUE,
    PRIMARY KEY (field_id),
    UNIQUE KEY uq_field_key (specialty_id, field_key),
    CONSTRAINT fk_field_specialty FOREIGN KEY (specialty_id)
        REFERENCES specialty (specialty_id),
    CONSTRAINT chk_field_key CHECK (field_key REGEXP '^[a-z][a-z0-9_]*$'),
    CONSTRAINT chk_field_options CHECK (field_type <> 'SELECT' OR options IS NOT NULL)
) ENGINE=InnoDB;

-- Configurable specialist remuneration rules
CREATE TABLE payment_rule (
    rule_id      INT           NOT NULL AUTO_INCREMENT,
    name         VARCHAR(80)   NOT NULL,
    rule_type    ENUM('PERCENTAGE','FIXED_PER_PROCEDURE') NOT NULL,
    rate_percent DECIMAL(5,2)  NULL,               -- e.g. 60.00 = 60 % of eligible amount
    fixed_fee    DECIMAL(10,2) NULL,               -- e.g. 35.00 per delivered session
    is_active    BOOLEAN       NOT NULL DEFAULT TRUE,
    PRIMARY KEY (rule_id),
    UNIQUE KEY uq_rule_name (name),
    CONSTRAINT chk_rule_rate CHECK (rate_percent IS NULL OR rate_percent BETWEEN 0 AND 100),
    CONSTRAINT chk_rule_fee  CHECK (fixed_fee IS NULL OR fixed_fee >= 0),
    CONSTRAINT chk_rule_shape CHECK (
        (rule_type = 'PERCENTAGE'          AND rate_percent IS NOT NULL AND fixed_fee IS NULL) OR
        (rule_type = 'FIXED_PER_PROCEDURE' AND fixed_fee IS NOT NULL    AND rate_percent IS NULL))
) ENGINE=InnoDB;

-- A specialist IS-A user (1:1) who practises one specialty
CREATE TABLE specialist (
    specialist_id   INT         NOT NULL AUTO_INCREMENT,
    user_id         INT         NOT NULL,
    specialty_id    INT         NOT NULL,
    license_number  VARCHAR(40) NOT NULL,
    phone           VARCHAR(30) NULL,
    payment_rule_id INT         NOT NULL,
    PRIMARY KEY (specialist_id),
    UNIQUE KEY uq_specialist_user (user_id),
    UNIQUE KEY uq_specialist_license (license_number),
    -- target of the composite foreign key in medical_case
    UNIQUE KEY uq_specialist_specialty (specialist_id, specialty_id),
    CONSTRAINT fk_specialist_user FOREIGN KEY (user_id) REFERENCES app_user (user_id),
    CONSTRAINT fk_specialist_specialty FOREIGN KEY (specialty_id)
        REFERENCES specialty (specialty_id),
    CONSTRAINT fk_specialist_rule FOREIGN KEY (payment_rule_id)
        REFERENCES payment_rule (rule_id)
) ENGINE=InnoDB;

CREATE TABLE room (
    room_id       INT         NOT NULL AUTO_INCREMENT,
    name          VARCHAR(60) NOT NULL,
    department_id INT         NULL,
    is_active     BOOLEAN     NOT NULL DEFAULT TRUE,
    PRIMARY KEY (room_id),
    UNIQUE KEY uq_room_name (name),
    CONSTRAINT fk_room_department FOREIGN KEY (department_id)
        REFERENCES department (department_id)
) ENGINE=InnoDB;


-- ---------- 1.3 Patients and record locking ---------------------------

CREATE TABLE patient (
    patient_id              INT          NOT NULL AUTO_INCREMENT,
    patient_code            VARCHAR(12)  NOT NULL DEFAULT '',   -- PAT-0001, set by trigger
    registration_date       DATE         NOT NULL DEFAULT (CURRENT_DATE),
    first_name              VARCHAR(60)  NOT NULL,
    last_name               VARCHAR(60)  NOT NULL,
    date_of_birth           DATE         NOT NULL,
    phone                   VARCHAR(30)  NOT NULL,
    email                   VARCHAR(120) NULL,
    address                 VARCHAR(255) NULL,
    emergency_contact_name  VARCHAR(100) NULL,
    emergency_contact_phone VARCHAR(30)  NULL,
    allergies               VARCHAR(255) NULL,
    medical_notes           TEXT         NULL,
    row_version             INT          NOT NULL DEFAULT 1,    -- optimistic concurrency check
    created_by              INT          NULL,
    created_at              DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                         ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (patient_id),
    UNIQUE KEY uq_patient_code (patient_code),
    KEY ix_patient_name (last_name, first_name),
    CONSTRAINT fk_patient_created_by FOREIGN KEY (created_by) REFERENCES app_user (user_id),
    CONSTRAINT chk_patient_names CHECK (CHAR_LENGTH(TRIM(first_name)) > 0
                                    AND CHAR_LENGTH(TRIM(last_name)) > 0),
    CONSTRAINT chk_patient_dob   CHECK (date_of_birth <= registration_date),
    CONSTRAINT chk_patient_email CHECK (email IS NULL OR email LIKE '_%@_%._%')
) ENGINE=InnoDB;

-- One row per patient that is currently open for editing.
-- patient_id is the PRIMARY KEY, so the database itself guarantees that a
-- patient can never have two editing locks at the same time.
CREATE TABLE record_lock (
    patient_id INT      NOT NULL,
    locked_by  INT      NOT NULL,
    lock_start DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,                  -- lease: an abandoned lock stops counting
    PRIMARY KEY (patient_id),
    CONSTRAINT fk_lock_patient FOREIGN KEY (patient_id)
        REFERENCES patient (patient_id) ON DELETE CASCADE,
    CONSTRAINT fk_lock_user FOREIGN KEY (locked_by) REFERENCES app_user (user_id),
    CONSTRAINT chk_lock_window CHECK (expires_at > lock_start)
) ENGINE=InnoDB;

-- Users waiting for a locked record ("request access")
CREATE TABLE lock_request (
    request_id   INT      NOT NULL AUTO_INCREMENT,
    patient_id   INT      NOT NULL,
    requested_by INT      NOT NULL,
    requested_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status       ENUM('WAITING','RESOLVED') NOT NULL DEFAULT 'WAITING',
    PRIMARY KEY (request_id),
    KEY ix_lockreq_patient (patient_id, status),
    CONSTRAINT fk_lockreq_patient FOREIGN KEY (patient_id)
        REFERENCES patient (patient_id) ON DELETE CASCADE,
    CONSTRAINT fk_lockreq_user FOREIGN KEY (requested_by) REFERENCES app_user (user_id)
) ENGINE=InnoDB;


-- ---------- 1.4 Clinical: cases, records, plans, sessions, files ------

CREATE TABLE medical_case (
    case_id                   INT           NOT NULL AUTO_INCREMENT,
    case_code                 VARCHAR(12)   NOT NULL DEFAULT '',  -- DEN-001, set by trigger
    patient_id                INT           NOT NULL,
    specialty_id              INT           NOT NULL,
    responsible_specialist_id INT           NOT NULL,
    title                     VARCHAR(150)  NOT NULL,
    diagnosis                 TEXT          NULL,
    status       ENUM('OPEN','IN_TREATMENT','COMPLETED','CANCELLED') NOT NULL DEFAULT 'OPEN',
    opened_date               DATE          NOT NULL DEFAULT (CURRENT_DATE),
    completed_date            DATE          NULL,
    variance_explanation      TEXT          NULL,   -- why actual differs from estimate
    -- financial audit of the completed case
    audit_status ENUM('NOT_SUBMITTED','PENDING','APPROVED','REJECTED')
                                            NOT NULL DEFAULT 'NOT_SUBMITTED',
    approved_amount           DECIMAL(10,2) NULL,   -- eligible amount fixed at approval
    audited_by                INT           NULL,
    audited_at                DATETIME      NULL,
    audit_notes               VARCHAR(500)  NULL,
    created_by                INT           NOT NULL,
    created_at                DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at                DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP
                                            ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (case_id),
    UNIQUE KEY uq_case_code (case_code),
    KEY ix_case_patient (patient_id),
    KEY ix_case_status (status, audit_status),
    CONSTRAINT fk_case_patient FOREIGN KEY (patient_id) REFERENCES patient (patient_id),
    CONSTRAINT fk_case_specialty FOREIGN KEY (specialty_id)
        REFERENCES specialty (specialty_id),
    -- Composite FK: the responsible specialist must practise the case's specialty
    CONSTRAINT fk_case_specialist FOREIGN KEY (responsible_specialist_id, specialty_id)
        REFERENCES specialist (specialist_id, specialty_id),
    CONSTRAINT fk_case_auditor FOREIGN KEY (audited_by) REFERENCES app_user (user_id),
    CONSTRAINT fk_case_creator FOREIGN KEY (created_by) REFERENCES app_user (user_id),
    CONSTRAINT chk_case_dates CHECK (completed_date IS NULL OR completed_date >= opened_date),
    CONSTRAINT chk_case_completed CHECK (status <> 'COMPLETED' OR completed_date IS NOT NULL),
    -- only a completed case can be in (or past) financial audit
    CONSTRAINT chk_case_audit CHECK (audit_status = 'NOT_SUBMITTED' OR status = 'COMPLETED'),
    CONSTRAINT chk_case_approved CHECK (
        (audit_status =  'APPROVED' AND approved_amount IS NOT NULL AND approved_amount >= 0) OR
        (audit_status <> 'APPROVED' AND approved_amount IS NULL))
) ENGINE=InnoDB;

-- One clinical record per visit. Common fields are columns; the
-- specialty-specific fields live in clinical_record_value.
CREATE TABLE clinical_record (
    record_id    INT      NOT NULL AUTO_INCREMENT,
    case_id      INT      NOT NULL,
    visit_date   DATE     NOT NULL,
    observations TEXT     NOT NULL,
    notes        TEXT     NULL,
    recorded_by  INT      NOT NULL,
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (record_id),
    KEY ix_record_case (case_id, visit_date),
    CONSTRAINT fk_record_case FOREIGN KEY (case_id) REFERENCES medical_case (case_id),
    CONSTRAINT fk_record_user FOREIGN KEY (recorded_by) REFERENCES app_user (user_id)
) ENGINE=InnoDB;

CREATE TABLE clinical_record_value (
    record_id  INT  NOT NULL,
    field_id   INT  NOT NULL,
    value_text TEXT NOT NULL,
    PRIMARY KEY (record_id, field_id),
    CONSTRAINT fk_value_record FOREIGN KEY (record_id)
        REFERENCES clinical_record (record_id) ON DELETE CASCADE,
    CONSTRAINT fk_value_field FOREIGN KEY (field_id) REFERENCES template_field (field_id)
) ENGINE=InnoDB;

-- One treatment plan per case; its items carry the ESTIMATED costs
CREATE TABLE treatment_plan (
    plan_id         INT          NOT NULL AUTO_INCREMENT,
    case_id         INT          NOT NULL,
    summary         VARCHAR(255) NULL,
    approval_status ENUM('DRAFT','PROPOSED','APPROVED','REJECTED') NOT NULL DEFAULT 'DRAFT',
    proposed_at     DATETIME     NULL,
    decided_by      INT          NULL,
    decided_at      DATETIME     NULL,
    decision_notes  VARCHAR(255) NULL,
    created_by      INT          NOT NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (plan_id),
    UNIQUE KEY uq_plan_case (case_id),
    CONSTRAINT fk_plan_case FOREIGN KEY (case_id) REFERENCES medical_case (case_id),
    CONSTRAINT fk_plan_decider FOREIGN KEY (decided_by) REFERENCES app_user (user_id),
    CONSTRAINT fk_plan_creator FOREIGN KEY (created_by) REFERENCES app_user (user_id),
    CONSTRAINT chk_plan_decision CHECK (
        approval_status NOT IN ('APPROVED','REJECTED') OR decided_by IS NOT NULL)
) ENGINE=InnoDB;

CREATE TABLE treatment_plan_item (
    item_id          INT           NOT NULL AUTO_INCREMENT,
    plan_id          INT           NOT NULL,
    procedure_name   VARCHAR(120)  NOT NULL,
    sessions_planned SMALLINT      NOT NULL DEFAULT 1,
    estimated_cost   DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (item_id),
    KEY ix_item_plan (plan_id),
    CONSTRAINT fk_item_plan FOREIGN KEY (plan_id) REFERENCES treatment_plan (plan_id),
    CONSTRAINT chk_item_sessions CHECK (sessions_planned >= 1),
    CONSTRAINT chk_item_cost CHECK (estimated_cost >= 0)
) ENGINE=InnoDB;

-- A delivered treatment session; carries the ACTUAL cost
CREATE TABLE treatment_session (
    session_id          INT           NOT NULL AUTO_INCREMENT,
    case_id             INT           NOT NULL,
    plan_item_id        INT           NULL,
    session_date        DATE          NOT NULL,
    procedure_performed VARCHAR(120)  NOT NULL,
    progress_notes      TEXT          NULL,
    actual_cost         DECIMAL(10,2) NOT NULL,
    performed_by        INT           NOT NULL,
    created_at          DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (session_id),
    KEY ix_session_case (case_id, session_date),
    CONSTRAINT fk_session_case FOREIGN KEY (case_id) REFERENCES medical_case (case_id),
    CONSTRAINT fk_session_item FOREIGN KEY (plan_item_id)
        REFERENCES treatment_plan_item (item_id) ON DELETE SET NULL,
    CONSTRAINT fk_session_specialist FOREIGN KEY (performed_by)
        REFERENCES specialist (specialist_id),
    CONSTRAINT chk_session_cost CHECK (actual_cost >= 0)
) ENGINE=InnoDB;

-- File metadata; the bytes are stored on disk under a random name
CREATE TABLE attachment (
    attachment_id INT          NOT NULL AUTO_INCREMENT,
    case_id       INT          NOT NULL,
    stored_name   CHAR(36)     NOT NULL,           -- random UUID file name on disk
    original_name VARCHAR(255) NOT NULL,
    mime_type     VARCHAR(100) NOT NULL,
    size_bytes    INT          NOT NULL,
    category      ENUM('XRAY','PHOTO','REPORT','OTHER') NOT NULL DEFAULT 'OTHER',
    description   VARCHAR(255) NOT NULL,
    uploaded_by   INT          NOT NULL,
    uploaded_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (attachment_id),
    UNIQUE KEY uq_attachment_stored (stored_name),
    KEY ix_attachment_case (case_id),
    CONSTRAINT fk_attachment_case FOREIGN KEY (case_id) REFERENCES medical_case (case_id),
    CONSTRAINT fk_attachment_user FOREIGN KEY (uploaded_by) REFERENCES app_user (user_id),
    CONSTRAINT chk_attachment_size CHECK (size_bytes > 0)
) ENGINE=InnoDB;


-- ---------- 1.5 Scheduling: appointments and reminders ----------------

CREATE TABLE appointment (
    appointment_id        INT          NOT NULL AUTO_INCREMENT,
    appointment_code      VARCHAR(12)  NOT NULL DEFAULT '',   -- APT-1001, set by trigger
    patient_id            INT          NOT NULL,
    specialist_id         INT          NOT NULL,   -- department follows from the specialist
    room_id               INT          NULL,
    case_id               INT          NULL,
    start_at              DATETIME     NOT NULL,
    duration_minutes      SMALLINT     NOT NULL DEFAULT 30,
    end_at                DATETIME     GENERATED ALWAYS AS
                              (start_at + INTERVAL duration_minutes MINUTE) STORED,
    appointment_type      VARCHAR(40)  NOT NULL DEFAULT 'Initial consultation',
    status ENUM('PENDING','CONFIRMED','COMPLETED','CANCELLED','MISSED')
                                       NOT NULL DEFAULT 'PENDING',
    reminder_method       ENUM('EMAIL','SMS','NONE') NOT NULL DEFAULT 'EMAIL',
    reminder_hours_before SMALLINT     NOT NULL DEFAULT 24,
    notes                 VARCHAR(255) NULL,
    created_by            INT          NOT NULL,
    created_at            DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at            DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                                       ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (appointment_id),
    UNIQUE KEY uq_appointment_code (appointment_code),
    KEY ix_appt_specialist_time (specialist_id, start_at),
    KEY ix_appt_patient_time (patient_id, start_at),
    KEY ix_appt_room_time (room_id, start_at),
    CONSTRAINT fk_appt_patient FOREIGN KEY (patient_id) REFERENCES patient (patient_id),
    CONSTRAINT fk_appt_specialist FOREIGN KEY (specialist_id)
        REFERENCES specialist (specialist_id),
    CONSTRAINT fk_appt_room FOREIGN KEY (room_id) REFERENCES room (room_id),
    CONSTRAINT fk_appt_case FOREIGN KEY (case_id) REFERENCES medical_case (case_id),
    CONSTRAINT fk_appt_creator FOREIGN KEY (created_by) REFERENCES app_user (user_id),
    CONSTRAINT chk_appt_duration CHECK (duration_minutes BETWEEN 5 AND 480),
    CONSTRAINT chk_appt_reminder CHECK (reminder_hours_before BETWEEN 0 AND 336)
) ENGINE=InnoDB;

-- Reminder log: one row per reminder the system tried to deliver
CREATE TABLE notification (
    notification_id INT          NOT NULL AUTO_INCREMENT,
    appointment_id  INT          NOT NULL,
    channel         ENUM('EMAIL','SMS') NOT NULL,
    recipient       VARCHAR(120) NOT NULL,
    for_start_at    DATETIME     NOT NULL,         -- appointment time the reminder was about
    subject         VARCHAR(150) NOT NULL,
    body            TEXT         NOT NULL,
    status          ENUM('PENDING','SENT','FAILED') NOT NULL DEFAULT 'PENDING',
    error_message   VARCHAR(255) NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sent_at         DATETIME     NULL,
    PRIMARY KEY (notification_id),
    KEY ix_notification_appt (appointment_id, for_start_at, status),
    CONSTRAINT fk_notification_appt FOREIGN KEY (appointment_id)
        REFERENCES appointment (appointment_id) ON DELETE CASCADE
) ENGINE=InnoDB;


-- ---------- 1.6 Finance: budgets, transactions, specialist payments ---

-- A budget belongs to a patient (case_id NULL = overall patient budget)
-- or to one case of that patient. Budgets are never overwritten: a change
-- closes the current row (effective_to) and inserts a new one.
CREATE TABLE budget (
    budget_id        INT           NOT NULL AUTO_INCREMENT,
    patient_id       INT           NOT NULL,
    case_id          INT           NULL,
    allocated_amount DECIMAL(10,2) NOT NULL,       -- what the patient has allocated
    approved_amount  DECIMAL(10,2) NULL,           -- approval limit set by the center
    status           ENUM('PENDING','APPROVED','REJECTED') NOT NULL DEFAULT 'PENDING',
    effective_from   DATE          NOT NULL DEFAULT (CURRENT_DATE),
    effective_to     DATE          NULL,           -- NULL = current budget
    notes            VARCHAR(255)  NULL,
    created_by       INT           NOT NULL,
    created_at       DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decided_by       INT           NULL,
    decided_at       DATETIME      NULL,
    -- one CURRENT budget per patient / per case (NULLs are ignored by UNIQUE)
    current_scope    VARCHAR(30) GENERATED ALWAYS AS (
        IF(effective_to IS NULL, CONCAT(patient_id, ':', IFNULL(case_id, 0)), NULL)) STORED,
    PRIMARY KEY (budget_id),
    UNIQUE KEY uq_budget_current (current_scope),
    KEY ix_budget_patient (patient_id),
    CONSTRAINT fk_budget_patient FOREIGN KEY (patient_id) REFERENCES patient (patient_id),
    CONSTRAINT fk_budget_case FOREIGN KEY (case_id) REFERENCES medical_case (case_id),
    CONSTRAINT fk_budget_creator FOREIGN KEY (created_by) REFERENCES app_user (user_id),
    CONSTRAINT fk_budget_decider FOREIGN KEY (decided_by) REFERENCES app_user (user_id),
    CONSTRAINT chk_budget_allocated CHECK (allocated_amount >= 0),
    CONSTRAINT chk_budget_approved CHECK (
        approved_amount IS NULL OR approved_amount BETWEEN 0 AND allocated_amount),
    CONSTRAINT chk_budget_dates CHECK (effective_to IS NULL OR effective_to >= effective_from),
    CONSTRAINT chk_budget_decision CHECK (
        (status = 'PENDING') OR
        (status = 'APPROVED' AND approved_amount IS NOT NULL AND decided_by IS NOT NULL) OR
        (status = 'REJECTED' AND decided_by IS NOT NULL))
) ENGINE=InnoDB;

-- Money ledger of a case. Invoices (what the patient owes) and payments
-- (what the patient paid) are separate rows, so "invoiced", "paid" and
-- "outstanding" are always computed, never typed in.
-- Rows are voided, never deleted.
CREATE TABLE financial_transaction (
    transaction_id INT           NOT NULL AUTO_INCREMENT,
    reference      VARCHAR(20)   NOT NULL DEFAULT '',   -- INV-0001 / PAY-0001, set by trigger
    case_id        INT           NOT NULL,
    tx_type        ENUM('INVOICE','PAYMENT','REFUND') NOT NULL,
    amount         DECIMAL(10,2) NOT NULL,
    tx_date        DATE          NOT NULL DEFAULT (CURRENT_DATE),
    method         ENUM('CASH','CARD','TRANSFER','INSURANCE') NULL,
    status         ENUM('POSTED','VOID') NOT NULL DEFAULT 'POSTED',
    notes          VARCHAR(255)  NULL,
    recorded_by    INT           NOT NULL,
    created_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    voided_by      INT           NULL,
    voided_at      DATETIME      NULL,
    void_reason    VARCHAR(255)  NULL,
    PRIMARY KEY (transaction_id),
    UNIQUE KEY uq_tx_reference (reference),
    KEY ix_tx_case (case_id, tx_type, status),
    KEY ix_tx_date (tx_date),
    CONSTRAINT fk_tx_case FOREIGN KEY (case_id) REFERENCES medical_case (case_id),
    CONSTRAINT fk_tx_recorder FOREIGN KEY (recorded_by) REFERENCES app_user (user_id),
    CONSTRAINT fk_tx_voider FOREIGN KEY (voided_by) REFERENCES app_user (user_id),
    CONSTRAINT chk_tx_amount CHECK (amount > 0),
    CONSTRAINT chk_tx_method CHECK (tx_type = 'INVOICE' OR method IS NOT NULL),
    CONSTRAINT chk_tx_void CHECK (
        status = 'POSTED' OR (voided_by IS NOT NULL AND void_reason IS NOT NULL))
) ENGINE=InnoDB;

-- What the center owes a specialist for one completed + approved case.
-- The rule values are copied in, so later rule changes do not rewrite history.
CREATE TABLE specialist_payment (
    payment_id        INT           NOT NULL AUTO_INCREMENT,
    specialist_id     INT           NOT NULL,
    case_id           INT           NOT NULL,
    rule_id           INT           NOT NULL,
    calculation_basis ENUM('PERCENTAGE','FIXED_PER_PROCEDURE') NOT NULL,
    eligible_amount   DECIMAL(10,2) NOT NULL,      -- approved amount of the case
    rate_percent      DECIMAL(5,2)  NULL,
    fixed_fee         DECIMAL(10,2) NULL,
    procedure_count   INT           NOT NULL DEFAULT 0,
    amount            DECIMAL(10,2) NOT NULL,
    status            ENUM('CALCULATED','APPROVED','PAID','VOID') NOT NULL DEFAULT 'CALCULATED',
    calculated_by     INT           NOT NULL,
    calculated_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    approved_by       INT           NULL,
    approved_at       DATETIME      NULL,
    payment_reference VARCHAR(60)   NULL,          -- bank transfer / payroll reference
    paid_at           DATETIME      NULL,
    -- at most one non-void payment per case
    active_case_id    INT GENERATED ALWAYS AS (IF(status = 'VOID', NULL, case_id)) STORED,
    PRIMARY KEY (payment_id),
    UNIQUE KEY uq_payment_active_case (active_case_id),
    KEY ix_payment_specialist (specialist_id, status),
    CONSTRAINT fk_spay_specialist FOREIGN KEY (specialist_id)
        REFERENCES specialist (specialist_id),
    CONSTRAINT fk_spay_case FOREIGN KEY (case_id) REFERENCES medical_case (case_id),
    CONSTRAINT fk_spay_rule FOREIGN KEY (rule_id) REFERENCES payment_rule (rule_id),
    CONSTRAINT fk_spay_calc FOREIGN KEY (calculated_by) REFERENCES app_user (user_id),
    CONSTRAINT fk_spay_approver FOREIGN KEY (approved_by) REFERENCES app_user (user_id),
    CONSTRAINT chk_spay_amounts CHECK (eligible_amount >= 0 AND amount >= 0),
    CONSTRAINT chk_spay_approved CHECK (
        status NOT IN ('APPROVED','PAID') OR approved_by IS NOT NULL),
    CONSTRAINT chk_spay_paid CHECK (status <> 'PAID' OR payment_reference IS NOT NULL)
) ENGINE=InnoDB;


-- ---------- 1.7 Audit trail and configuration -------------------------

-- Append-only (triggers at the end of this file reject UPDATE and DELETE).
-- patient_id / case_id are plain columns on purpose: the log must not
-- depend on the rows it describes.
CREATE TABLE audit_log (
    audit_id   BIGINT      NOT NULL AUTO_INCREMENT,
    user_id    INT         NULL,
    entity     VARCHAR(40) NOT NULL,
    entity_id  BIGINT      NULL,
    action     VARCHAR(30) NOT NULL,
    patient_id INT         NULL,
    case_id    INT         NULL,
    old_value  JSON        NULL,
    new_value  JSON        NULL,
    created_at DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (audit_id),
    KEY ix_audit_entity (entity, entity_id),
    KEY ix_audit_case (case_id),
    KEY ix_audit_patient (patient_id),
    KEY ix_audit_time (created_at),
    CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES app_user (user_id)
) ENGINE=InnoDB;

CREATE TABLE system_setting (
    setting_key   VARCHAR(50)  NOT NULL,
    setting_value VARCHAR(255) NOT NULL,
    description   VARCHAR(255) NOT NULL,
    updated_by    INT          NULL,
    updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                               ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (setting_key),
    CONSTRAINT fk_setting_user FOREIGN KEY (updated_by) REFERENCES app_user (user_id)
) ENGINE=InnoDB;

-- Counters behind the human-readable IDs (PAT-0001, DEN-001, APT-1001 ...)
CREATE TABLE code_sequence (
    prefix     VARCHAR(10) NOT NULL,
    last_number INT         NOT NULL DEFAULT 0,
    PRIMARY KEY (prefix)
) ENGINE=InnoDB;


-- =====================================================================
--  2. VIEWS
-- =====================================================================

-- Money picture of every case: estimate vs actual, invoiced vs paid.
-- Each source is aggregated in its own subquery first so that joining
-- them cannot multiply rows.
CREATE VIEW v_case_financials AS
SELECT  c.case_id,
        c.case_code,
        c.patient_id,
        c.specialty_id,
        c.responsible_specialist_id,
        c.status,
        c.audit_status,
        c.approved_amount,
        COALESCE(e.estimated_cost, 0)                                 AS estimated_cost,
        COALESCE(a.actual_cost, 0)                                    AS actual_cost,
        COALESCE(a.actual_cost, 0) - COALESCE(e.estimated_cost, 0)    AS variance,
        COALESCE(e.sessions_planned, 0)                               AS sessions_planned,
        COALESCE(a.sessions_delivered, 0)                             AS sessions_delivered,
        COALESCE(t.invoiced, 0)                                       AS invoiced,
        COALESCE(t.paid, 0)                                           AS paid,
        COALESCE(t.invoiced, 0) - COALESCE(t.paid, 0)                 AS outstanding,
        b.allocated_amount                                            AS case_budget,
        b.approved_amount                                             AS case_budget_approved
FROM medical_case c
LEFT JOIN ( SELECT p.case_id,
                   SUM(i.estimated_cost)   AS estimated_cost,
                   SUM(i.sessions_planned) AS sessions_planned
            FROM treatment_plan p
            JOIN treatment_plan_item i ON i.plan_id = p.plan_id
            GROUP BY p.case_id ) e ON e.case_id = c.case_id
LEFT JOIN ( SELECT case_id,
                   SUM(actual_cost) AS actual_cost,
                   COUNT(*)         AS sessions_delivered
            FROM treatment_session
            GROUP BY case_id ) a ON a.case_id = c.case_id
LEFT JOIN ( SELECT case_id,
                   SUM(CASE WHEN tx_type = 'INVOICE' THEN amount ELSE 0 END) AS invoiced,
                   SUM(CASE tx_type WHEN 'PAYMENT' THEN amount
                                    WHEN 'REFUND'  THEN -amount
                                    ELSE 0 END)                              AS paid
            FROM financial_transaction
            WHERE status = 'POSTED'
            GROUP BY case_id ) t ON t.case_id = c.case_id
LEFT JOIN budget b ON b.case_id = c.case_id
                  AND b.effective_to IS NULL
                  AND b.status <> 'REJECTED';

-- Consolidated summary per patient (Appendix E of the brief)
CREATE VIEW v_patient_financials AS
SELECT  p.patient_id,
        pb.allocated_amount                                 AS budget_allocated,
        pb.approved_amount                                  AS budget_approved,
        COALESCE(pb.approved_amount, pb.allocated_amount)   AS budget,
        COALESCE(f.total_estimated, 0)                      AS total_estimated,
        COALESCE(f.total_actual, 0)                         AS total_actual,
        COALESCE(pb.approved_amount, pb.allocated_amount)
            - COALESCE(f.total_actual, 0)                   AS remaining_budget,
        COALESCE(f.total_invoiced, 0)                       AS total_invoiced,
        COALESCE(f.total_paid, 0)                           AS total_paid,
        COALESCE(f.total_outstanding, 0)                    AS total_outstanding,
        COALESCE(f.case_count, 0)                           AS case_count
FROM patient p
LEFT JOIN budget pb ON pb.patient_id = p.patient_id
                   AND pb.case_id IS NULL
                   AND pb.effective_to IS NULL
                   AND pb.status <> 'REJECTED'
LEFT JOIN ( SELECT patient_id,
                   SUM(IF(status = 'CANCELLED', 0, estimated_cost)) AS total_estimated,
                   SUM(actual_cost)  AS total_actual,
                   SUM(invoiced)     AS total_invoiced,
                   SUM(paid)         AS total_paid,
                   SUM(outstanding)  AS total_outstanding,
                   COUNT(*)          AS case_count
            FROM v_case_financials
            GROUP BY patient_id ) f ON f.patient_id = p.patient_id;

-- Appointment with the names the screens need; the department is DERIVED
-- from the specialist's specialty instead of being stored twice.
CREATE VIEW v_appointment AS
SELECT  a.appointment_id, a.appointment_code, a.start_at, a.end_at, a.duration_minutes,
        a.appointment_type, a.status, a.reminder_method, a.reminder_hours_before, a.notes,
        a.patient_id, p.patient_code,
        CONCAT(p.first_name, ' ', p.last_name) AS patient_name,
        p.email AS patient_email, p.phone AS patient_phone,
        a.specialist_id, u.full_name AS specialist_name,
        s.specialty_id, sp.name AS specialty_name,
        d.department_id, d.name AS department_name,
        a.room_id, r.name AS room_name,
        a.case_id
FROM appointment a
JOIN patient    p  ON p.patient_id     = a.patient_id
JOIN specialist s  ON s.specialist_id  = a.specialist_id
JOIN app_user   u  ON u.user_id        = s.user_id
JOIN specialty  sp ON sp.specialty_id  = s.specialty_id
JOIN department d  ON d.department_id  = sp.department_id
LEFT JOIN room  r  ON r.room_id        = a.room_id;

-- Business rule 7: only completed AND approved cases without an active
-- payment are eligible for a specialist payment calculation.
CREATE VIEW v_payment_eligible_case AS
SELECT  c.case_id, c.case_code, c.patient_id, c.responsible_specialist_id AS specialist_id,
        c.approved_amount AS eligible_amount, c.completed_date, c.audited_at
FROM medical_case c
WHERE c.status = 'COMPLETED'
  AND c.audit_status = 'APPROVED'
  AND NOT EXISTS ( SELECT 1 FROM specialist_payment sp
                   WHERE sp.case_id = c.case_id AND sp.status <> 'VOID' );


-- =====================================================================
--  3. STORED PROCEDURES
-- =====================================================================
DELIMITER $$

-- Next human-readable code for a prefix, e.g. ('PAT', 4) -> 'PAT-0001'.
-- The row lock on code_sequence makes two concurrent callers wait for
-- each other, so the same code can never be handed out twice.
CREATE PROCEDURE sp_next_code (IN p_prefix VARCHAR(10), IN p_width INT, OUT p_code VARCHAR(20))
BEGIN
    DECLARE v_value INT;
    INSERT INTO code_sequence (prefix, last_number) VALUES (p_prefix, 1)
        ON DUPLICATE KEY UPDATE last_number = last_number + 1;
    SELECT last_number INTO v_value FROM code_sequence WHERE prefix = p_prefix;
    SET p_code = CONCAT(p_prefix, '-', LPAD(v_value, p_width, '0'));
END$$

-- Writes one audit row. The application stores the logged-in user in the
-- session variable @app_user_id right after it connects.
CREATE PROCEDURE sp_audit (
    IN p_entity VARCHAR(40), IN p_entity_id BIGINT, IN p_action VARCHAR(30),
    IN p_patient_id INT, IN p_case_id INT, IN p_old JSON, IN p_new JSON)
BEGIN
    INSERT INTO audit_log (user_id, entity, entity_id, action, patient_id, case_id,
                           old_value, new_value)
    VALUES (@app_user_id, p_entity, p_entity_id, p_action, p_patient_id, p_case_id,
            p_old, p_new);
END$$

-- Estimates and actual costs are frozen once a case is completed or cancelled.
CREATE PROCEDURE sp_assert_case_open (IN p_case_id INT)
BEGIN
    DECLARE v_status VARCHAR(20);
    SELECT status INTO v_status FROM medical_case WHERE case_id = p_case_id;
    IF v_status IN ('COMPLETED', 'CANCELLED') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Costs of a completed or cancelled case cannot be changed. Reopen the case first.';
    END IF;
END$$

-- Specialist payment for ONE case, using the specialist's payment rule.
--   PERCENTAGE          : amount = approved amount x rate %
--   FIXED_PER_PROCEDURE : amount = fixed fee x number of delivered sessions
-- Refuses cases that are not completed AND approved (business rule 7).
CREATE PROCEDURE sp_calculate_specialist_payment (IN p_case_id INT, IN p_user_id INT)
BEGIN
    DECLARE v_status     VARCHAR(20);
    DECLARE v_audit      VARCHAR(20);
    DECLARE v_specialist INT;
    DECLARE v_eligible   DECIMAL(10,2);
    DECLARE v_rule       INT;
    DECLARE v_type       VARCHAR(30);
    DECLARE v_rate       DECIMAL(5,2);
    DECLARE v_fee        DECIMAL(10,2);
    DECLARE v_count      INT DEFAULT 0;
    DECLARE v_amount     DECIMAL(10,2);

    -- lock the case row so the figures cannot change while we calculate
    SELECT status, audit_status, responsible_specialist_id, approved_amount
      INTO v_status, v_audit, v_specialist, v_eligible
      FROM medical_case WHERE case_id = p_case_id FOR UPDATE;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Case not found.';
    END IF;
    IF v_status <> 'COMPLETED' OR v_audit <> 'APPROVED' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Specialist payment can only be calculated for completed and approved cases.';
    END IF;
    IF EXISTS (SELECT 1 FROM specialist_payment
               WHERE case_id = p_case_id AND status <> 'VOID') THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'This case already has a specialist payment. Void it before recalculating.';
    END IF;

    SELECT r.rule_id, r.rule_type, r.rate_percent, r.fixed_fee
      INTO v_rule, v_type, v_rate, v_fee
      FROM specialist s
      JOIN payment_rule r ON r.rule_id = s.payment_rule_id
     WHERE s.specialist_id = v_specialist;

    SELECT COUNT(*) INTO v_count FROM treatment_session WHERE case_id = p_case_id;

    IF v_type = 'PERCENTAGE' THEN
        SET v_amount = ROUND(v_eligible * v_rate / 100, 2);
    ELSE
        SET v_amount = ROUND(v_fee * v_count, 2);
    END IF;

    INSERT INTO specialist_payment
        (specialist_id, case_id, rule_id, calculation_basis, eligible_amount,
         rate_percent, fixed_fee, procedure_count, amount, status, calculated_by)
    VALUES
        (v_specialist, p_case_id, v_rule, v_type, v_eligible,
         v_rate, v_fee, v_count, v_amount, 'CALCULATED', p_user_id);
END$$


-- =====================================================================
--  4. TRIGGERS
-- =====================================================================

-- ---------- 4.1 System-generated identifiers --------------------------

CREATE TRIGGER trg_patient_bi BEFORE INSERT ON patient
FOR EACH ROW
BEGIN
    DECLARE v_code VARCHAR(20);
    IF NEW.patient_code IS NULL OR NEW.patient_code = '' THEN
        CALL sp_next_code('PAT', 4, v_code);
        SET NEW.patient_code = v_code;
    END IF;
END$$

CREATE TRIGGER trg_case_bi BEFORE INSERT ON medical_case
FOR EACH ROW
BEGIN
    DECLARE v_code   VARCHAR(20);
    DECLARE v_prefix CHAR(3);
    IF NEW.case_code IS NULL OR NEW.case_code = '' THEN
        SELECT code_prefix INTO v_prefix FROM specialty WHERE specialty_id = NEW.specialty_id;
        CALL sp_next_code(v_prefix, 3, v_code);
        SET NEW.case_code = v_code;
    END IF;
END$$

CREATE TRIGGER trg_tx_bi BEFORE INSERT ON financial_transaction
FOR EACH ROW
BEGIN
    DECLARE v_code VARCHAR(20);
    IF NEW.reference IS NULL OR NEW.reference = '' THEN
        CALL sp_next_code(CASE NEW.tx_type WHEN 'INVOICE' THEN 'INV'
                                           WHEN 'PAYMENT' THEN 'PAY'
                                           ELSE 'REF' END, 4, v_code);
        SET NEW.reference = v_code;
    END IF;
END$$

-- ---------- 4.2 Appointments: ID + no double booking -------------------
-- Two appointments overlap when  A.start < B.end  AND  A.end > B.start.
-- Only PENDING / CONFIRMED appointments block a slot.

CREATE TRIGGER trg_appointment_bi BEFORE INSERT ON appointment
FOR EACH ROW
BEGIN
    DECLARE v_code VARCHAR(20);
    DECLARE v_end  DATETIME;
    SET v_end = NEW.start_at + INTERVAL NEW.duration_minutes MINUTE;

    IF NEW.status IN ('PENDING', 'CONFIRMED') THEN
        IF EXISTS (SELECT 1 FROM appointment a
                   WHERE a.specialist_id = NEW.specialist_id
                     AND a.status IN ('PENDING', 'CONFIRMED')
                     AND a.start_at < v_end AND a.end_at > NEW.start_at) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Scheduling conflict: the specialist already has an appointment in this time slot.';
        END IF;
        IF NEW.room_id IS NOT NULL AND EXISTS (
                   SELECT 1 FROM appointment a
                   WHERE a.room_id = NEW.room_id
                     AND a.status IN ('PENDING', 'CONFIRMED')
                     AND a.start_at < v_end AND a.end_at > NEW.start_at) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Scheduling conflict: the room is already booked in this time slot.';
        END IF;
        IF EXISTS (SELECT 1 FROM appointment a
                   WHERE a.patient_id = NEW.patient_id
                     AND a.status IN ('PENDING', 'CONFIRMED')
                     AND a.start_at < v_end AND a.end_at > NEW.start_at) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Scheduling conflict: the patient already has an appointment in this time slot.';
        END IF;
    END IF;

    IF NEW.appointment_code IS NULL OR NEW.appointment_code = '' THEN
        CALL sp_next_code('APT', 4, v_code);
        SET NEW.appointment_code = v_code;
    END IF;
END$$

CREATE TRIGGER trg_appointment_bu BEFORE UPDATE ON appointment
FOR EACH ROW
BEGIN
    DECLARE v_end DATETIME;
    SET v_end = NEW.start_at + INTERVAL NEW.duration_minutes MINUTE;

    IF NEW.status IN ('PENDING', 'CONFIRMED') THEN
        IF EXISTS (SELECT 1 FROM appointment a
                   WHERE a.specialist_id = NEW.specialist_id
                     AND a.appointment_id <> NEW.appointment_id
                     AND a.status IN ('PENDING', 'CONFIRMED')
                     AND a.start_at < v_end AND a.end_at > NEW.start_at) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Scheduling conflict: the specialist already has an appointment in this time slot.';
        END IF;
        IF NEW.room_id IS NOT NULL AND EXISTS (
                   SELECT 1 FROM appointment a
                   WHERE a.room_id = NEW.room_id
                     AND a.appointment_id <> NEW.appointment_id
                     AND a.status IN ('PENDING', 'CONFIRMED')
                     AND a.start_at < v_end AND a.end_at > NEW.start_at) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Scheduling conflict: the room is already booked in this time slot.';
        END IF;
        IF EXISTS (SELECT 1 FROM appointment a
                   WHERE a.patient_id = NEW.patient_id
                     AND a.appointment_id <> NEW.appointment_id
                     AND a.status IN ('PENDING', 'CONFIRMED')
                     AND a.start_at < v_end AND a.end_at > NEW.start_at) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Scheduling conflict: the patient already has an appointment in this time slot.';
        END IF;
    END IF;
END$$

-- ---------- 4.3 Clinical template integrity ---------------------------
-- A value may only use a field that belongs to the specialty of its case.

CREATE TRIGGER trg_record_value_bi BEFORE INSERT ON clinical_record_value
FOR EACH ROW
BEGIN
    DECLARE v_case_specialty  INT;
    DECLARE v_field_specialty INT;
    SELECT c.specialty_id INTO v_case_specialty
      FROM clinical_record r JOIN medical_case c ON c.case_id = r.case_id
     WHERE r.record_id = NEW.record_id;
    SELECT specialty_id INTO v_field_specialty FROM template_field WHERE field_id = NEW.field_id;
    IF v_case_specialty <> v_field_specialty THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'This clinical field does not belong to the specialty of the case.';
    END IF;
END$$

-- ---------- 4.4 Estimates (plan items): freeze + audit ----------------

CREATE TRIGGER trg_item_bi BEFORE INSERT ON treatment_plan_item
FOR EACH ROW
BEGIN
    DECLARE v_case INT;
    SELECT case_id INTO v_case FROM treatment_plan WHERE plan_id = NEW.plan_id;
    CALL sp_assert_case_open(v_case);
END$$

CREATE TRIGGER trg_item_bu BEFORE UPDATE ON treatment_plan_item
FOR EACH ROW
BEGIN
    DECLARE v_case INT;
    SELECT case_id INTO v_case FROM treatment_plan WHERE plan_id = NEW.plan_id;
    CALL sp_assert_case_open(v_case);
END$$

CREATE TRIGGER trg_item_bd BEFORE DELETE ON treatment_plan_item
FOR EACH ROW
BEGIN
    DECLARE v_case INT;
    SELECT case_id INTO v_case FROM treatment_plan WHERE plan_id = OLD.plan_id;
    CALL sp_assert_case_open(v_case);
END$$

CREATE TRIGGER trg_item_ai AFTER INSERT ON treatment_plan_item
FOR EACH ROW
BEGIN
    DECLARE v_case INT; DECLARE v_patient INT;
    SELECT c.case_id, c.patient_id INTO v_case, v_patient
      FROM treatment_plan p JOIN medical_case c ON c.case_id = p.case_id
     WHERE p.plan_id = NEW.plan_id;
    CALL sp_audit('ESTIMATE', NEW.item_id, 'CREATE', v_patient, v_case, NULL,
        JSON_OBJECT('procedure', NEW.procedure_name, 'sessions_planned', NEW.sessions_planned,
                    'estimated_cost', NEW.estimated_cost));
END$$

CREATE TRIGGER trg_item_au AFTER UPDATE ON treatment_plan_item
FOR EACH ROW
BEGIN
    DECLARE v_case INT; DECLARE v_patient INT;
    SELECT c.case_id, c.patient_id INTO v_case, v_patient
      FROM treatment_plan p JOIN medical_case c ON c.case_id = p.case_id
     WHERE p.plan_id = NEW.plan_id;
    CALL sp_audit('ESTIMATE', NEW.item_id, 'UPDATE', v_patient, v_case,
        JSON_OBJECT('procedure', OLD.procedure_name, 'sessions_planned', OLD.sessions_planned,
                    'estimated_cost', OLD.estimated_cost),
        JSON_OBJECT('procedure', NEW.procedure_name, 'sessions_planned', NEW.sessions_planned,
                    'estimated_cost', NEW.estimated_cost));
END$$

CREATE TRIGGER trg_item_ad AFTER DELETE ON treatment_plan_item
FOR EACH ROW
BEGIN
    DECLARE v_case INT; DECLARE v_patient INT;
    SELECT c.case_id, c.patient_id INTO v_case, v_patient
      FROM treatment_plan p JOIN medical_case c ON c.case_id = p.case_id
     WHERE p.plan_id = OLD.plan_id;
    CALL sp_audit('ESTIMATE', OLD.item_id, 'DELETE', v_patient, v_case,
        JSON_OBJECT('procedure', OLD.procedure_name, 'sessions_planned', OLD.sessions_planned,
                    'estimated_cost', OLD.estimated_cost), NULL);
END$$

-- ---------- 4.5 Actual costs (sessions): freeze + audit ---------------

CREATE TRIGGER trg_session_bi BEFORE INSERT ON treatment_session
FOR EACH ROW
BEGIN
    CALL sp_assert_case_open(NEW.case_id);
END$$

CREATE TRIGGER trg_session_bu BEFORE UPDATE ON treatment_session
FOR EACH ROW
BEGIN
    CALL sp_assert_case_open(NEW.case_id);
END$$

CREATE TRIGGER trg_session_bd BEFORE DELETE ON treatment_session
FOR EACH ROW
BEGIN
    CALL sp_assert_case_open(OLD.case_id);
END$$

CREATE TRIGGER trg_session_ai AFTER INSERT ON treatment_session
FOR EACH ROW
BEGIN
    DECLARE v_patient INT;
    SELECT patient_id INTO v_patient FROM medical_case WHERE case_id = NEW.case_id;
    CALL sp_audit('ACTUAL_COST', NEW.session_id, 'CREATE', v_patient, NEW.case_id, NULL,
        JSON_OBJECT('procedure', NEW.procedure_performed, 'session_date', NEW.session_date,
                    'actual_cost', NEW.actual_cost));
END$$

CREATE TRIGGER trg_session_au AFTER UPDATE ON treatment_session
FOR EACH ROW
BEGIN
    DECLARE v_patient INT;
    SELECT patient_id INTO v_patient FROM medical_case WHERE case_id = NEW.case_id;
    CALL sp_audit('ACTUAL_COST', NEW.session_id, 'UPDATE', v_patient, NEW.case_id,
        JSON_OBJECT('procedure', OLD.procedure_performed, 'session_date', OLD.session_date,
                    'actual_cost', OLD.actual_cost),
        JSON_OBJECT('procedure', NEW.procedure_performed, 'session_date', NEW.session_date,
                    'actual_cost', NEW.actual_cost));
END$$

CREATE TRIGGER trg_session_ad AFTER DELETE ON treatment_session
FOR EACH ROW
BEGIN
    DECLARE v_patient INT;
    SELECT patient_id INTO v_patient FROM medical_case WHERE case_id = OLD.case_id;
    CALL sp_audit('ACTUAL_COST', OLD.session_id, 'DELETE', v_patient, OLD.case_id,
        JSON_OBJECT('procedure', OLD.procedure_performed, 'session_date', OLD.session_date,
                    'actual_cost', OLD.actual_cost), NULL);
END$$

-- ---------- 4.6 Budgets, approvals, transactions, payments: audit -----

CREATE TRIGGER trg_budget_ai AFTER INSERT ON budget
FOR EACH ROW
BEGIN
    CALL sp_audit('BUDGET', NEW.budget_id, 'CREATE', NEW.patient_id, NEW.case_id, NULL,
        JSON_OBJECT('allocated_amount', NEW.allocated_amount,
                    'approved_amount', NEW.approved_amount, 'status', NEW.status));
END$$

CREATE TRIGGER trg_budget_au AFTER UPDATE ON budget
FOR EACH ROW
BEGIN
    CALL sp_audit('BUDGET', NEW.budget_id,
        IF(NEW.status <> OLD.status, NEW.status,
           IF(NEW.effective_to IS NOT NULL AND OLD.effective_to IS NULL, 'CLOSE', 'UPDATE')),
        NEW.patient_id, NEW.case_id,
        JSON_OBJECT('allocated_amount', OLD.allocated_amount,
                    'approved_amount', OLD.approved_amount, 'status', OLD.status,
                    'effective_to', OLD.effective_to),
        JSON_OBJECT('allocated_amount', NEW.allocated_amount,
                    'approved_amount', NEW.approved_amount, 'status', NEW.status,
                    'effective_to', NEW.effective_to));
END$$

CREATE TRIGGER trg_plan_au AFTER UPDATE ON treatment_plan
FOR EACH ROW
BEGIN
    DECLARE v_patient INT;
    IF NEW.approval_status <> OLD.approval_status THEN
        SELECT patient_id INTO v_patient FROM medical_case WHERE case_id = NEW.case_id;
        CALL sp_audit('TREATMENT_PLAN', NEW.plan_id, NEW.approval_status, v_patient, NEW.case_id,
            JSON_OBJECT('approval_status', OLD.approval_status),
            JSON_OBJECT('approval_status', NEW.approval_status,
                        'decision_notes', NEW.decision_notes));
    END IF;
END$$

CREATE TRIGGER trg_case_au AFTER UPDATE ON medical_case
FOR EACH ROW
BEGIN
    IF NEW.status <> OLD.status
       OR NEW.audit_status <> OLD.audit_status
       OR NOT (NEW.approved_amount <=> OLD.approved_amount)
       OR NEW.responsible_specialist_id <> OLD.responsible_specialist_id THEN
        CALL sp_audit('CASE', NEW.case_id,
            IF(NEW.audit_status <> OLD.audit_status, CONCAT('AUDIT_', NEW.audit_status),
               IF(NEW.status <> OLD.status, NEW.status, 'UPDATE')),
            NEW.patient_id, NEW.case_id,
            JSON_OBJECT('status', OLD.status, 'audit_status', OLD.audit_status,
                        'approved_amount', OLD.approved_amount,
                        'responsible_specialist_id', OLD.responsible_specialist_id),
            JSON_OBJECT('status', NEW.status, 'audit_status', NEW.audit_status,
                        'approved_amount', NEW.approved_amount,
                        'responsible_specialist_id', NEW.responsible_specialist_id,
                        'audit_notes', NEW.audit_notes));
    END IF;
END$$

CREATE TRIGGER trg_tx_ai AFTER INSERT ON financial_transaction
FOR EACH ROW
BEGIN
    DECLARE v_patient INT;
    SELECT patient_id INTO v_patient FROM medical_case WHERE case_id = NEW.case_id;
    CALL sp_audit('TRANSACTION', NEW.transaction_id, NEW.tx_type, v_patient, NEW.case_id, NULL,
        JSON_OBJECT('reference', NEW.reference, 'amount', NEW.amount,
                    'method', NEW.method, 'status', NEW.status));
END$$

CREATE TRIGGER trg_tx_bu BEFORE UPDATE ON financial_transaction
FOR EACH ROW
BEGIN
    -- a posted transaction is never edited, only voided
    IF NEW.amount <> OLD.amount OR NEW.tx_type <> OLD.tx_type
       OR NEW.case_id <> OLD.case_id OR OLD.status = 'VOID' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Financial transactions cannot be edited. Void the transaction and record a new one.';
    END IF;
END$$

CREATE TRIGGER trg_tx_au AFTER UPDATE ON financial_transaction
FOR EACH ROW
BEGIN
    DECLARE v_patient INT;
    SELECT patient_id INTO v_patient FROM medical_case WHERE case_id = NEW.case_id;
    CALL sp_audit('TRANSACTION', NEW.transaction_id,
        IF(NEW.status <> OLD.status, NEW.status, 'UPDATE'), v_patient, NEW.case_id,
        JSON_OBJECT('reference', OLD.reference, 'amount', OLD.amount, 'status', OLD.status),
        JSON_OBJECT('reference', NEW.reference, 'amount', NEW.amount, 'status', NEW.status,
                    'void_reason', NEW.void_reason));
END$$

CREATE TRIGGER trg_tx_bd BEFORE DELETE ON financial_transaction
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Financial transactions cannot be deleted. Void the transaction instead.';
END$$

CREATE TRIGGER trg_spay_ai AFTER INSERT ON specialist_payment
FOR EACH ROW
BEGIN
    DECLARE v_patient INT;
    SELECT patient_id INTO v_patient FROM medical_case WHERE case_id = NEW.case_id;
    CALL sp_audit('SPECIALIST_PAYMENT', NEW.payment_id, 'CALCULATED', v_patient, NEW.case_id, NULL,
        JSON_OBJECT('basis', NEW.calculation_basis, 'eligible_amount', NEW.eligible_amount,
                    'rate_percent', NEW.rate_percent, 'fixed_fee', NEW.fixed_fee,
                    'procedure_count', NEW.procedure_count, 'amount', NEW.amount));
END$$

CREATE TRIGGER trg_spay_au AFTER UPDATE ON specialist_payment
FOR EACH ROW
BEGIN
    DECLARE v_patient INT;
    SELECT patient_id INTO v_patient FROM medical_case WHERE case_id = NEW.case_id;
    CALL sp_audit('SPECIALIST_PAYMENT', NEW.payment_id,
        IF(NEW.status <> OLD.status, NEW.status, 'UPDATE'), v_patient, NEW.case_id,
        JSON_OBJECT('status', OLD.status, 'amount', OLD.amount),
        JSON_OBJECT('status', NEW.status, 'amount', NEW.amount,
                    'payment_reference', NEW.payment_reference));
END$$

-- ---------- 4.7 The audit log is append-only --------------------------

CREATE TRIGGER trg_audit_bu BEFORE UPDATE ON audit_log
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'The audit log is append-only.';
END$$

CREATE TRIGGER trg_audit_bd BEFORE DELETE ON audit_log
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'The audit log is append-only.';
END$$

DELIMITER ;
