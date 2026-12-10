import argparse
import json
import subprocess
from pathlib import Path

from dotenv import load_dotenv

from agent_harness.eval_logger import TRACES, console, finish, show_step
from agent_harness.state import initial_state
from agent_harness.tools import REGRESSION, git, require_target, reset_target_repo, run_pytest


def main():
    parser = argparse.ArgumentParser(description="Issue 42: verification-driven bug fixing")
    parser.add_argument("--repo-path", type=Path, default=Path("../shop-pricing-service"))
    parser.add_argument("--issue-file", type=Path, default=TRACES.parent / "issues/issue_42.md")
    parser.add_argument("--mode", choices=["live", "replay"], default="live")
    parser.add_argument("--reset", action="store_true", help="Discard unstaged target changes and untracked repros")
    parser.add_argument("--apply-replay-patch", action="store_true")
    args = parser.parse_args()
    repo = args.repo_path.resolve()
    if args.apply_replay_patch and args.mode != "replay":
        parser.error("--apply-replay-patch requires --mode replay")
    if args.reset:
        reset_target_repo(repo)
    if args.mode == "live" or args.apply_replay_patch:
        require_target(repo)
        if git(repo, "ls-files", "-m", "-o", "--exclude-standard", "-z"):
            parser.error("Unstaged or untracked changes; inspect git status in the target.")

    console.rule(f"LangGraph | {args.mode.upper()}")
    if args.mode == "replay":
        state = json.loads((TRACES / "golden_trace.json").read_text(encoding="utf-8"))
        console.print("Recorded verification run (offline; illustrative model metrics).")
        for line in state["step_logs"]:
            show_step(line)
        if args.apply_replay_patch:
            patch = str(TRACES / "golden.patch")
            git(repo, "apply", "--check", patch)
            git(repo, "apply", patch)
            for path in (state["repro_test_path"], REGRESSION):
                result = run_pytest(repo, path)
                if not result.passed:
                    state.update(status="ESCALATE_HUMAN", last_error=result.failed_assertions)
                line = f"Target verification: {path} | {result.summary}"
                state["step_logs"].append(line)
                show_step(line)
        state.update(repo_path=str(repo), patch_applied=args.apply_replay_patch)
    else:
        from agent_harness.graph import build_graph

        load_dotenv(TRACES.parent / ".env")
        state = initial_state(args.issue_file.read_text(encoding="utf-8"), str(repo))
        shown = 0
        for state in build_graph().stream(state, stream_mode="values"):
            for line in state["step_logs"][shown:]:
                show_step(line)
            shown = len(state["step_logs"])
    finish(state, args.mode)
    return 0 if state["status"] == "RESOLVED_READY_FOR_PR" else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Demo stopped: {exc}") from exc
