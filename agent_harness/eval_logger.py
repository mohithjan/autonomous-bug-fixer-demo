import json
from pathlib import Path

from rich.console import Console
from rich.table import Table

console = Console()
TRACES = Path(__file__).resolve().parents[1] / "traces"


def show_step(line):
    style = ("bold red" if " FAIL " in line or "BLOCKED" in line else "yellow"
             if "Feedback" in line else "bold green" if " PASS " in line else "cyan")
    console.print(line, style=style, markup=False, highlight=False)


def finish(state, mode):
    trace = {**state, "mode": mode}
    (TRACES / "latest_trace.json").write_text(json.dumps(trace, indent=2) + "\n", encoding="utf-8")
    diff = trace["diff_summary"]
    table = Table(title=f"Eval Summary ({mode})")
    table.add_column("Metric")
    table.add_column("Value", overflow="fold")
    for label, value in [
        ("Status", trace["status"]), ("Attempts Used", f"{trace['attempt']} / {trace['max_retries']}"),
        ("Guardrail Violations", trace["guardrail_violations"]), ("Files Modified", ", ".join(diff["files"]) or "none"),
        ("Diff Lines +/-", f"+{diff['added']} / -{diff['removed']}"), ("Total Tokens", trace["token_usage"]["total"]),
        ("Latency (LLM)", f"{trace['latency_ms']} ms"),
        ("Outcome", "Ready for PR" if trace["status"] == "RESOLVED_READY_FOR_PR" else trace["last_error"]),
    ]:
        table.add_row(label, str(value))
    console.print(table)
