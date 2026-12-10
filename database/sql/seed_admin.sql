-- Promote an existing member to admin. Register the account in the app first. Usage:
--   psql "$DATABASE_URL" -v email='you@example.com' -f database/sql/seed_admin.sql
UPDATE profiles SET role = 'admin', email_verified_at = COALESCE(email_verified_at, now())
WHERE email = :'email';
SELECT id, email, role FROM profiles WHERE email = :'email';
