#!/usr/bin/env python3
"""fablize goal engine — a self-contained, stdlib-only multi-story loop with a verification gate.

Design (behavior only):
  - Decompose a task into sequential stories, persisted to a ledger (.fablize/) — survives session death.
  - A story can be checkpointed only after `next` activates it.
  - A `complete` checkpoint requires non-empty evidence.
  - The final story cannot complete without a verify command + result (the verification gate).
  - A plan with a failed or blocked story never prints "complete"; reopen the story with `next --id`.

Usage:
  goals.py create --brief "..." --goal "title::objective" [--goal ...]
  goals.py next                       # activate the next story + print a handoff
  goals.py next --id G002             # reopen a failed or blocked story
  goals.py checkpoint --id G001 --status complete|failed|blocked --evidence "..."
                      [--verify-cmd "<command run>" --verify-evidence "<result>"]   # required on the final story
  goals.py status
State directory: ./.fablize/ (run from the repo root)
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

DIR = Path(".fablize")
GOALS = DIR / "goals.json"
LEDGER = DIR / "ledger.jsonl"


def now():
    return datetime.now(timezone.utc).isoformat()


def log(event, **kw):
    DIR.mkdir(exist_ok=True)
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": now(), "event": event, **kw}, ensure_ascii=False) + "\n")


def load():
    if not GOALS.exists():
        sys.exit("fablize: no plan — run `create` from the repo root first.")
    return json.loads(GOALS.read_text(encoding="utf-8"))


def save(plan):
    DIR.mkdir(exist_ok=True)
    GOALS.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")


def closing_line(plan):
    """What to print when nothing is left to do. A failed or blocked story is not "complete"."""
    left = [g for g in plan["goals"] if g["status"] in ("failed", "blocked")]
    if not left:
        return "fablize: all stories complete ✓"
    names = ", ".join(f"{g['id']} {g['status']}" for g in left)
    return (f"fablize: NOT complete — {len(left)} of {len(plan['goals'])} stories did not finish ({names}). "
            f"Report them as unfinished, or reopen one with `next --id {left[0]['id']}`.")


def cmd_create(a):
    if GOALS.exists() and not a.force:
        sys.exit("fablize: a plan already exists. Check it with `status`, or replace it with --force.")
    goals = []
    for i, g in enumerate(a.goal, 1):
        if "::" not in g:
            sys.exit(f"fablize: --goal format is 'title::objective' — invalid: {g}")
        title, obj = g.split("::", 1)
        goals.append({"id": f"G{i:03d}", "title": title.strip(), "objective": obj.strip(),
                      "status": "pending", "evidence": None})
    if not goals:
        sys.exit("fablize: at least one --goal is required.")
    save({"brief": a.brief, "created": now(), "goals": goals})
    log("plan_created", brief=a.brief, count=len(goals))
    print(f"fablize: plan created — {len(goals)} stories")
    for g in goals:
        print(f"  {g['id']} {g['title']}: {g['objective']}")


def cmd_next(a):
    plan = load()
    active = [g for g in plan["goals"] if g["status"] == "in_progress"]
    if a.id and not (active and active[0]["id"] == a.id):
        g = next((x for x in plan["goals"] if x["id"] == a.id), None)
        if not g:
            sys.exit(f"fablize: {a.id} not found.")
        if active:
            sys.exit(f"fablize: {active[0]['id']} is still in progress — checkpoint it before reopening {a.id}.")
        if g["status"] not in ("failed", "blocked"):
            sys.exit(f"fablize: {a.id} is {g['status']} — only a failed or blocked story can be reopened.")
        g["status"] = "in_progress"
        save(plan); log("story_reopened", id=g["id"], title=g["title"])
    elif active:
        g = active[0]
    else:
        pending = [g for g in plan["goals"] if g["status"] == "pending"]
        if not pending:
            print(closing_line(plan)); return
        g = pending[0]
        g["status"] = "in_progress"
        save(plan); log("story_started", id=g["id"], title=g["title"])
    is_final = g["id"] == plan["goals"][-1]["id"]
    print(f"=== fablize handoff — {g['id']} {g['title']}")
    print(f"Objective: {g['objective']}")
    print("Rule: work this story only. Produce evidence as you go.")
    if is_final:
        print("★ Final story — the complete checkpoint requires --verify-cmd and --verify-evidence (verification gate).")
    print(f"On completion: goals.py checkpoint --id {g['id']} --status complete --evidence \"<evidence>\""
          + (" --verify-cmd \"<command>\" --verify-evidence \"<result>\"" if is_final else ""))


def cmd_checkpoint(a):
    plan = load()
    g = next((x for x in plan["goals"] if x["id"] == a.id), None)
    if not g:
        sys.exit(f"fablize: {a.id} not found.")
    if g["status"] != "in_progress":
        how = f"next --id {a.id}" if g["status"] in ("failed", "blocked") else "next"
        sys.exit(f"fablize: {a.id} is not active ({g['status']}) — activate it with `{how}` first.")
    if a.status == "complete":
        if not (a.evidence and a.evidence.strip()):
            sys.exit("fablize: a complete checkpoint requires non-empty --evidence.")
        if g["id"] == plan["goals"][-1]["id"]:
            if not (a.verify_cmd and a.verify_cmd.strip() and a.verify_evidence and a.verify_evidence.strip()):
                sys.exit("fablize: the final story cannot complete without --verify-cmd and --verify-evidence (verification gate).")
    g["status"] = a.status
    g["evidence"] = a.evidence
    save(plan)
    log("checkpoint", id=g["id"], status=a.status, evidence=a.evidence,
        verify_cmd=a.verify_cmd, verify_evidence=a.verify_evidence)
    print(f"fablize: {g['id']} → {a.status}")
    remaining = [x for x in plan["goals"] if x["status"] in ("pending", "in_progress")]
    print(closing_line(plan) if not remaining else f"fablize: {len(remaining)} stories left — continue with `next`.")


def cmd_status(a):
    plan = load()
    done = sum(1 for g in plan["goals"] if g["status"] == "complete")
    print(f"fablize: {done}/{len(plan['goals'])} complete — {plan['brief']}")
    mark = {"complete": "✓", "in_progress": "▶", "pending": "·", "failed": "✗", "blocked": "■"}
    for g in plan["goals"]:
        print(f"  {mark.get(g['status'],'?')} {g['id']} [{g['status']}] {g['title']}")


def main():
    p = argparse.ArgumentParser(prog="goals.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create"); c.add_argument("--brief", required=True)
    c.add_argument("--goal", action="append", default=[]); c.add_argument("--force", action="store_true")
    n = sub.add_parser("next"); n.add_argument("--id", default="")
    k = sub.add_parser("checkpoint"); k.add_argument("--id", required=True)
    k.add_argument("--status", required=True, choices=["complete", "failed", "blocked"])
    k.add_argument("--evidence", default=""); k.add_argument("--verify-cmd", dest="verify_cmd", default="")
    k.add_argument("--verify-evidence", dest="verify_evidence", default="")
    sub.add_parser("status")
    a = p.parse_args()
    for f in (DIR, GOALS, LEDGER):  # a repository can ship these as links to places outside it
        # Linking to another checkout's .fablize folder is fine: that is how copies share one plan.
        if f.is_symlink() and not (f == DIR and f.resolve().name == DIR.name):
            sys.exit(f"fablize: {f} is a link to somewhere else — delete the link first; plans are never written through it.")
    {"create": cmd_create, "next": cmd_next, "checkpoint": cmd_checkpoint, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    main()
