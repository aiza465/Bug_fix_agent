from enum import Enum
from typing import Callable

from pydantic import BaseModel

from models.bug_context import BugContext
from models.patch import Hypothesis, PatchAttempt, PatchOutcome
from sandbox.runner import run_tests
from intake.parser import build_bug_context
from patching.patcher import apply_patch, PatchProposal

MAX_PATCH_ATTEMPTS = 3


class AgentState(str, Enum):
    INTAKE = "INTAKE"
    LOCATING_CODE = "LOCATING_CODE"
    DIAGNOSING = "DIAGNOSING"
    PATCHING = "PATCHING"
    TESTING = "TESTING"
    REFLECTING = "REFLECTING"
    AWAITING_HUMAN_INPUT = "AWAITING_HUMAN_INPUT"
    DONE = "DONE"
    ESCALATED = "ESCALATED"


class RunLog(BaseModel):
    state: AgentState
    message: str


# A patch_proposer is any callable with this shape:
#   (bug_context, attempt_number, prior_hypothesis_statements) -> (Hypothesis, PatchProposal)
PatchProposer = Callable[[BugContext, int, list[str]], tuple[Hypothesis, "PatchProposal"]]


class AgentRun:
    """
    Deterministic state machine that owns the actual control flow.
    The LLM (via patch_proposer) is only ever consulted for step-level
    reasoning inside DIAGNOSING/PATCHING -- this class decides what state
    comes next and when to stop. MAX_PATCH_ATTEMPTS is enforced HERE, not
    left to the model, which is what actually prevents infinite loops.
    """

    def __init__(
        self,
        repo_path: str,
        bug_report: str,
        failing_test: str | None,
        patch_proposer: PatchProposer,
    ):
        self.repo_path = repo_path
        self.bug_report = bug_report
        self.failing_test = failing_test
        self.patch_proposer = patch_proposer

        self.state = AgentState.INTAKE
        self.logs: list[RunLog] = []
        self.attempts: list[PatchOutcome] = []
        self.bug_context: BugContext | None = None
        # Tests already failing before we touch anything -- used so
        # "regression" means "something that used to pass now fails",
        # not "every test in the repo must be green", which would be
        # wrong on any repo that has other pre-existing, unrelated bugs.
        self.baseline_failing_tests: set[str] = set()

    def _log(self, msg: str):
        self.logs.append(RunLog(state=self.state, message=msg))

    def run(self) -> "AgentRun":
        self._log(f"Starting run for report: {self.bug_report!r}")

        self.state = AgentState.INTAKE
        self.bug_context = build_bug_context(self.repo_path, self.bug_report, self.failing_test)

        self.state = AgentState.LOCATING_CODE
        if self.bug_context.needs_clarification:
            self.state = AgentState.AWAITING_HUMAN_INPUT
            self._log(self.bug_context.clarification_question or "Need clarification.")
            return self

        # Snapshot what's already broken before any patch, so regression
        # checks later only flag NEW breakage, not pre-existing bugs.
        baseline = run_tests(self.repo_path)
        self.baseline_failing_tests = set(baseline.failing_tests)
        self._log(f"Baseline: {len(self.baseline_failing_tests)} pre-existing failing test(s) noted.")

        self.state = AgentState.DIAGNOSING
        prior_hypotheses: list[str] = []

        for attempt_number in range(1, MAX_PATCH_ATTEMPTS + 1):
            hypothesis, proposal = self.patch_proposer(self.bug_context, attempt_number, prior_hypotheses)
            prior_hypotheses.append(hypothesis.statement)
            self._log(f"Attempt {attempt_number} hypothesis: {hypothesis.statement}")

            self.state = AgentState.PATCHING
            try:
                applied = apply_patch(self.repo_path, proposal)
            except Exception as e:
                self._log(f"Patch application rejected: {e}")
                self.state = AgentState.REFLECTING
                continue

            self.state = AgentState.TESTING
            target_result = run_tests(self.repo_path, self.failing_test)
            self._log(f"Target test result: passed={target_result.passed}")

            outcome = PatchOutcome(
                attempt=PatchAttempt(
                    attempt_number=attempt_number,
                    hypothesis=hypothesis,
                    file_path=proposal.file_path,
                    diff=applied.diff,
                ),
                tests_passed=target_result.passed,
                test_output=target_result.stdout,
            )
            self.attempts.append(outcome)

            if not target_result.passed:
                self.state = AgentState.REFLECTING
                self._log("Target test still failing -- revising hypothesis.")
                continue

            regression_result = run_tests(self.repo_path)
            new_failures = set(regression_result.failing_tests) - self.baseline_failing_tests
            regression_ok = len(new_failures) == 0
            outcome.regression_passed = regression_ok
            self._log(
                f"Regression check: {len(new_failures)} newly-broken test(s) "
                f"(pre-existing failures are not counted)."
            )

            if regression_ok:
                self.state = AgentState.DONE
                self._log("Fix verified, no regressions. Awaiting human approval before final.")
                return self

            self.state = AgentState.REFLECTING
            self._log("Fix caused a regression -- revising hypothesis.")

        self.state = AgentState.ESCALATED
        self._log(
            f"No fix found after {MAX_PATCH_ATTEMPTS} attempts. "
            f"Escalating to human reviewer with summary of what was tried."
        )
        return self

    def summary(self) -> str:
        lines = [f"Final state: {self.state.value}"]
        for a in self.attempts:
            lines.append(
                f"  Attempt {a.attempt.attempt_number}: {a.attempt.hypothesis.statement} "
                f"-> tests_passed={a.tests_passed}, regression_passed={a.regression_passed}"
            )
        return "\n".join(lines)
