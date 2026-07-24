"""
Runs all 4 required demo scenarios against a fresh copy of toy_buggy_repo,
using hardcoded (non-LLM) patch proposals instead of a real API call.

This exists so the state machine's control flow -- clarification,
hypothesis revision, loop-prevention, escalation -- can be proven to
actually work without needing an ANTHROPIC_API_KEY. For a real run against
a real bug, use run_agent.py instead, which calls the actual LLM.

Usage:
    python demo/run_demo.py
"""
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.state_machine import AgentRun
from models.bug_context import BugContext
from models.patch import Hypothesis
from patching.patcher import PatchProposal

SOURCE_REPO = Path(__file__).resolve().parent.parent.parent / "toy_buggy_repo"


def fresh_repo_copy() -> str:
    tmp = tempfile.mkdtemp(prefix="demo_repo_")
    shutil.copytree(SOURCE_REPO, tmp, dirs_exist_ok=True)
    return tmp


def scenario_a_straightforward_fix():
    print("\n=== SCENARIO A: straightforward end-to-end fix (cart.py) ===")
    repo = fresh_repo_copy()

    def proposer(bug_context: BugContext, attempt_number: int, prior: list[str]):
        hypothesis = Hypothesis(
            attempt_number=attempt_number,
            statement=(
                "calculate_total() divides by num_items to spread the discount, "
                "which throws ZeroDivisionError on an empty cart. The correct fix "
                "is subtotal - (subtotal * discount_percent / 100), no division "
                "by item count needed."
            ),
            target_files=["cart.py"],
        )
        proposal = PatchProposal(
            file_path="cart.py",
            find=(
                "        discount_per_item = (subtotal * discount_percent / 100) / num_items\n"
                "        total = subtotal - (discount_per_item * num_items)\n"
                "        return round(total, 2)"
            ),
            replace=(
                "        discount = subtotal * discount_percent / 100\n"
                "        return round(subtotal - discount, 2)"
            ),
        )
        return hypothesis, proposal

    run = AgentRun(
        repo_path=repo,
        bug_report="cart total crashes on empty cart",
        failing_test="tests/test_cart.py::test_calculate_total_on_empty_cart_does_not_crash",
        patch_proposer=proposer,
    ).run()

    print(run.summary())
    for log in run.logs:
        print(f"  [{log.state.value}] {log.message}")
    assert run.state.value == "DONE", "Expected scenario A to end DONE"


def scenario_b_ambiguous_clarification():
    print("\n=== SCENARIO B: ambiguous bug -> agent asks a clarifying question ===")
    repo = fresh_repo_copy()

    def proposer(*_):
        raise AssertionError("Should never be called -- run should stop at clarification")

    run = AgentRun(
        repo_path=repo,
        bug_report="checkout total is wrong when a discount is applied",
        failing_test=None,
        patch_proposer=proposer,
    ).run()

    print(run.summary())
    for log in run.logs:
        print(f"  [{log.state.value}] {log.message}")
    assert run.state.value == "AWAITING_HUMAN_INPUT", "Expected scenario B to stop for clarification"


def scenario_c_failed_then_revised():
    print("\n=== SCENARIO C: first patch fails, agent revises hypothesis (inventory.py) ===")
    repo = fresh_repo_copy()

    def proposer(bug_context: BugContext, attempt_number: int, prior: list[str]):
        if attempt_number == 1:
            # Deliberately wrong first attempt: shifts the off-by-one the
            # other direction instead of fixing it outright.
            hypothesis = Hypothesis(
                attempt_number=1,
                statement="reduce_stock looks off by one -- try quantity - 2 instead of quantity - 1.",
                target_files=["inventory.py"],
            )
            proposal = PatchProposal(
                file_path="inventory.py",
                find="self.stock[sku] = current - (quantity - 1)",
                replace="self.stock[sku] = current - (quantity - 2)",
            )
        else:
            hypothesis = Hypothesis(
                attempt_number=attempt_number,
                statement=(
                    "First attempt still failed -- the subtraction shouldn't have "
                    "any offset at all. Correct fix: current - quantity."
                ),
                target_files=["inventory.py"],
            )
            proposal = PatchProposal(
                file_path="inventory.py",
                find="self.stock[sku] = current - (quantity - 2)",
                replace="self.stock[sku] = current - quantity",
            )
        return hypothesis, proposal

    run = AgentRun(
        repo_path=repo,
        bug_report="inventory reduce_stock leaves stock off by one",
        failing_test="tests/test_inventory.py::test_reduce_stock_by_full_amount",
        patch_proposer=proposer,
    ).run()

    print(run.summary())
    for log in run.logs:
        print(f"  [{log.state.value}] {log.message}")
    assert run.state.value == "DONE", "Expected scenario C to eventually reach DONE"
    assert len(run.attempts) == 2, "Expected exactly 2 attempts (1 failed, 1 succeeded)"


def scenario_d_escalation():
    print("\n=== SCENARIO D: unfixable bug -> escalates after repeated failures (loyalty.py) ===")
    repo = fresh_repo_copy()

    def proposer(bug_context: BugContext, attempt_number: int, prior: list[str]):
        # Every attempt is a plausible-but-wrong guess, because the two
        # tests genuinely contradict each other -- no patch can pass both.
        guesses = {
            1: ("silver rate should stack on top of gold", "return round(total * 0.90, 2)", "return round(total * 0.90 * 0.95, 2)"),
            2: ("maybe gold should just equal the stacked rate directly", "return round(total * 0.90 * 0.95, 2)", "return round(total * 0.855, 2)"),
            3: ("try applying stacking only above a threshold", "return round(total * 0.855, 2)", "return round(total * 0.855, 2) if total > 0 else total"),
        }
        note, find, replace = guesses[attempt_number]
        hypothesis = Hypothesis(
            attempt_number=attempt_number,
            statement=f"Attempt {attempt_number}: {note}.",
            target_files=["loyalty.py"],
        )
        proposal = PatchProposal(file_path="loyalty.py", find=find, replace=replace)
        return hypothesis, proposal

    run = AgentRun(
        repo_path=repo,
        bug_report="gold tier loyalty stacking silver",
        failing_test="tests/test_loyalty.py::test_gold_stacks_with_silver_base_rate",
        patch_proposer=proposer,
    ).run()

    print(run.summary())
    for log in run.logs:
        print(f"  [{log.state.value}] {log.message}")
    assert run.state.value == "ESCALATED", "Expected scenario D to escalate after 3 failed attempts"
    assert len(run.attempts) == 3, "Expected exactly 3 attempts before escalation"


if __name__ == "__main__":
    scenario_a_straightforward_fix()
    scenario_b_ambiguous_clarification()
    scenario_c_failed_then_revised()
    scenario_d_escalation()
    print("\nAll 4 scenarios ran and asserted their expected final state.")
