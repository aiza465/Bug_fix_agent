"""
CLI entry point for real runs (requires ANTHROPIC_API_KEY).

Usage:
    python run_agent.py --repo /path/to/repo --bug "checkout crashes on empty cart"
    python run_agent.py --repo /path/to/repo --bug "..." --test tests/test_cart.py::test_x
"""
import argparse
import json

from agent.llm_client import AnthropicLLMClient
from agent.state_machine import AgentRun
from diagnosis.hypothesis import form_hypothesis
from models.bug_context import BugContext
from models.patch import Hypothesis
from patching.patcher import PatchProposal


def make_llm_patch_proposer(repo_path: str, llm: AnthropicLLMClient):
    def proposer(
        bug_context: BugContext, attempt_number: int, prior_hypotheses: list[str]
    ) -> tuple[Hypothesis, PatchProposal]:
        file_contents = {}
        for f in bug_context.affected_files:
            with open(f"{repo_path}/{f}") as fh:
                file_contents[f] = fh.read()

        hypothesis = form_hypothesis(bug_context, file_contents, attempt_number, llm, prior_hypotheses)

        system = (
            "You fix bugs. Given a hypothesis and file contents, respond with "
            "ONLY valid JSON, no other text: "
            '{"file_path": "...", "find": "<exact text to replace, must appear '
            'exactly once in the file>", "replace": "<new text>"}'
        )
        prompt = f"Hypothesis: {hypothesis.statement}\n\nFiles:\n" + "\n".join(
            f"--- {p} ---\n{c}" for p, c in file_contents.items()
        )
        raw = llm.complete(system, prompt)
        data = json.loads(raw)
        proposal = PatchProposal(**data)
        return hypothesis, proposal

    return proposer


def main():
    parser = argparse.ArgumentParser(description="Autonomous bug-fixing agent")
    parser.add_argument("--repo", required=True, help="Path to the target repo")
    parser.add_argument("--bug", required=True, help="Free-text bug report")
    parser.add_argument("--test", default=None, help="Optional specific failing test id")
    args = parser.parse_args()

    llm = AnthropicLLMClient()
    proposer = make_llm_patch_proposer(args.repo, llm)
    run = AgentRun(args.repo, args.bug, args.test, proposer).run()

    print(run.summary())
    print()
    for log in run.logs:
        print(f"[{log.state.value}] {log.message}")


if __name__ == "__main__":
    main()
