#!/usr/bin/env python3
"""Claude Code PreToolUse hook: inside Herdr, block in-process `Agent` subagents.

Claude Code's built-in `Agent` tool runs subagents inside the Claude process, so
they never become `hc` terminals and neither `herdr-agent-tab` nor
`herdr-auto-tab-watcher` can show them. Inside Herdr, deny the call and tell
Claude to launch the worker visibly with `herdr-agent-tab` instead.

Inside Herdr  := herdr_tabs.env_inside_herdr() ($HC_TERMINAL_SOCKET, or $HERDR_ENV=1).
Allowed types := herdr_tabs.DEFAULT_GUARD_ALLOW (read-only helpers such as Explore,
                 Plan, web-fetch); override with
                 HERDR_AGENT_GUARD_ALLOW="Explore,Plan" (csv, replaces the default;
                 set it to "none" to block every type).
Escape hatch  := HERDR_ALLOW_INPROCESS_AGENTS=1 lets every Agent call through.
"""
from __future__ import annotations

import json
import os
import sys


def _load_policy():
    """(inside_herdr_fn, default_allow) from the shared module, else a minimal
    built-in fallback so a missing module never breaks Claude Code."""
    for d in (os.environ.get("HERDR_TABS_LIB", ""), os.path.expanduser("~/.local/share/herdr-auto-tabs")):
        if d and os.path.isfile(os.path.join(d, "herdr_tabs.py")):
            sys.path.insert(0, d)
            try:
                import herdr_tabs

                return herdr_tabs.env_inside_herdr, herdr_tabs.DEFAULT_GUARD_ALLOW
            except Exception:
                break
    return (lambda: bool(os.environ.get("HC_TERMINAL_SOCKET")) or os.environ.get("HERDR_ENV") == "1"), (
        "Explore", "Plan", "claude-code-guide", "statusline-setup", "web-fetch",
    )


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return  # never break Claude on malformed input

    if payload.get("tool_name") != "Agent" or os.environ.get("HERDR_ALLOW_INPROCESS_AGENTS") == "1":
        return
    inside_herdr, default_allow = _load_policy()
    if not inside_herdr():
        return

    raw = os.environ.get("HERDR_AGENT_GUARD_ALLOW")
    allow = {a.strip().lower() for a in (raw.split(",") if raw is not None else default_allow) if a.strip()}
    tool_input = payload.get("tool_input") or {}
    subagent_type = str(tool_input.get("subagent_type") or "general-purpose")
    if subagent_type.lower() in allow:
        return

    role = (tool_input.get("description") or subagent_type).strip()
    reason = (
        "Inside Herdr, in-process Agent subagents are invisible to the user. "
        "Launch this worker visibly instead via Bash:\n"
        f'  herdr-agent-tab --group agents --pane-name "{role}" --worker-name <slug> '
        '--cwd "$PWD" -- claude -p "<self-contained task brief>"\n'
        "(use a git worktree path for --cwd when the worker edits files). Then "
        "`hc wait <slug>` and `hc read <slug>` to collect its output. "
        "Read-only helper types (" + ", ".join(sorted(allow)) + ") may still use the Agent tool. "
        "The user can set HERDR_ALLOW_INPROCESS_AGENTS=1 to disable this guard."
    )
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }))


if __name__ == "__main__":
    main()
