from operator import add
from typing import Annotated, TypedDict


class TokenUsage(TypedDict):
    prompt: int
    completion: int
    total: int


class DiffSummary(TypedDict):
    files: list[str]
    added: int
    removed: int


class BugFixState(TypedDict):
    issue_text: str
    repo_path: str
    candidate_files: list[str]
    repro_test_path: str
    attempt: int  # Number of completed verification rounds.
    max_retries: int
    last_error: str | dict[str, str]  # Failed assertions keyed by test path, or a gate diagnostic.
    error_hashes: list[str]
    guardrail_violations: int
    token_usage: TokenUsage
    latency_ms: int
    step_logs: Annotated[list[str], add]
    diff_summary: DiffSummary
    status: str


def initial_state(issue: str, repo: str, max_retries: int = 3) -> BugFixState:
    return BugFixState(
        issue_text=issue, repo_path=repo, candidate_files=[],
        repro_test_path="tests/test_repro_issue_42.py", attempt=0, max_retries=max_retries,
        last_error="", error_hashes=[], guardrail_violations=0, latency_ms=0,
        token_usage={"prompt": 0, "completion": 0, "total": 0}, step_logs=[],
        diff_summary={"files": [], "added": 0, "removed": 0}, status="OPEN",
    )
