"""Install pytest in the disposable container and run the backend checks."""

import subprocess
import sys


subprocess.run(
    [sys.executable, "-m", "pip", "install", "pytest>=8,<9"],
    check=True,
    stderr=subprocess.STDOUT,
)
result = subprocess.run(
    [
        sys.executable,
        "-m",
        "pytest",
        "tests/unit",
        "tests/integration",
        "tests/concurrency",
        "-q",
        "-p",
        "no:cacheprovider",
    ],
    stderr=subprocess.STDOUT,
)
sys.exit(result.returncode)
