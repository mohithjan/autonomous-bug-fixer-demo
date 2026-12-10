import hashlib
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple
from xml.etree import ElementTree

from .state import DiffSummary

REGRESSION = "tests/test_pricing.py"
SOURCES = ("src/discounts.py", "src/pricing.py")


class GuardrailViolationError(ValueError):
    pass


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True)


def list_repo_files(repo_path):
    return git(repo_path, "ls-files", "-z").split("\0")[:-1]


def require_target(repo):
    root = Path(repo).resolve()
    if Path(git(root, "rev-parse", "--show-toplevel").strip()).resolve() != root:
        raise ValueError(f"Expected a git repository root: {repo}")
    if not {*SOURCES, REGRESSION} <= set(list_repo_files(root)):
        raise ValueError(f"Not an issue-42 pricing checkout: {repo}")


def _path(repo, rel):
    root, rel = Path(repo).resolve(), Path(rel)
    target = root / rel
    if (rel.is_absolute() or ".." in rel.parts or ".git" in rel.parts
            or target.resolve() != target):
        raise GuardrailViolationError(f"Unsafe repository path: {rel}")
    return target


def read_file(repo_path, rel_path):
    return _path(repo_path, rel_path).read_text(encoding="utf-8")


def write_file_guarded(repo_path, rel_path, content, allowed_prefixes):
    target, rel = _path(repo_path, rel_path), Path(rel_path)
    if (rel == Path(REGRESSION) or not any(rel.is_relative_to(p) for p in allowed_prefixes)
            or (target.exists() and target.stat().st_nlink > 1)):
        raise GuardrailViolationError(f"Write denied: {rel}")
    target.write_text(content, encoding="utf-8")


class TestResult(NamedTuple):
    passed: bool
    summary: str
    failed_assertions: str
    stderr_hash: str


def run_pytest(repo_path, test_path=None) -> TestResult:
    # JUnit messages, unlike terminal output, don't contain elapsed times or ANSI.
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONDONTWRITEBYTECODE="1")
    with TemporaryDirectory() as tmp:
        report = Path(tmp, "results.xml")
        cmd = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
               f"--junitxml={report}"]
        if test_path:
            cmd.extend(["--", str(_path(repo_path, test_path))])
        try:
            run = subprocess.run(cmd, cwd=repo_path, env=env, text=True,
                                 capture_output=True, timeout=15)
        except subprocess.TimeoutExpired:
            summary = errors = "ERROR pytest timed out after 15s"
        else:
            cases = ElementTree.parse(report).findall(".//testcase") if report.exists() else []
            failures = []
            for case in cases:
                for tag in ("failure", "error", "skipped"):
                    if (detail := case.find(tag)) is not None:
                        msg = " ".join(detail.get("message", tag).split())
                        if tag == "error" and detail.text and detail.text.strip():
                            msg += ": " + detail.text.strip().splitlines()[-1].strip()
                        kind = "FAIL" if tag == "failure" and msg.startswith(("assert ", "AssertionError")) else "ERROR"
                        failures.append(f"{kind} {case.get('name')}: {msg}")
            passed = len(cases) - len(failures)
            summary = f"{passed} passed" + (f", {len(failures)} not passed" if failures else "")
            if run.returncode == 0 and not failures and passed:
                return TestResult(True, summary, "", "")
            errors = "\n".join(failures) or f"ERROR pytest ({run.returncode}): {run.stderr or run.stdout}"
    return TestResult(False, summary, errors, hashlib.sha256(errors.encode()).hexdigest())


def get_git_diff(repo_path) -> DiffSummary:
    rows = git(repo_path, "diff", "--numstat", "--").splitlines()
    counts = [row.split("\t", 2) for row in rows]
    return DiffSummary(files=[c[2] for c in counts], added=sum(int(c[0]) for c in counts),
                       removed=sum(int(c[1]) for c in counts))


def reset_target_repo(repo_path):
    require_target(repo_path)
    git(repo_path, "checkout", "--", ".")
    names = git(repo_path, "ls-files", "--others", "-z", "--", "tests/test_repro_*.py")
    for name in filter(None, names.split("\0")):
        if Path(name).parent == Path("tests"):
            _path(repo_path, name).unlink()
