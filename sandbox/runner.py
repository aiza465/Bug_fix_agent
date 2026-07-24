import re
import subprocess
import time
from pathlib import Path

from models.test_result import TestRunResult

# Matches lines like: "FAILED tests/test_cart.py::test_calculate_total ..."
FAILED_LINE = re.compile(r"^FAILED (\S+)", re.MULTILINE)

DEFAULT_TIMEOUT_SECONDS = 30


def run_tests(
    repo_path: str,
    test_target: str | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> TestRunResult:
    """
    Run pytest against a target repo inside a subprocess, with a hard
    timeout, and return a typed, validated result. Execution is scoped to
    repo_path (that's the subprocess cwd) -- nothing outside it is touched.
    """
    repo = Path(repo_path).resolve()
    if not repo.is_dir():
        raise ValueError(f"repo_path does not exist or is not a directory: {repo}")

    cmd = ["python", "-m", "pytest", "-v", "--tb=short"]
    if test_target:
        cmd.append(test_target)

    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(repo),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
        duration = time.monotonic() - start
        failing_tests = FAILED_LINE.findall(proc.stdout)
        return TestRunResult(
            exit_code=proc.returncode,
            passed=proc.returncode == 0,
            timed_out=False,
            stdout=proc.stdout,
            stderr=proc.stderr,
            failing_tests=failing_tests,
            duration_seconds=round(duration, 3),
        )
    except subprocess.TimeoutExpired as e:
        duration = time.monotonic() - start
        return TestRunResult(
            exit_code=-1,
            passed=False,
            timed_out=True,
            stdout=(e.stdout or ""),
            stderr=(e.stderr or "") + "\n[sandbox] execution timed out",
            failing_tests=[],
            duration_seconds=round(duration, 3),
        )
