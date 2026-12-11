# ReserveHub evaluation — 10 December 2026

Executed through the connected project PowerShell shell. Windows computer-use instructions prohibit entering terminal commands through UI automation, so execution used the shell rather than the VS Code terminal UI.

## Environment and workload

- Separate Docker Compose project `reservehub-eval`, with a dedicated PostgreSQL volume.
- PostgreSQL 16 and one Uvicorn process, using the current backend source and freshly installed dependencies. Versions are recorded in `environment.txt`.
- Docker reported 12 CPUs and 8,144,470,016 bytes of available memory. The API and database shared these resources with the host workload.
- Seeded 50 members, 50 resources, 5,000 future slots, and 1,000 confirmed bookings using `seed.py`.
- k6 ran on Windows against the published local API port. Each iteration searched available slots, read the member's booking history, and paused for 0.2 seconds. Fifty member tokens were distributed among virtual users.
- API readiness check passed before testing. Load runs were sequential, followed by the concurrency evaluation.

## HTTP load results

| Concurrent users | Duration | Requests/second | p50 (ms) | p95 (ms) | p99 (ms) | Failed requests | HTTP 200 checks |
|---|---|---|---|---|---|---|---|
| 5 | 30 seconds | 42.53 | 14.55 | 33.76 | 56.52 | 0% | 100% |
| 20 | 60 seconds | 135.19 | 40.14 | 115.21 | 154.24 | 0% | 100% |
| 50 | 60 seconds | 133.14 | 263.88 | 401.99 | 468.10 | 0% | 100% |

Throughput plateaued between 20 and 50 users while latency increased. These short local read workload measurements do not establish production capacity or sustained write throughput. No performance acceptance thresholds were supplied.

Raw summaries and console output are saved as `perf-5vu.json`, `perf-20vu.json`, `perf-50vu.json`, and corresponding `.log` files.

## Booking concurrency results

- Ten rounds of 40 simultaneous same-slot booking requests each produced exactly one HTTP 201, 39 HTTP 409 responses, and one confirmed database booking. Every round passed its invariant.
- Forty simultaneous requests with one idempotency key returned HTTP 201 and the same booking ID. The database contained exactly one booking for that slot.
- Reusing the key with a different payload returned HTTP 409.
- The first attempt received HTTP 401 because the local Compose configuration inherited a Supabase issuer while the script signs tokens with issuer `reservehub`. Its output is retained in `concurrency-auth-mismatch.json`. The isolated API issuer was set to `reservehub` and the full evaluation was rerun successfully. Successful results are in `concurrency-results.json`.

The concurrency script does not cover cancellation and waitlist promotion races. The script creates additional fixture records. The evaluation containers were stopped after completion, and their dedicated database volume was retained.
