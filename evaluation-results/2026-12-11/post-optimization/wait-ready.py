"""Wait for the isolated API before running booking correctness checks."""

import time
import urllib.error
import urllib.request


for attempt in range(60):
    try:
        with urllib.request.urlopen(
            "http://127.0.0.1:8000/api/v1/health/ready", timeout=2
        ) as response:
            if response.status == 200:
                print("API ready")
                break
    except (urllib.error.URLError, TimeoutError):
        time.sleep(1)
else:
    raise RuntimeError("The isolated API did not become ready.")
