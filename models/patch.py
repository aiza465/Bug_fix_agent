from pydantic import BaseModel


class Hypothesis(BaseModel):
    """An explicit, logged root-cause hypothesis, formed before any patch is written."""

    attempt_number: int
    statement: str
    target_files: list[str]


class PatchAttempt(BaseModel):
    attempt_number: int
    hypothesis: Hypothesis
    file_path: str
    diff: str


class PatchOutcome(BaseModel):
    attempt: PatchAttempt
    tests_passed: bool
    regression_passed: bool | None = None
    test_output: str
