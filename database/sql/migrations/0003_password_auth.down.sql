BEGIN;
DROP INDEX IF EXISTS uix_profiles_email_lower;
ALTER TABLE profiles DROP COLUMN IF EXISTS password_hash;
UPDATE alembic_version SET version_num = '0002';
COMMIT;
