#!/usr/bin/env bash
# fablize UserPromptSubmit router — when a task signal is detected, inject the relevant pack discipline as context.
# Routing: smallest matching pack only / overlap only when genuinely multi-category / mimic observable behavior only.
# Only verified packs are auto-routed.
# stdin: JSON {"prompt": "..."}. stdout: extra context (only when a signal matches). Always exits 0.
set -uo pipefail

# Plugin root: prefer the runtime-injected var, else fall back to this script's location.
ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
PACKS="$ROOT/packs"

prompt="$(python3 -I -X utf8 -c 'import sys,json
try: print(json.load(sys.stdin).get("prompt",""))
except Exception: pass' 2>/dev/null || true)"
[ -z "${prompt:-}" ] && exit 0
low="$(printf '%s' "$prompt" | tr '[:upper:]' '[:lower:]')"

emit=""
add() { emit="${emit:+$emit
}$1"; }

# Debugging / root-cause → investigation-protocol (English + Korean signals)
case "$low" in
  *debug*|*bug*|*error*|*traceback*|*"stack trace"*|*crash*|*failing*|*"not working"*|\
  *버그*|*에러*|*오류*|*디버그*|*고쳐*|*"안 돼"*|*안돼*|*트레이스백*|*실패*|*죽*)
    add "[fablize:investigation] Debugging/root-cause signal — follow $PACKS/investigation-protocol.txt: reproduce first, form 3+ competing hypotheses, gather evidence per hypothesis, trace the full causal chain, verify before/after, and report the hypotheses you rejected." ;;
esac
# Render/executable artifacts → verification-grounding (English + Korean signals)
case "$low" in
  *html*|*svg*|*game*|*canvas*|*chart*|*render*|*website*|*webpage*|\
  *화면*|*렌더*|*차트*|*슬라이드*|*웹페이지*|*미리보기*)
    add "[fablize:grounding] Render/executable artifact signal — follow $PACKS/verification-grounding-pack.txt grounding loop: run it in the real renderer, observe the actual output, fix what the observation reveals, then re-run. A static check is not observation." ;;
esac

[ -n "$emit" ] && printf '%s\n' "$emit"
exit 0
