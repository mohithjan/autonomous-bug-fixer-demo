# Autonomous bug fixer: trust the gate, not the patcher

An eight-minute VSCode demo of a LangGraph retry loop. The model proposes source
edits; pytest decides whether the issue is fixed. The harness lives here; all
product reads, writes and tests happen in a **separate pricing checkout**.
No mode commits, pushes or opens a PR.

## Setup

From the harness root in a Bash terminal (Python 3.11+ and Git):

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run_demo.py --mode replay             # offline, no token or target needed
```

For live, reset or patch application, use a disposable `../shop-pricing-service`
checkout. If you don't have one, these commands build the exact issue-42 baseline
from the included example. **Run only if the sibling path does not exist.**

```bash
mkdir ../shop-pricing-service &&
  cp -R examples/shop-pricing-service/. ../shop-pricing-service/ &&
  git -C ../shop-pricing-service init &&
  git -C ../shop-pricing-service add -- src tests
```

The Git index is the baseline; no target commit is necessary. For another
compatible checkout pass `--repo-path /path/to/shop-pricing-service`. It must
track `src/{discounts,pricing}.py` and `tests/test_pricing.py` and implement the
API in `issues/repro_42.py`. The repro is fixed for issue 42, not generated from
arbitrary issue text.

## Live: GitHub Models

Use a GitHub token with **Models: read** and access to `openai/gpt-4o-mini`.
Enter it without putting its value in shell history:

```bash
read -rsp 'GitHub token: ' GITHUB_TOKEN; echo
export GITHUB_TOKEN
python run_demo.py --mode live --repo-path ../shop-pricing-service --issue-file issues/issue_42.md
```

Alternatively copy `.env.example` to `.env` and set `GITHUB_TOKEN` there. The
default endpoint is `https://models.github.ai/inference`; override it or the model
with `GITHUB_MODELS_BASE_URL` or `MODEL_NAME`. Live mode sends issue text, tracked
filenames, selected sources, the repro and verification feedback to the configured
endpoint. Use only a trusted target you are authorized to share. Pytest executes
target and model-written Python: **the file guard is not an execution sandbox**.
Run live in a disposable, isolated development environment.

## Eight-minute walkthrough

| Time | Show | What to look for |
|---|---|---|
| 0–2 min | `issues/issue_42.md`, `agent_harness/graph.py` | Follow the RED gate, then the edge from `verify` back to `patch`. |
| 2–4 min | `agent_harness/tools.py`, `nodes.py` | The patcher can write only in scope. It cannot change the regression test. The reproducer alone writes the fixed repro. |
| 4–6 min | Run live, or replay below | Attempt 1 fixes credits; the fee assertion still fails. Attempt 2 gets that exact assertion and `src/pricing.py`. Both three-test tiers must pass. |
| 6–8 min | Eval Summary, `traces/latest_trace.json`, target `git diff` | Inspect attempts, token usage, model latency and tracked lines changed. The new repro is untracked and excluded from source-diff totals. |

```bash
python run_demo.py --mode replay --reset
python run_demo.py --mode replay --reset --apply-replay-patch
git -C ../shop-pricing-service diff
python run_demo.py --mode live --reset
```

**`--reset` discards unstaged tracked changes** via `git checkout -- .` and deletes
untracked `tests/test_repro_*.py`; it preserves staged content and unrelated
untracked files. Live and patch application require the working tree to match
the index with no non-ignored untracked files.

**Replay** prints `traces/golden_trace.json` instantly. The tests and diff were
recorded against the example; model timings and token counts are illustrative.
Replay without `--reset` or `--apply-replay-patch` never touches the target.
Application first checks the bundled unified diff, applies both fixes and the
repro, then actually reruns both tiers. An incompatible patch is refused.

**Live** is not scripted. If the repro is green or broken, the run escalates
without patching. A repeated verification signature or three failed attempts
also escalates. Review requires a nonempty diff confined to suspects, with at
most 24 added + removed lines. A successful run exits 0; escalation exits 1.
The suite can be exercised offline with `python -m pytest -q`.
