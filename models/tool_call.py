from typing import Literal, Union
from pydantic import BaseModel, Field


class ReadFileCall(BaseModel):
    action: Literal["read_file"] = "read_file"
    path: str


class SearchRepoCall(BaseModel):
    action: Literal["search_repo"] = "search_repo"
    keywords: list[str]


class ApplyPatchCall(BaseModel):
    action: Literal["apply_patch"] = "apply_patch"
    file_path: str
    find: str
    replace: str


class RunTestsCall(BaseModel):
    action: Literal["run_tests"] = "run_tests"
    test_target: str | None = None


class ToolCallEnvelope(BaseModel):
    """
    Wraps any tool call before it's executed. Malformed or out-of-policy
    calls (wrong action name, missing fields) fail Pydantic validation
    right here and are rejected before ever reaching an executor -- the
    LLM is never allowed to run a raw shell string or freeform file write.
    """

    call: Union[ReadFileCall, SearchRepoCall, ApplyPatchCall, RunTestsCall] = Field(
        discriminator="action"
    )


class ToolCallResult(BaseModel):
    action: str
    success: bool
    output: str
    error: str | None = None
