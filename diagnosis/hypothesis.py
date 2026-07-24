from models.bug_context import BugContext
from models.patch import Hypothesis
from agent.llm_client import LLMClient


def form_hypothesis(
    bug_context: BugContext,
    file_contents: dict[str, str],
    attempt_number: int,
    llm: LLMClient,
    previous_attempts: list[str] | None = None,
) -> Hypothesis:
    """
    Asks the LLM for a single, explicit root-cause hypothesis -- no code
    yet. This is logged before any patch is written, and previous failed
    hypotheses are passed back in so the model doesn't repeat itself.
    """
    system = (
        "You are a careful bug-diagnosis assistant. Given a bug report and "
        "the contents of the suspected file(s), state ONE clear hypothesis "
        "about the root cause in 2-4 sentences. Do not write code yet."
    )
    files_block = "\n\n".join(f"--- {path} ---\n{content}" for path, content in file_contents.items())
    prior = ""
    if previous_attempts:
        prior = "\n\nPrevious hypotheses that did NOT fix the bug (do not repeat these):\n" + "\n".join(
            f"- {h}" for h in previous_attempts
        )
    prompt = f"Bug report: {bug_context.raw_report}\n\nFiles:\n{files_block}{prior}"
    statement = llm.complete(system, prompt).strip()

    return Hypothesis(
        attempt_number=attempt_number,
        statement=statement,
        target_files=bug_context.affected_files,
    )
