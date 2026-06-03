#!/usr/bin/env python3
"""
Harness-neutral verification gates (backpressure).

  python3 scripts/gates.py run      # run gates from gates.toml; exit 1 on failure
  python3 scripts/gates.py context  # Markdown summary for the next agent turn
  python3 scripts/gates.py list     # show configured gates

Gates are declared in gates.toml at the repo root. Each gate is a shell command
run in a working directory; `run` stops at the first failure and writes
.gates/discharge_report.json with output tails + a copy-paste repro command.
`context` prints an agent-friendly Markdown summary (re-running if stale).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
GATES_TOML = REPO_ROOT / "gates.toml"
GATES_DIR = REPO_ROOT / ".gates"
REPORT_PATH = GATES_DIR / "discharge_report.json"
HISTORY_DIR = GATES_DIR / "history"
TAIL_BYTES = 2048
CONTEXT_STALE_SECONDS = 300
SCHEMA_VERSION = 1


def _load_manifest() -> list[dict[str, Any]]:
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib  # type: ignore[no-redef]

    if not GATES_TOML.is_file():
        print(f"Error: {GATES_TOML} not found", file=sys.stderr)
        sys.exit(1)

    with GATES_TOML.open("rb") as f:
        data = tomllib.load(f)

    gates = data.get("gates") or []
    if not isinstance(gates, list):
        print("Error: gates.toml must define [[gates]] entries", file=sys.stderr)
        sys.exit(1)
    return gates


def _enabled_gates(gates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [g for g in gates if g.get("enabled", True)]


def _git_commit() -> str | None:
    if not shutil.which("git"):
        return None
    try:
        r = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if r.returncode == 0:
            return r.stdout.strip() or None
    except (subprocess.TimeoutExpired, OSError):
        pass
    return None


def _tail(text: str, max_bytes: int = TAIL_BYTES) -> str:
    if not text:
        return ""
    enc = text.encode("utf-8", errors="replace")
    if len(enc) <= max_bytes:
        return text
    return enc[-max_bytes:].decode("utf-8", errors="replace")


def _shell_quote(s: str) -> str:
    if re.match(r"^[A-Za-z0-9_./:-]+$", s):
        return s
    return "'" + s.replace("'", "'\"'\"'") + "'"


def _repro_command(gate: dict[str, Any]) -> str:
    cwd = gate.get("cwd") or "."
    cmd = gate.get("cmd", "")
    env = gate.get("env") or {}
    parts: list[str] = [f"cd {REPO_ROOT / cwd}"]
    for k, v in env.items():
        parts.append(f"export {k}={_shell_quote(str(v))}")
    parts.append(cmd)
    return " && ".join(parts)


def _run_gate(gate: dict[str, Any]) -> dict[str, Any]:
    name = gate.get("name", "unnamed")
    cmd = gate.get("cmd", "")
    cwd_rel = gate.get("cwd") or "."
    cwd = (REPO_ROOT / cwd_rel).resolve()
    timeout = gate.get("timeout_seconds")
    env = os.environ.copy()
    for k, v in (gate.get("env") or {}).items():
        env[str(k)] = str(v)

    start = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        exit_code = proc.returncode
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
    except subprocess.TimeoutExpired as e:
        exit_code = 124
        stdout = (e.stdout or "") if isinstance(e.stdout, str) else ""
        stderr = (e.stderr or "") if isinstance(e.stderr, str) else ""
        stderr = (stderr + f"\n[timeout after {timeout}s]").strip()
    except OSError as e:
        exit_code = 1
        stdout = ""
        stderr = str(e)

    duration_ms = int((time.perf_counter() - start) * 1000)
    return {
        "name": name,
        "cmd": cmd,
        "cwd": str(cwd_rel),
        "exit_code": exit_code,
        "duration_ms": duration_ms,
        "stdout_tail": _tail(stdout),
        "stderr_tail": _tail(stderr),
        "repro_command": _repro_command(gate),
        "passed": exit_code == 0,
    }


def _write_report(report: dict[str, Any]) -> None:
    GATES_DIR.mkdir(parents=True, exist_ok=True)
    with REPORT_PATH.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    if report.get("passed"):
        HISTORY_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        shutil.copy2(REPORT_PATH, HISTORY_DIR / f"{ts}.json")


def _load_report() -> dict[str, Any] | None:
    if not REPORT_PATH.is_file():
        return None
    try:
        with REPORT_PATH.open(encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def cmd_run() -> int:
    gates = _enabled_gates(_load_manifest())
    if not gates:
        print("No enabled gates in gates.toml", file=sys.stderr)
        return 1

    results: list[dict[str, Any]] = []
    failed_gate: str | None = None
    passed = True

    print(f"Running {len(gates)} gate(s) from {GATES_TOML.name}\n")
    for gate in gates:
        name = gate.get("name", "unnamed")
        print(f"  [{name}] ... ", end="", flush=True)
        result = _run_gate(gate)
        results.append(result)
        if result["passed"]:
            print(f"ok ({result['duration_ms']}ms)")
        else:
            print(f"FAIL (exit {result['exit_code']}, {result['duration_ms']}ms)")
            passed = False
            failed_gate = name
            break

    report = {
        "schema_version": SCHEMA_VERSION,
        "passed": passed,
        "failed_gate": failed_gate,
        "git_commit": _git_commit(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "gates": results,
    }
    _write_report(report)

    if passed:
        print(f"\nAll gates passed. Report: {REPORT_PATH.relative_to(REPO_ROOT)}")
        return 0

    print(f"\nGate failed: {failed_gate}")
    print(f"Repro: {results[-1]['repro_command']}")
    print(f"Report: {REPORT_PATH.relative_to(REPO_ROOT)}")
    print("Run: python3 scripts/gates.py context")
    return 1


def _report_is_stale(report: dict[str, Any]) -> bool:
    if not report.get("passed"):
        return True
    ts = report.get("timestamp")
    if not ts:
        return True
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - dt).total_seconds()
        return age > CONTEXT_STALE_SECONDS
    except ValueError:
        return True


def _format_context(report: dict[str, Any]) -> str:
    lines = [
        "## Verification gates (backpressure)",
        "",
        f"- **Passed:** {report.get('passed')}",
        f"- **Failed gate:** {report.get('failed_gate') or '—'}",
        f"- **Git:** `{report.get('git_commit') or 'unknown'}`",
        f"- **At:** {report.get('timestamp') or '—'}",
        "",
        "| Gate | Status | ms |",
        "|------|--------|-----|",
    ]
    for g in report.get("gates") or []:
        status = "pass" if g.get("passed") else f"**FAIL** ({g.get('exit_code')})"
        lines.append(f"| {g.get('name')} | {status} | {g.get('duration_ms')} |")

    if not report.get("passed") and report.get("gates"):
        last = report["gates"][-1]
        lines.extend(
            [
                "",
                "### Reproduce",
                "",
                "```bash",
                last.get("repro_command", ""),
                "```",
            ]
        )
        err = (last.get("stderr_tail") or "").strip()
        out = (last.get("stdout_tail") or "").strip()
        combined = err or out
        if combined:
            tail_lines = combined.splitlines()[-30:]
            lines.extend(["", "### Last output (tail)", "", "```", *tail_lines, "```"])

    lines.extend(
        [
            "",
            f"Full report: `{REPORT_PATH.relative_to(REPO_ROOT)}`",
            "",
            "Fix the failing gate before other work. Re-run: `python3 scripts/gates.py run`",
        ]
    )
    return "\n".join(lines)


def cmd_context(*, force_run: bool = False) -> int:
    report = _load_report()
    if force_run or report is None or _report_is_stale(report):
        if report is not None and _report_is_stale(report):
            print("# Report stale or last run failed — re-running gates\n", file=sys.stderr)
        rc = cmd_run()
        report = _load_report()
        if report is None:
            return rc

    print(_format_context(report))
    return 0 if report.get("passed") else 1


def cmd_list() -> int:
    gates = _load_manifest()
    print(f"Gates from {GATES_TOML}:\n")
    for g in gates:
        flag = "enabled" if g.get("enabled", True) else "disabled"
        cwd = g.get("cwd") or "."
        print(f"  [{flag}] {g.get('name')}: cwd={cwd}")
        print(f"         {g.get('cmd', '')[:80]}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Verification gates (backpressure)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="Run all enabled gates")
    sub.add_parser("context", help="Print Markdown backpressure for agents")
    sub.add_parser("list", help="List gates from gates.toml")
    args = parser.parse_args()

    if args.command == "run":
        return cmd_run()
    if args.command == "context":
        return cmd_context()
    if args.command == "list":
        return cmd_list()
    return 1


if __name__ == "__main__":
    sys.exit(main())
