-- =====================================================================
-- Kénèya Santé Guinée — Schéma PostgreSQL (DDL de référence)
-- Plateforme e-Santé pour la Guinée Conakry
-- NB : L'application livrée tourne sur MongoDB ; ce DDL documente le
--      modèle relationnel équivalent pour un déploiement PostgreSQL managé.
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";  -- gen_random_uuid()

-- ----------------------------- ENUMs -----------------------------
CREATE TYPE user_role       AS ENUM ('patient', 'doctor', 'secretary', 'admin');
CREATE TYPE appointment_mode   AS ENUM ('IN_PERSON', 'VIDEO');
CREATE TYPE appointment_status AS ENUM ('PENDING', 'CONFIRMED', 'COMPLETED', 'CANCELLED', 'NO_SHOW');
CREATE TYPE payment_method   AS ENUM ('CASH', 'ORANGE_MONEY', 'MTN_MOMO', 'CARD');
CREATE TYPE payment_status   AS ENUM ('PENDING', 'SUCCESSFUL', 'FAILED');
CREATE TYPE journal_status   AS ENUM ('OPEN', 'CLOSED');

-- ----------------------------- users (patients & comptes) -----------------------------
CREATE TABLE users (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email         CITEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name          TEXT NOT NULL,
    phone         TEXT,
    role          user_role NOT NULL DEFAULT 'patient',
    token_version INTEGER NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ----------------------------- doctors -----------------------------
CREATE TABLE doctors (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id               UUID REFERENCES users(id) ON DELETE SET NULL,
    name                  TEXT NOT NULL,
    specialty             TEXT NOT NULL,
    district              TEXT NOT NULL,          -- quartier de Conakry
    address               TEXT,
    bio                   TEXT,
    photo_url             TEXT,
    consultation_fee_gnf  BIGINT NOT NULL DEFAULT 0,
    languages             TEXT[] DEFAULT '{}',
    rating                NUMERIC(2,1) DEFAULT 0,
    -- Feature flags téléconsultation (déploiement progressif)
    is_telemed_approved     BOOLEAN NOT NULL DEFAULT false,  -- approuvé par l'admin
    telemed_active_by_user  BOOLEAN NOT NULL DEFAULT false,  -- activé par le médecin
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_doctors_specialty ON doctors(specialty);
CREATE INDEX idx_doctors_district  ON doctors(district);

-- ----------------------------- slots (agenda) -----------------------------
CREATE TABLE slots (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    doctor_id   UUID NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
    slot_date   DATE NOT NULL,
    start_time  TIME NOT NULL,
    end_time    TIME NOT NULL,
    is_booked   BOOLEAN NOT NULL DEFAULT false,
    UNIQUE (doctor_id, slot_date, start_time)
);
CREATE INDEX idx_slots_doctor_date ON slots(doctor_id, slot_date);

-- ----------------------------- appointments -----------------------------
CREATE TABLE appointments (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slot_id        UUID REFERENCES slots(id) ON DELETE SET NULL,
    doctor_id      UUID NOT NULL REFERENCES doctors(id),
    patient_id     UUID NOT NULL REFERENCES users(id),
    patient_name   TEXT NOT NULL,
    patient_phone  TEXT,
    appt_date      DATE NOT NULL,
    start_time     TIME NOT NULL,
    end_time       TIME,
    mode           appointment_mode NOT NULL DEFAULT 'IN_PERSON',
    reason         TEXT,
    status         appointment_status NOT NULL DEFAULT 'CONFIRMED',
    fee_gnf        BIGINT NOT NULL DEFAULT 0,
    payment_status TEXT NOT NULL DEFAULT 'PENDING',
    invoice_id     UUID,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_appt_patient ON appointments(patient_id);
CREATE INDEX idx_appt_doctor_date ON appointments(doctor_id, appt_date);

-- ----------------------------- patient_records (DMP chiffré) -----------------------------
CREATE TABLE patient_records (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id      UUID NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    patient_name    TEXT,
    -- Champs sensibles chiffrés au repos (AES-256-GCM) : base64(nonce || ciphertext || tag)
    encrypted_data  TEXT,       -- antécédents, allergies, groupe sanguin, signes vitaux
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE clinical_notes (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doctor_name    TEXT,
    note_date      TIMESTAMPTZ NOT NULL DEFAULT now(),
    encrypted_note TEXT NOT NULL   -- note clinique + diagnostic chiffrés (AES-256-GCM)
);
CREATE INDEX idx_notes_patient ON clinical_notes(patient_id);

-- ----------------------------- prescriptions (ordonnances sécurisées) -----------------------------
CREATE TABLE prescriptions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code            TEXT UNIQUE NOT NULL,       -- identifiant unique encodé dans le QR code
    content_hash    TEXT NOT NULL,              -- SHA-256 du contenu (intégrité)
    doctor_id       UUID NOT NULL REFERENCES users(id),
    doctor_name     TEXT,
    patient_id      UUID NOT NULL REFERENCES users(id),
    patient_name    TEXT,
    appointment_id  UUID REFERENCES appointments(id) ON DELETE SET NULL,
    encrypted_items TEXT NOT NULL,              -- médicaments/posologies chiffrés (AES-256-GCM)
    encrypted_notes TEXT,
    status          TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ----------------------------- invoices (encaissements) -----------------------------
CREATE TABLE invoices (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reference          TEXT UNIQUE NOT NULL,
    doctor_id          UUID NOT NULL REFERENCES doctors(id),
    appointment_id     UUID REFERENCES appointments(id) ON DELETE SET NULL,
    patient_name       TEXT,
    method             payment_method NOT NULL,
    amount_gnf         BIGINT NOT NULL,
    amount_received_gnf BIGINT,                 -- pour le cash
    change_gnf         BIGINT,                  -- monnaie à rendre (cash)
    phone              TEXT,                    -- pour Mobile Money
    ussd_code          TEXT,                    -- *144# (Orange) / *135# (MTN)
    status             payment_status NOT NULL DEFAULT 'PENDING',
    failure_reason     TEXT,
    invoice_date       DATE NOT NULL DEFAULT CURRENT_DATE,
    cashier_id         UUID REFERENCES users(id),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    paid_at            TIMESTAMPTZ
);
CREATE INDEX idx_invoices_ref  ON invoices(reference);
CREATE INDEX idx_invoices_date ON invoices(doctor_id, invoice_date);

-- Idempotence des webhooks opérateurs
CREATE TABLE webhook_events (
    event_id    TEXT PRIMARY KEY,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ----------------------------- daily_cash_journals (clôture journalière) -----------------------------
CREATE TABLE daily_cash_journals (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    doctor_id          UUID NOT NULL REFERENCES doctors(id),
    journal_date       DATE NOT NULL,
    total_cash         BIGINT NOT NULL DEFAULT 0,
    total_orange_money BIGINT NOT NULL DEFAULT 0,
    total_mtn_momo     BIGINT NOT NULL DEFAULT 0,
    total_card         BIGINT NOT NULL DEFAULT 0,
    tx_count           INTEGER NOT NULL DEFAULT 0,
    status             journal_status NOT NULL DEFAULT 'OPEN',
    bordereau_number   TEXT,
    closed_at          TIMESTAMPTZ,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (doctor_id, journal_date)
);

-- ----------------------------- app_settings (feature flags globaux) -----------------------------
CREATE TABLE app_settings (
    id                            TEXT PRIMARY KEY DEFAULT 'global',
    video_teleconsultation_enabled BOOLEAN NOT NULL DEFAULT false,
    online_payment_enabled         BOOLEAN NOT NULL DEFAULT false,
    low_bandwidth_default          BOOLEAN NOT NULL DEFAULT true
);

-- ----------------------------- auth (réinitialisation / anti-bruteforce) -----------------------------
CREATE TABLE password_reset_tokens (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    token_hash TEXT UNIQUE NOT NULL,
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email      CITEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used       BOOLEAN NOT NULL DEFAULT false
);

CREATE TABLE login_attempts (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    identifier TEXT NOT NULL,         -- "{ip}:{email}"
    email      CITEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_login_attempts_email ON login_attempts(email);
