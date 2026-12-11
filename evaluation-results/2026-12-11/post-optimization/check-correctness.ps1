$ErrorActionPreference = 'Stop'
$sourcePath = 'C:/Users/Pranav/.codex/visualizations/2026/11/17/01a1e824-8f56-7f93-9a0f-88503db2c6d9/reservehub-post-optimization/optimized'
$resultsPath = (Resolve-Path evaluation-results/2026-12-11/post-optimization).Path
$scriptsPath = (Resolve-Path scripts).Path

docker run -d --name reservehub-post-correctness --network reservehub-investigation `
    -v "${sourcePath}:/app:ro" -v "${scriptsPath}:/evaluation:ro" -v "${resultsPath}:/results" `
    -e PYTHONPATH=/app `
    -e DATABASE_URL=postgresql+psycopg://reservehub:reservehub@reservehub-investigation-db:5432/reservehub `
    -e JWT_SECRET=reservehub-local-post-evaluation-20261211 `
    -e JWT_ISSUER=reservehub -e JWT_AUDIENCE=authenticated `
    -e DB_POOL_SIZE=5 -e DB_MAX_OVERFLOW=7 `
    reservehub-eval-api uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
if ($LASTEXITCODE -ne 0) { throw 'Failed to start correctness API' }
try {
    docker exec reservehub-post-correctness python /results/wait-ready.py
    if ($LASTEXITCODE -ne 0) { throw 'Correctness API failed readiness check' }
    docker exec reservehub-post-correctness python /evaluation/concurrency_eval.py `
        --base http://127.0.0.1:8000 --secret reservehub-local-post-evaluation-20261211 `
        --database-url postgresql://reservehub:reservehub@reservehub-investigation-db:5432/reservehub `
        --attempts 40 --rounds 10 > "$resultsPath/concurrency-results.json"
    if ($LASTEXITCODE -ne 0) { throw 'Concurrency evaluation failed' }
    $correctness = Get-Content "$resultsPath/concurrency-results.json" -Raw | ConvertFrom-Json
    if (@($correctness.same_slot_race).Count -ne 10 -or @($correctness.same_slot_race | Where-Object { -not $_.invariant_held }).Count -ne 0) {
        throw 'Same-slot race invariant failed'
    }
    if (-not $correctness.idempotent_race.invariant_held -or $correctness.idempotent_race.status_codes.'201' -ne 40 -or $correctness.key_reuse_different_payload_status -ne 409) {
        throw 'Idempotency invariant failed'
    }
    docker exec reservehub-post-correctness python -m pip freeze > "$resultsPath/dependencies.txt"
    Write-Output 'Four-worker booking correctness and idempotency checks passed.'
} finally {
    docker stop reservehub-post-correctness | Out-Null
}

$exists = docker exec reservehub-investigation-db psql -U reservehub -d reservehub -At -c "SELECT 1 FROM pg_database WHERE datname='reservehub_post_20261211_test';"
if ($exists -ne '1') {
    docker exec reservehub-investigation-db psql -U reservehub -d reservehub -c 'CREATE DATABASE reservehub_post_20261211_test;'
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the isolated test database' }
}
docker run --rm --user 0 --network reservehub-investigation -v "${sourcePath}:/app:ro" `
    -v "${resultsPath}:/results:ro" `
    -e PYTHONPATH=/app `
    -e TEST_DATABASE_URL=postgresql+psycopg://reservehub:reservehub@reservehub-investigation-db:5432/reservehub_post_20261211_test `
    reservehub-eval-api python /results/run_backend_tests.py `
    *> "$resultsPath/backend-tests.log"
if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed. See backend-tests.log.' }
Write-Output 'Backend unit, integration, and concurrency tests passed.'
