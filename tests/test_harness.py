import json
import shutil
import sys
from subprocess import run
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage

from agent_harness.graph import build_graph
from agent_harness.nodes import ROOT
from agent_harness.state import initial_state
from agent_harness.tools import (REGRESSION, SOURCES, GuardrailViolationError, git,
                                 read_file, reset_target_repo, run_pytest, write_file_guarded)


@pytest.fixture
def target(tmp_path):
    repo = tmp_path / "shop-pricing-service"
    shutil.copytree(ROOT / "examples/shop-pricing-service", repo)
    git(repo, "init", "-q")
    git(repo, "add", "--", "src", "tests")
    return repo


def scripted_run(repo, edits, budget=3):
    responses = [list(reversed(SOURCES)), *edits]
    llm = Mock()
    llm.invoke.side_effect = [
        AIMessage(content=json.dumps(r), usage_metadata={"input_tokens": 110, "output_tokens": 42,
                                                        "total_tokens": 152}) for r in responses]
    state = initial_state((ROOT / "issues/issue_42.md").read_text(), str(repo), budget)
    return build_graph(llm).invoke(state), llm


def correct_edits(repo):
    return [{"path": p, "content": read_file(repo, p).replace(old, new)} for p, old, new in [
        (SOURCES[0], "subtotal - (credits[0] if credits else 0)", "max(0, subtotal - sum(credits))"),
        (SOURCES[1], "return net + 1.50", "return net + 1.50 if net else 0"),
    ]]


def test_retry_uses_verifier_feedback(target):
    state, model = scripted_run(target, correct_edits(target))
    payloads = [json.loads(c.args[0][1][1]) for c in model.invoke.call_args_list[1:]]
    assert list(payloads[0]["sources"]) == [SOURCES[0]]
    assert list(payloads[1]["sources"]) == list(SOURCES)
    assert "assert 1.5 == 0" in payloads[1]["failed_assertions"][state["repro_test_path"]]
    assert state["status"] == "RESOLVED_READY_FOR_PR" and state["attempt"] == 2
    assert state["token_usage"]["total"] == 456
    assert state["diff_summary"] == {"files": list(SOURCES), "added": 2, "removed": 2}


@pytest.mark.parametrize(("budget", "reason"), [(3, "Repeated"), (1, "budget")])
def test_failed_verification_stops(target, budget, reason):
    noop = {"path": SOURCES[0], "content": read_file(target, SOURCES[0])}
    state, _ = scripted_run(target, [noop, noop], budget)
    assert state["status"] == "ESCALATE_HUMAN" and reason in state["last_error"]
    assert state["attempt"] == min(budget, 2)


def test_regression_write_escalates(target):
    original = read_file(target, REGRESSION)
    state, _ = scripted_run(target, [{"path": REGRESSION, "content": ""}])
    assert state["guardrail_violations"] == 1 and state["status"] == "ESCALATE_HUMAN"
    assert read_file(target, REGRESSION) == original


@pytest.mark.parametrize("broken_import", [False, True])
def test_reproduction_requires_real_assertion_failure(target, broken_import):
    for edit in correct_edits(target):
        write_file_guarded(target, edit["path"], edit["content"], SOURCES)
    if broken_import:
        write_file_guarded(target, SOURCES[0], "from nonexistent_module import f\n", SOURCES)
    state, model = scripted_run(target, [])
    assert model.invoke.call_count == 1 and state["attempt"] == 0
    assert state["status"] == "ESCALATE_HUMAN"
    assert ("ModuleNotFoundError" if broken_import else "already passes") in state["last_error"]


def test_write_boundary_and_reset(target):
    source = target / "src"
    (source / "alias").symlink_to(target / REGRESSION)
    (source / "hardlink").hardlink_to(target / REGRESSION)
    for path in [REGRESSION, "src/alias", "src/hardlink", "src/../tests/test_pricing.py",
                 str(target / SOURCES[0]), "src_backup/file"]:
        with pytest.raises(GuardrailViolationError):
            write_file_guarded(target, path, "", ["src", "tests"])
    write_file_guarded(target, SOURCES[0], "# changed", ["src/"])
    (target / "tests/test_repro_7.py").touch()
    (target / "tests/notes.txt").touch()
    reset_target_repo(target)
    assert "def discounted_subtotal" in read_file(target, SOURCES[0])
    assert not (target / "tests/test_repro_7.py").exists() and (target / "tests/notes.txt").exists()


def test_replay_applies_and_rechecks_target(target):
    demo = target.parent / "autonomous-bug-fixer-demo"
    demo.mkdir()
    shutil.copy2(ROOT / "run_demo.py", demo)
    for name in ("agent_harness", "traces"):
        shutil.copytree(ROOT / name, demo / name)
    cmd = [sys.executable, "run_demo.py", "--mode", "replay", "--reset"]
    result = run([*cmd, "--apply-replay-patch"], cwd=demo, check=True, capture_output=True, text=True)
    assert result.stdout.count("Target verification:") == 2
    assert run_pytest(target).summary == "6 passed"
    playback = run(cmd, cwd=demo, check=True, capture_output=True, text=True).stdout
    print(playback)
    markers = ["Attempt 1 FAIL", "Verification Feedback", "Attempt 2 PASS", "Eval Summary"]
    offsets = [playback.index(marker) for marker in markers]
    assert offsets == sorted(offsets)
    assert git(target, "diff") == "" and not (target / "tests/test_repro_issue_42.py").exists()
    trace = json.loads((demo / "traces/latest_trace.json").read_text())
    assert not trace["patch_applied"] and trace["status"] == "RESOLVED_READY_FOR_PR"
