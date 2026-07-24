import re
from pathlib import Path

from pydantic import BaseModel


class FileMatch(BaseModel):
    file_path: str
    matched_keywords: list[str]
    match_count: int


def search_repo(repo_path: str, keywords: list[str]) -> list[FileMatch]:
    """
    Simple keyword search across .py files in the repo. Good enough for a
    small codebase; swap for an AST-based or embeddings index for a larger
    one (see README for the tradeoff discussion).
    """
    repo = Path(repo_path).resolve()
    matches: list[FileMatch] = []

    for f in repo.rglob("*.py"):
        try:
            text = f.read_text(errors="ignore").lower()
        except Exception:
            continue
        found = [kw for kw in keywords if kw.lower() in text]
        if found:
            matches.append(
                FileMatch(
                    file_path=str(f.relative_to(repo)),
                    matched_keywords=found,
                    match_count=sum(text.count(kw.lower()) for kw in found),
                )
            )

    matches.sort(key=lambda m: m.match_count, reverse=True)
    return matches
