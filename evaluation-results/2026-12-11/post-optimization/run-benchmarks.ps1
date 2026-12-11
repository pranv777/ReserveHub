$ErrorActionPreference = 'Stop'
$snapshotRoot = 'C:/Users/Pranav/.codex/visualizations/2026/11/17/01a1e824-8f56-7f93-9a0f-88503db2c6d9/reservehub-post-optimization'
$resultsPath = (Resolve-Path evaluation-results/2026-12-11/post-optimization).Path
$loadScript = (Resolve-Path scripts/loadtest.js).Path
$env:BASE = 'http://127.0.0.1:18080'
$cases = @()
for ($round = 1; $round -le 3; $round++) {
    $cases += @{ Name = "baseline-50vu-r$round"; Source = 'baseline'; Workers = 1; Pool = 20; Overflow = 30; VUs = 50; Path = '/api/v1/slots?available_only=true&page_size=20' }
    $cases += @{ Name = "optimized-50vu-r$round"; Source = 'optimized'; Workers = 4; Pool = 5; Overflow = 7; VUs = 50; Path = '/api/v1/slots/feed?available_only=true&page_size=20' }
}
$cases += @{ Name = 'optimized-20vu'; Source = 'optimized'; Workers = 4; Pool = 5; Overflow = 7; VUs = 20; Path = '/api/v1/slots/feed?available_only=true&page_size=20' }

foreach ($case in $cases) {
    $name = $case.Name
    $containerName = "reservehub-post-$name"
    $sourcePath = Join-Path $snapshotRoot $case.Source
    $containerId = docker run -d --name $containerName --network reservehub-investigation `
        -p 127.0.0.1:18080:8000 -v "${sourcePath}:/app:ro" `
        -e PYTHONPATH=/app `
        -e DATABASE_URL=postgresql+psycopg://reservehub:reservehub@reservehub-investigation-db:5432/reservehub `
        -e JWT_SECRET=reservehub-local-post-evaluation-20261211 `
        -e JWT_ISSUER=reservehub -e JWT_AUDIENCE=authenticated `
        -e ACCESS_TOKEN_MINUTES=60 -e "DB_POOL_SIZE=$($case.Pool)" `
        -e "DB_MAX_OVERFLOW=$($case.Overflow)" `
        reservehub-eval-api uvicorn app.main:app --host 0.0.0.0 --port 8000 `
        --workers $case.Workers --proxy-headers --forwarded-allow-ips='*'
    if ($LASTEXITCODE -ne 0) { throw "Failed to start $name" }
    try {
        $ready = $false
        for ($attempt = 0; $attempt -lt 60; $attempt++) {
            try {
                $health = Invoke-RestMethod "$env:BASE/api/v1/health/ready" -TimeoutSec 2
                if ($health.status -eq 'ready') { $ready = $true; break }
            } catch { Start-Sleep -Seconds 1 }
        }
        if (-not $ready) { throw "API did not become ready for $name" }

        $env:TOKENS = docker exec $containerName python -c "from sqlalchemy import select; from app.db.session import get_sessionmaker; from app.models.profile import Profile; from app.core.security import create_access_token; s=get_sessionmaker()(); users=s.execute(select(Profile).where(Profile.email.like('%@perf.test')).order_by(Profile.id).limit(50)).scalars().all(); assert len(users)==50; print(','.join(create_access_token(u.id,None)[0] for u in users)); s.close()"
        if ($LASTEXITCODE -ne 0 -or -not $env:TOKENS) { throw 'Token setup failed' }
        $env:SLOT_PATH = $case.Path
        $headers = @{ Authorization = "Bearer $($env:TOKENS.Split(',')[0])" }
        $preflight = Invoke-RestMethod "$env:BASE$env:SLOT_PATH" -Headers $headers -ErrorAction Stop
        if ($preflight.items.Count -ne 20) { throw 'Availability preflight did not return 20 items' }
        if ($case.Source -eq 'optimized' -and $preflight.PSObject.Properties.Name -contains 'total') {
            throw 'Expected the cursor response without a total count'
        }

        k6 run -e VUS=5 -e DURATION=10s $loadScript *> "$resultsPath/$name-warmup.log"
        if ($LASTEXITCODE -ne 0) { throw 'Warmup failed' }
        $arguments = @('run', '-e', "VUS=$($case.VUs)", '-e', 'DURATION=60s', "--summary-export=$resultsPath/$name.json", $loadScript)
        $load = Start-Process -FilePath (Get-Command k6).Source -ArgumentList $arguments `
            -PassThru -WindowStyle Hidden -RedirectStandardOutput "$resultsPath/$name.log" `
            -RedirectStandardError "$resultsPath/$name-progress.log"
        $samples = @()
        while (-not $load.HasExited) {
            $stats = docker stats --no-stream --format '{{json .}}' $containerName reservehub-investigation-db
            $samples += [pscustomobject]@{
                Timestamp = [DateTimeOffset]::UtcNow.ToString('o')
                Containers = @($stats | ForEach-Object { $_ | ConvertFrom-Json })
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
        Write-Output "$name completed: $([math]::Round($summary.metrics.http_reqs.rate, 2)) requests/sec, p95 $([math]::Round($summary.metrics.http_req_duration.'p(95)', 2)) ms, zero failed requests"
    } finally {
        docker stop $containerName | Out-Null
    }
}
Remove-Item Env:TOKENS
Remove-Item Env:SLOT_PATH
