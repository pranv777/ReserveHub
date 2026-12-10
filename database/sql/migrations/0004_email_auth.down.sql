BEGIN;
DROP TABLE IF EXISTS rate_limit_events, refresh_tokens, auth_tokens;
ALTER TABLE profiles DROP COLUMN IF EXISTS email_verified_at;
UPDATE alembic_version SET version_num = '0003';
COMMIT;
