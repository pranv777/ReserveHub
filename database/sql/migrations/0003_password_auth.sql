-- Password authentication (mirrors backend/migrations/versions/0003_password_auth.py). Requires 0002.
BEGIN;

DO $$
DECLARE v text;
BEGIN
  IF to_regclass('public.alembic_version') IS NULL THEN
    RAISE EXCEPTION 'Expected schema version 0002 before applying 0003 (no alembic_version table)';
  END IF;
  EXECUTE 'SELECT version_num FROM public.alembic_version LIMIT 1' INTO v;
  IF v IS DISTINCT FROM '0002' THEN
    RAISE EXCEPTION 'Expected schema version 0002 before applying 0003, found %', COALESCE(v, 'none');
  END IF;
END $$;

ALTER TABLE profiles ADD COLUMN password_hash varchar(255);
CREATE UNIQUE INDEX uix_profiles_email_lower ON profiles (lower(email));

UPDATE alembic_version SET version_num = '0003';
COMMIT;
