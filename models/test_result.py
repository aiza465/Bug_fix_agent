from pydantic import BaseModel, Field


class TestRunResult(BaseModel):
    """Typed, validated result of running pytest against a repo."""

    exit_code: int
    passed: bool
    timed_out: bool = False
    stdout: str
    stderr: str
    failing_tests: list[str] = Field(default_factory=list)
    duration_seconds: float
