# Deploying ReserveHub

ReserveHub uses Neon for PostgreSQL, Render for the API, Vercel for the
frontend, and Brevo's HTTPS API for transactional email.

The API handles registration, password hashing, JWT authentication,
email verification, and refresh tokens.

## 1. Create the production database

Create a Neon project and select the production database and role.

Copy both PostgreSQL connection URLs from the connection dialog.

- Use the pooled connection URL for the API. Its hostname contains `-pooler`.
- Use the direct connection URL for Alembic migrations.

Preserve the connection URL's SSL parameters.

Use the same database-owner role for migrations and the API. The current
row-level security configuration relies on the table owner having access.

## 2. Apply database migrations

From the project root, enter `backend` and activate its virtual environment.

```powershell
Set-Location backend
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Run all migrations using the raw Neon direct connection URL.

```powershell
$migrationUrl = Read-Host "Paste the Neon direct PostgreSQL URL" -AsSecureString
$previousDatabaseUrl = $env:DATABASE_URL

try {
    $env:DATABASE_URL = [System.Net.NetworkCredential]::new(
        "",
        $migrationUrl
    ).Password

    python -m alembic upgrade head

    if ($LASTEXITCODE -ne 0) {
        throw "Database migration failed."
    }

    python -m alembic current
}
finally {
    $env:DATABASE_URL = $previousDatabaseUrl
}
```

Confirm that the reported revision matches the latest migration in
`backend/migrations/versions`.

Apply migrations before directing users to a new release.

## 3. Configure email delivery

Create a Brevo Free account and complete its account activation steps.
In Settings > Senders, Domains, IPs > Senders, add a sender named ReserveHub
with an email address you control, such as your Gmail address. Complete
the verification code sent to that inbox.

In Settings > SMTP & API > API Keys & MCP, generate an API key with
transactional-email sending access.

The API needs these settings.

```dotenv
EMAIL_API_KEY=YOUR_BREVO_API_KEY
SMTP_FROM=ReserveHub <your-verified-address@gmail.com>
```

The variable `SMTP_FROM` supplies the verified sender address. The mailer
uses `https://api.brevo.com/v3/smtp/email` over HTTPS, which works with
Render Free's outbound network rules.

Brevo supports verifying an individual sender address. When using a Gmail
sender, Brevo may replace the displayed sender domain with its own
`brevosend.com` domain. Its Free plan currently includes 300 email sends
per day. Confirm your account's sending status and available quota in
the Brevo dashboard.

Email delivery is required for account verification and password resets.
Confirm delivery to an actual recipient before opening registration.

## 4. Deploy the API to Render

Create a Render Blueprint from the repository's root `render.yaml`.
Select the branch containing the tested deployment changes.

The Blueprint builds `backend/Dockerfile` using `backend` as its Docker
build context.

Configure the following environment variables in Render.

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `LOG_LEVEL` | `INFO` |
| `DATABASE_URL` | Neon pooled PostgreSQL URL |
| `JWT_SECRET` | Persistent random secret with at least 32 characters |
| `JWT_ISSUER` | `reservehub` |
| `JWT_AUDIENCE` | `authenticated` |
| `ACCESS_TOKEN_MINUTES` | `15` |
| `REFRESH_TOKEN_DAYS` | `30` |
| `CORS_ORIGINS` | Exact frontend HTTPS origin |
| `FRONTEND_URL` | Frontend HTTPS origin used in email links |
| `EMAIL_API_KEY` | Brevo API key |
| `SMTP_FROM` | Verified sender, such as `ReserveHub <your-address@gmail.com>` |
| `WEB_CONCURRENCY` | Start with `1` |
| `DB_POOL_SIZE` | `5` |
| `DB_MAX_OVERFLOW` | `5` |

The Blueprint generates `JWT_SECRET` when creating the service.
Keep that value persistent across deployments.

If configuring the service manually, generate a secret locally.

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Store the generated value in Render's environment settings.

Use a worker count appropriate for the hosting instance's CPU and memory.
Each worker has its own database connection pool.

The maximum application connection allowance is approximately:

```text
workers × (DB_POOL_SIZE + DB_MAX_OVERFLOW)
```

The Dockerfile starts Uvicorn and reads Render's `PORT` environment variable.

Record the deployed API HTTPS URL.

The Blueprint uses `/api/v1/health/live` for its health check.
Verify database connectivity separately through `/api/v1/health/ready`.

## 5. Deploy the frontend to Vercel

Import the same repository and select the deployment branch.

Configure the project.

| Setting | Value |
|---|---|
| Root Directory | `frontend` |
| Framework | Vite |
| Build Command | `npm run build` |
| Output Directory | `dist` |

Set the production frontend environment variable.

```dotenv
VITE_API_BASE_URL=https://YOUR_API_HOST
```

Use the API origin without `/api/v1`. The frontend API client adds that path.

The existing `frontend/vercel.json` provides the SPA rewrite for routes
such as `/signin`, `/availability`, and `/verify-email`.

Deploy the frontend and record its production HTTPS origin.

Update the Render service with that exact origin.

```dotenv
CORS_ORIGINS=https://YOUR_FRONTEND_HOST
FRONTEND_URL=https://YOUR_FRONTEND_HOST
```

Use origins without trailing slashes.

If the frontend URL was unavailable during the initial API setup, finish
these settings before testing registration or password-reset emails.

Deploy the updated Render configuration.

Changes to `VITE_API_BASE_URL` require a new frontend deployment because
Vite embeds that value during the build.

## 6. Create the first administrator

Register an account through the deployed frontend and verify its email.

In the Neon SQL editor, promote that account.

```sql
UPDATE profiles
SET role = 'admin'
WHERE lower(email) = lower('your-email@example.com');
```

Confirm the update.

```sql
SELECT id, email, role
FROM profiles
WHERE lower(email) = lower('your-email@example.com');
```

Reload the application or sign in again to refresh the displayed role.

## 7. Verify the deployment

Check API readiness.

```powershell
$apiUrl = "https://YOUR_API_HOST"
Invoke-RestMethod "$apiUrl/api/v1/health/ready"
```

Confirm the following through the deployed frontend.

- [ ] API readiness returns `ready`.
- [ ] Registration delivers a verification email.
- [ ] The verification link opens the deployed frontend and signs in.
- [ ] Login and logout work.
- [ ] Password-reset emails arrive and their links work.
- [ ] Refreshing the browser restores a valid session.
- [ ] Availability filters and cursor pagination work.
- [ ] A member can book and cancel a slot.
- [ ] A second member can join the waitlist.
- [ ] Cancellation promotes the oldest eligible waitlist member.
- [ ] Members cannot access admin functionality.
- [ ] An administrator can manage resources and slots.
- [ ] Direct navigation to frontend routes works.
- [ ] Browser requests complete without CORS errors.

## 8. Subsequent releases

Commit and push the changes to the deployment branch.

Apply new database migrations using the direct Neon connection.
Deploy the backend and frontend, then repeat the relevant verification steps.

Keep database credentials, JWT secrets, and email API keys in hosting
environment settings. The frontend receives only its public API URL.

Local benchmark results describe the tested local configuration.
Measure the deployed environment separately.
