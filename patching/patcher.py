import difflib
from pathlib import Path

from pydantic import BaseModel


class PatchProposal(BaseModel):
    file_path: str
    find: str
    replace: str


class AppliedPatch(BaseModel):
    file_path: str
    diff: str


class PatchScopeError(Exception):
    """Raised when a patch tries to touch a path outside the target repo."""


def _resolve_scoped(repo_path: str, file_path: str) -> Path:
    repo = Path(repo_path).resolve()
    target = (repo / file_path).resolve()
    if repo != target and repo not in target.parents:
        raise PatchScopeError(f"Refusing to edit path outside repo: {file_path}")
    return target


def apply_patch(repo_path: str, proposal: PatchProposal, dry_run: bool = False) -> AppliedPatch:
    """
    Applies a constrained find/replace edit, scoped to inside the target
    repo only. `find` must match exactly once in the file -- same
    uniqueness rule as a safe str_replace tool, which prevents the agent
    from ever doing a silent full-file overwrite. Returns a reviewable
    unified diff; never commits or pushes anything on its own.
    """
    target = _resolve_scoped(repo_path, proposal.file_path)
    original = target.read_text()

    count = original.count(proposal.find)
    if count != 1:
        raise ValueError(
            f"'find' text must match exactly once in {proposal.file_path}, "
            f"found {count} times"
        )

    updated = original.replace(proposal.find, proposal.replace, 1)

    diff = "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=f"a/{proposal.file_path}",
            tofile=f"b/{proposal.file_path}",
        )
    )

    if not dry_run:
        target.write_text(updated)

    return AppliedPatch(file_path=proposal.file_path, diff=diff)
