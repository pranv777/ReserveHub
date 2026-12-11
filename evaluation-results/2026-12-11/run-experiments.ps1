$ErrorActionPreference = 'Stop'
$backendPath = (Resolve-Path backend).Path
$resultsPath = (Resolve-Path evaluation-results/2026-12-11).Path
$loadScript = (Resolve-Path scripts/loadtest.js).Path
$env:BASE = 'http://127.0.0.1:18000'
$cases = @(
    @{ Name = 'one-worker'; Workers = 1; Pool = 20; Overflow = 30 },
    @{ Name = 'two-workers'; Workers = 2; Pool = 10; Overflow = 15 },
    @{ Name = 'four-workers'; Workers = 4; Pool = 5; Overflow = 7 },
    @{ Name = 'small-pool'; Workers = 1; Pool = 5; Overflow = 5 },
    @{ Name = 'larger-retained-pool'; Workers = 1; Pool = 40; Overflow = 10 },
    @{ Name = 'one-worker-repeat'; Workers = 1; Pool = 20; Overflow = 30 }
)

foreach ($case in $cases) {
    $name = $case.Name
    $containerName = "reservehub-investigation-$name"
    $containerId = docker run -d --name $containerName --network reservehub-investigation `
        -p 127.0.0.1:18000:8000 `
        -v "${backendPath}:/app:ro" -v "${resultsPath}:/results" `
        -e PYTHONPATH=/app:/results `
        -e DATABASE_URL=postgresql+psycopg://reservehub:reservehub@reservehub-investigation-db:5432/reservehub `
        -e JWT_SECRET=reservehub-local-investigation-only-20261211 `
        -e JWT_ISSUER=reservehub -e JWT_AUDIENCE=authenticated `
        -e ACCESS_TOKEN_MINUTES=60 -e "DB_POOL_SIZE=$($case.Pool)" `
        -e "DB_MAX_OVERFLOW=$($case.Overflow)" -e "INVESTIGATION_RUN=$name" `
        reservehub-eval-api uvicorn instrumented_app:app --host 0.0.0.0 --port 8000 `
        --workers $case.Workers
    if ($LASTEXITCODE -ne 0) { throw "Failed to start $name" }
    try {
        $ready = $false
        for ($attempt = 0; $attempt -lt 30; $attempt++) {
            try {
                $health = Invoke-RestMethod "$env:BASE/api/v1/health/ready" -TimeoutSec 2
                if ($health.status -eq 'ready') { $ready = $true; break }
            } catch { Start-Sleep -Seconds 1 }
        }
        if (-not $ready) { throw "API did not become ready for $name" }

        $env:TOKENS = docker exec $containerName python -c "from sqlalchemy import select; from app.db.session import get_sessionmaker; from app.models.profile import Profile; from app.core.security import create_access_token; s=get_sessionmaker()(); users=s.execute(select(Profile).where(Profile.email.like('%@perf.test')).limit(50)).scalars().all(); print(','.join(create_access_token(u.id,None)[0] for u in users)); s.close()"
        if ($LASTEXITCODE -ne 0 -or -not $env:TOKENS) { throw 'Token setup failed' }

        k6 run -e VUS=5 -e DURATION=5s $loadScript *> "$resultsPath/$name-warmup.log"
        if ($LASTEXITCODE -ne 0) { throw 'Warmup failed' }
        $arguments = @('run', '-e', 'VUS=50', '-e', 'DURATION=30s', "--summary-export=$resultsPath/$name.json", $loadScript)
        $load = Start-Process -FilePath (Get-Command k6).Source -ArgumentList $arguments `
            -PassThru -WindowStyle Hidden -RedirectStandardOutput "$resultsPath/$name.log" `
            -RedirectStandardError "$resultsPath/$name-progress.log"
        $samples = @()
        while (-not $load.HasExited) {
            $stats = docker stats --no-stream --format '{{json .}}' $containerName reservehub-investigation-db
            $activity = docker exec reservehub-investigation-db psql -U reservehub -d reservehub -At -c "SELECT json_build_object('connections',count(*),'active',count(*) FILTER (WHERE state='active'),'lock_waits',count(*) FILTER (WHERE wait_event_type='Lock'),'client_waits',count(*) FILTER (WHERE wait_event_type='Client')) FROM pg_stat_activity WHERE datname='reservehub' AND pid<>pg_backend_pid();"
            $samples += [pscustomobject]@{
                Timestamp = [DateTimeOffset]::UtcNow.ToString('o')
                Containers = @($stats | ForEach-Object { $_ | ConvertFrom-Json })
                Database = ($activity | ConvertFrom-Json)
            }
            Start-Sleep -Seconds 1
            $load.Refresh()
        }
        $load.WaitForExit()
        $samples | ConvertTo-Json -Depth 6 | Set-Content "$resultsPath/$name-resources.json"
        $summary = Get-Content "$resultsPath/$name.json" -Raw | ConvertFrom-Json
        if ($summary.metrics.http_req_failed.value -ne 0 -or $summary.metrics.checks.value -ne 1) {
            throw "Unexpected HTTP failures in $name"
        }
        Write-Output "$name completed: $([math]::Round($summary.metrics.http_reqs.rate, 2)) requests/sec, p95 $([math]::Round($summary.metrics.http_req_duration.'p(95)', 2)) ms"
    } finally {
        docker stop $containerName | Out-Null
    }
}
Remove-Item Env:TOKENS
