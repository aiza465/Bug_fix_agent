# Autonomous Coding Assistant & Bug Resolution Agent

Khizex AI Engineering Internship — Week 2

## What this is

Point it at a Python repo + a bug report (free text or a failing test id).
It locates the relevant code, forms an explicit hypothesis, writes a patch,
runs the test suite in a sandbox to check itself, and either fixes the bug,
asks a clarifying question, or escalates to a human after repeated failed
attempts — all governed by a deterministic state machine, not by the LLM's
free-form judgment.

## Architecture

```
models/       Pydantic schemas — BugContext, Hypothesis, PatchAttempt,
              PatchOutcome, TestRunResult, ToolCallEnvelope
sandbox/      runs pytest in a subprocess with a hard timeout, scoped to
              the target repo, returns a typed TestRunResult
codesearch/   keyword search across the repo's .py files to locate
              relevant files
intake/       turns a free-text bug report into a validated BugContext;
              asks for clarification instead of guessing if the report
              is vague or multiple files look equally likely
diagnosis/    calls the LLM to state ONE explicit hypothesis before any
              code is written, logging it
patching/     constrained find/replace edit tool, scoped to inside the
              repo only, returns a reviewable unified diff
agent/        the state machine (loop control) + the LLM client wrapper
demo/         runs all 4 required demo scenarios with hardcoded patches,
              proving the state machine's control flow without needing
              an API key
run_agent.py  real CLI entry point — wires the state machine to the
              actual Anthropic API
```

## Why this reasoning/planning approach

The LLM (Claude, via the Anthropic API) is used ONLY for step-level
reasoning: forming a hypothesis and proposing a patch. It is never given
control over what happens next — that's `agent/state_machine.py`'s job.
This is what actually prevents infinite loops: `MAX_PATCH_ATTEMPTS = 3`
is enforced in Python, not left to the model to decide when to stop.

**Limitations**: keyword-based code search (not embeddings or AST-aware)
means it can miss semantically-related code that doesn't share vocabulary
with the bug report, and it can also flag false ambiguity when unrelated
files happen to share common words. It also has no memory of past runs —
each bug report starts a fresh state machine. And the LLM can produce a
patch that passes the target test for the wrong reason (overfitting to the
test rather than actually fixing the root cause) — the regression check
catches some but not all of this class of failure.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # then fill in ANTHROPIC_API_KEY
```

## Running it — two ways

**1. See the state machine actually work, no API key needed:**
```bash
python demo/run_demo.py
```
Runs all 4 required scenarios (clean fix, clarifying question, failed-then-
revised patch, escalation) against fresh copies of `toy_buggy_repo`, using
hardcoded patch proposals instead of a live LLM call, and asserts each one
ends in the expected state. This is your demo recording material.

**2. Run it for real, against a real bug, with the real LLM:**
```bash
python run_agent.py --repo /path/to/some/repo --bug "checkout crashes on empty cart"
# or target a specific failing test:
python run_agent.py --repo /path/to/some/repo --bug "..." --test tests/test_x.py::test_y
```

## Running in PyCharm

1. **Open the project**: File → Open → select this folder.
2. **Set up the interpreter**: PyCharm will usually prompt you to create a
   virtualenv. If not: Settings → Project → Python Interpreter → Add
   Interpreter → New Virtualenv Environment.
3. **Install dependencies**: open the Terminal tab at the bottom of
   PyCharm and run `pip install -r requirements.txt` (this uses the
   interpreter you just set up).
4. **Set the API key** (only needed for `run_agent.py`, not the demo):
   Run → Edit Configurations → select your run config → Environment
   Variables → add `ANTHROPIC_API_KEY=sk-ant-...`.
   (Or just `cp .env.example .env`, fill it in, and use a plugin like
   EnvFile, or simplest: `export ANTHROPIC_API_KEY=...` in the same
   terminal before running.)
5. **Run the demo**: right-click `demo/run_demo.py` in the project tree →
   Run 'run_demo'. You should see all 4 scenarios print their state
   transitions and end with "All 4 scenarios ran and asserted their
   expected final state."
6. **Run it for real**: right-click `run_agent.py` → Run, or use the
   Terminal tab with the command above. Add `--repo` and `--bug` as
   Run/Debug Configuration → Parameters if you want it runnable via the
   green Run button without typing args each time.

No special PyCharm settings are required beyond a working interpreter —
this is plain Python + pydantic + the anthropic SDK, no exotic tooling.

## Safety & guardrails (already built in)

- The LLM never runs shell commands directly — the only file-modification
  path is `patching/apply_patch`, which requires an exact, unique
  find/replace match (same rule as a safe str_replace tool) and refuses
  to touch any path outside the target repo (`PatchScopeError`).
- Every tool call is validated through a Pydantic model
  (`models/tool_call.py`) before execution.
- `sandbox/runner.py` enforces a hard subprocess timeout so a hanging test
  can't block the agent forever (verified — killing a deliberately
  hanging test at exactly the configured timeout).
- Nothing is committed or pushed automatically — every patch just ends up
  as a diff in `PatchOutcome.attempt.diff` for a human to review and
  approve.
