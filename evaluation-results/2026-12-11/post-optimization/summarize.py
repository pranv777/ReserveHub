"""Summarize the saved repeated k6 runs without selecting the fastest run."""

import json
import statistics
from pathlib import Path


root = Path(__file__).resolve().parent


def read_json(path):
    data = path.read_bytes()
    encoding = "utf-16" if data.startswith(b"\xff\xfe") else "utf-8-sig"
    return json.loads(data.decode(encoding))


def run_result(name):
    metrics = read_json(root / f"{name}.json")["metrics"]
    assert metrics["http_req_failed"]["value"] == 0, name
    assert metrics["checks"]["value"] == 1, name
    return {
        "name": name,
        "requests_per_second": metrics["http_reqs"]["rate"],
        "requests": metrics["http_reqs"]["count"],
        "p50_ms": metrics["http_req_duration"]["p(50)"],
        "p95_ms": metrics["http_req_duration"]["p(95)"],
        "p99_ms": metrics["http_req_duration"]["p(99)"],
        "failed_requests_fraction": metrics["http_req_failed"]["value"],
        "successful_checks_fraction": metrics["checks"]["value"],
    }


def summarize(runs):
    return {
        "runs": runs,
        "median_requests_per_second": statistics.median(
            run["requests_per_second"] for run in runs
        ),
        "median_run_p95_ms": statistics.median(run["p95_ms"] for run in runs),
        "throughput_range": [
            min(run["requests_per_second"] for run in runs),
            max(run["requests_per_second"] for run in runs),
        ],
        "p95_range_ms": [
            min(run["p95_ms"] for run in runs),
            max(run["p95_ms"] for run in runs),
        ],
        "total_requests": sum(run["requests"] for run in runs),
    }


baseline = summarize([run_result(f"baseline-50vu-r{round}") for round in range(1, 4)])
optimized = summarize([run_result(f"optimized-50vu-r{round}") for round in range(1, 4)])
summary = {
    "baseline_50vu": baseline,
    "optimized_50vu": optimized,
    "optimized_20vu": run_result("optimized-20vu"),
    "throughput_increase_percent": (
        optimized["median_requests_per_second"]
        / baseline["median_requests_per_second"] - 1
    ) * 100,
    "p95_reduction_percent": (
        1 - optimized["median_run_p95_ms"] / baseline["median_run_p95_ms"]
    ) * 100,
    "method": {
        "duration_seconds": 60,
        "warmup_seconds": 10,
        "warmup_virtual_users": 5,
        "member_tokens": 50,
        "think_time_seconds": 0.2,
        "requests_per_iteration": 2,
        "baseline": "Committed pre-optimization backend, one worker, pool 20 plus 30 overflow, numbered availability plus booking-history reads.",
        "optimized": "Current backend snapshot, four workers, pool 5 plus 7 overflow per worker, cursor availability plus booking-history reads.",
        "p95_aggregation": "Median of the three per-run p95 values, not a pooled request percentile.",
        "execution": "No application-level timing instrumentation. Docker resource sampling applied equally to all runs.",
        "attribution": "Combined effect of worker configuration and query/pagination changes. Individual contributions are not isolated.",
        "scope": "Local read workload. The optimized availability response omits exact totals.",
        "dataset_before_load": {"resources": 53, "slots": 5033, "bookings": 1022, "profiles": 1256},
        "docker_cpus": 12,
        "docker_memory_bytes": 8144474112,
    },
}
(root / "summary.json").write_text(json.dumps(summary, indent=2))
print(json.dumps(summary, indent=2))
