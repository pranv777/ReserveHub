-- Email verification, refresh tokens, rate limiting (mirrors backend/migrations/versions/0004_email_auth.py). Requires 0003.
BEGIN;

DO $$
DECLARE v text;
BEGIN
  IF to_regclass('public.alembic_version') IS NULL THEN
    RAISE EXCEPTION 'Expected schema version 0003 before applying 0004 (no alembic_version table)';
  END IF;
  EXECUTE 'SELECT version_num FROM public.alembic_version LIMIT 1' INTO v;
  IF v IS DISTINCT FROM '0003' THEN
    RAISE EXCEPTION 'Expected schema version 0003 before applying 0004, found %', COALESCE(v, 'none');
  END IF;
END $$;

ALTER TABLE profiles ADD COLUMN email_verified_at timestamptz;
UPDATE profiles SET email_verified_at = now();

CREATE TABLE auth_tokens (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  kind varchar(24) NOT NULL,
  token_hash varchar(64) NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_auth_tokens_kind_valid CHECK (kind IN ('verify_email','reset_password'))
);
CREATE INDEX ix_auth_tokens_user_kind ON auth_tokens (user_id, kind);

CREATE TABLE refresh_tokens (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  family_id uuid NOT NULL,
  token_hash varchar(64) NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  revoked_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_refresh_tokens_user ON refresh_tokens (user_id);
CREATE INDEX ix_refresh_tokens_family ON refresh_tokens (family_id);

CREATE TABLE rate_limit_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  key varchar(200) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_rate_limit_key_created ON rate_limit_events (key, created_at);

ALTER TABLE auth_tokens        ENABLE ROW LEVEL SECURITY;
ALTER TABLE refresh_tokens     ENABLE ROW LEVEL SECURITY;
ALTER TABLE rate_limit_events  ENABLE ROW LEVEL SECURITY;

UPDATE alembic_version SET version_num = '0004';
COMMIT;
