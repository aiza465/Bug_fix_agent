from pydantic import BaseModel, Field


class BugContext(BaseModel):
    """
    Structured understanding of a bug report, produced by the intake step.
    If the agent can't confidently locate the problem, needs_clarification
    is set instead of guessing which file to edit.
    """

    raw_report: str
    affected_files: list[str] = Field(default_factory=list)
    suspected_symbols: list[str] = Field(default_factory=list)
    observed_error: str | None = None
    related_tests: list[str] = Field(default_factory=list)
    confidence: float  # 0.0-1.0, how sure intake is about the location
    needs_clarification: bool = False
    clarification_question: str | None = None
