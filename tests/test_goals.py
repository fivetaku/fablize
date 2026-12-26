#!/usr/bin/env python3
"""Goal engine: a failed or blocked story is never reported as complete, and can be reopened.

Run directly: `python3 tests/test_goals.py`.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

GOALS = Path(__file__).resolve().parents[1] / "scripts" / "goals.py"
VERIFY = ("--verify-cmd", "true", "--verify-evidence", "ok")


def main() -> int:
    failures: list[str] = []

    def check(name: str, ok: bool, got: str = "") -> None:
        if not ok:
            failures.append(f"{name}: {got.strip()[-200:]}")

    def plan(statuses: list[str]):
        """Create one story per status and checkpoint each; return (run, last output, dir)."""
        d = tempfile.mkdtemp(prefix="fablize-goals-")

        def run(*args: str) -> tuple[int, str]:
            p = subprocess.run([sys.executable, str(GOALS), *args], cwd=d, capture_output=True, text=True)
            return p.returncode, p.stdout + p.stderr

        run("create", "--brief", "t", *[x for i in range(len(statuses)) for x in ("--goal", f"s{i}::o{i}")])
        out = ""
        for i, st in enumerate(statuses, 1):
            run("next")
            _, out = run("checkpoint", "--id", f"G{i:03d}", "--status", st, "--evidence", "e", *(VERIFY if st == "complete" else ()))
        return run, out, d

    run, out, _ = plan(["complete", "complete"])
    check("all complete still says complete", "all stories complete" in out and "NOT complete" not in out, out)
    check("next after all complete", "all stories complete" in run("next")[1])

    for st in ("failed", "blocked"):
        for order in ([st, "complete"], ["complete", st]):
            run, out, d = plan(order)
            bad = f"G{order.index(st) + 1:03d}"
            check(f"{order} checkpoint", "NOT complete" in out and "all stories complete" not in out and bad in out, out)
            _, nxt = run("next")
            check(f"{order} next", "NOT complete" in nxt and bad in nxt, nxt)
            rc, msg = run("checkpoint", "--id", bad, "--status", "complete", "--evidence", "e", *VERIFY)
            check(f"{order} closed story points to reopen", rc != 0 and f"next --id {bad}" in msg, msg)
            rc, msg = run("next", "--id", bad)
            check(f"{order} reopen", rc == 0 and f"handoff — {bad}" in msg, msg)
            check(f"{order} reopen is idempotent", run("next", "--id", bad)[0] == 0)
            _, msg = run("checkpoint", "--id", bad, "--status", "complete", "--evidence", "e", *VERIFY)
            check(f"{order} finished after reopen", "all stories complete" in msg, msg)
            events = [json.loads(x)["event"] for x in (Path(d) / ".fablize/ledger.jsonl").read_text(encoding="utf-8").splitlines()]
            check(f"{order} reopen is logged once", events.count("story_reopened") == 1, str(events))

    run, _, _ = plan(["complete"])
    check("complete story cannot be reopened", run("next", "--id", "G001")[0] != 0)
    check("unknown story", run("next", "--id", "G009")[0] != 0)

    run, _, _ = plan(["blocked"])
    run("create", "--force", "--brief", "t", "--goal", "a::b", "--goal", "c::d", "--goal", "e::f")
    run("next"); run("checkpoint", "--id", "G001", "--status", "blocked", "--evidence", "e"); run("next")
    rc, msg = run("next", "--id", "G001")
    check("cannot reopen while another story is active", rc != 0 and "G002" in msg, msg)

    for name in ("goals.json", "ledger.jsonl"):
        d = Path(tempfile.mkdtemp(prefix="fablize-goals-"))
        (d / ".fablize").mkdir()
        outside = d / "outside.txt"
        outside.write_text("keep", encoding="utf-8")
        (d / ".fablize" / name).symlink_to(outside)
        p = subprocess.run([sys.executable, str(GOALS), "create", "--force", "--brief", "t", "--goal", "a::b"],
                           cwd=d, capture_output=True, text=True)
        check(f"planted link {name} is refused", p.returncode != 0 and "is a link" in p.stderr, p.stdout + p.stderr)
        check(f"planted link {name} leaves the outside file alone", outside.read_text(encoding="utf-8") == "keep",
              outside.read_text(encoding="utf-8"))

    d = Path(tempfile.mkdtemp(prefix="fablize-goals-"))
    (d / "outside").mkdir()
    (d / ".fablize").symlink_to(d / "outside")
    p = subprocess.run([sys.executable, str(GOALS), "create", "--force", "--brief", "t", "--goal", "a::b"],
                       cwd=d, capture_output=True, text=True)
    check("planted link .fablize is refused", p.returncode != 0 and "is a link" in p.stderr, p.stdout + p.stderr)
    check("planted link .fablize leaves the outside folder alone", not any((d / "outside").iterdir()),
          str(list((d / "outside").iterdir())))

    d = Path(tempfile.mkdtemp(prefix="fablize-goals-"))
    (d / "original" / ".fablize").mkdir(parents=True)
    (d / "copy").mkdir()
    (d / "copy" / ".fablize").symlink_to(d / "original" / ".fablize")
    p = subprocess.run([sys.executable, str(GOALS), "create", "--brief", "t", "--goal", "a::b"],
                       cwd=d / "copy", capture_output=True, text=True)
    check("a copy can share the original's .fablize", p.returncode == 0 and (d / "original/.fablize/goals.json").is_file(),
          p.stdout + p.stderr)

    for f in failures:
        print("FAIL", f)
    print("test_goals:", "PASS" if not failures else f"{len(failures)} FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
