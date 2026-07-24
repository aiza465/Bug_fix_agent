import re

from models.bug_context import BugContext
from codesearch.search import search_repo, FileMatch

STOPWORDS = {
    "the", "a", "an", "is", "are", "to", "of", "and", "on", "in", "when",
    "returns", "it", "for", "with", "this", "that", "some", "sometimes",
}


def _extract_keywords(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z_][a-zA-Z0-9_]+", text)
    return [w for w in words if w.lower() not in STOPWORDS and len(w) > 2]


def build_bug_context(
    repo_path: str, bug_report: str, failing_test: str | None = None
) -> BugContext:
    """
    Turns a free-text bug report (or a failing test id) into a structured,
    validated BugContext. If nothing can be confidently located, or more
    than one file looks equally likely, it asks for clarification instead
    of guessing which file to edit.
    """
    keywords = _extract_keywords(bug_report)
    matches: list[FileMatch] = search_repo(repo_path, keywords)
    non_test_matches = [m for m in matches if "test" not in m.file_path]

    related_tests = (
        [failing_test]
        if failing_test
        else [m.file_path for m in matches if "test" in m.file_path]
    )

    if not non_test_matches:
        return BugContext(
            raw_report=bug_report,
            related_tests=related_tests,
            confidence=0.0,
            needs_clarification=True,
            clarification_question=(
                "I couldn't confidently locate a file related to this report. "
                "Can you point me to the affected file, function, or a failing "
                "test name?"
            ),
        )

    top_score = non_test_matches[0].match_count
    # Anything within 70% of the top match's score is "close enough" to be
    # genuinely ambiguous, rather than guessing at the single top hit.
    close_seconds = [m for m in non_test_matches[1:] if m.match_count >= top_score * 0.7]

    if close_seconds:
        candidates = [non_test_matches[0].file_path, *[m.file_path for m in close_seconds]]
        return BugContext(
            raw_report=bug_report,
            affected_files=candidates,
            related_tests=related_tests,
            confidence=0.4,
            needs_clarification=True,
            clarification_question=(
                f"This could plausibly be in more than one place ({', '.join(candidates)}). "
                "Can you confirm which behavior is wrong, or point to a specific failing test?"
            ),
        )

    return BugContext(
        raw_report=bug_report,
        affected_files=[non_test_matches[0].file_path],
        related_tests=related_tests,
        confidence=0.8,
        needs_clarification=False,
    )
