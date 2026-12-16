#!/usr/bin/env python3
"""Antigravity PreToolUse hook: inside Herdr, block in-process `invoke_subagent`.

Antigravity's built-in `invoke_subagent` tool runs subagents inside the parent
`agy` process, so they never become `hc` terminals and neither `herdr-agent-tab`
nor `herdr-auto-tab-watcher` can show them. Inside Herdr, deny the call and tell
Antigravity to launch the worker visibly via `herdr-agent-tab` (or dev-forge's
`herdr-stage.py`) instead.

Inside Herdr  := herdr_tabs.env_inside_herdr() ($HC_TERMINAL_SOCKET, or $HERDR_ENV=1).
Allowed types := herdr_tabs.DEFAULT_AGY_GUARD_ALLOW (read-only `research`);
                 override with HERDR_AGENT_GUARD_ALLOW="research" (csv, replaces
                 the default; set it to "none" to block every type).
Escape hatch  := HERDR_ALLOW_INPROCESS_AGENTS=1 lets every invoke_subagent through.
"""
from __future__ import annotations

import json
import os
import sys


def _load_policy():
    """(inside_herdr_fn, default_allow) from the shared module, else a minimal
    built-in fallback so a missing module never breaks Antigravity."""
    for d in (os.environ.get("HERDR_TABS_LIB", ""), os.path.expanduser("~/.local/share/herdr-auto-tabs")):
        if d and os.path.isfile(os.path.join(d, "herdr_tabs.py")):
            sys.path.insert(0, d)
            try:
                import herdr_tabs

                return herdr_tabs.env_inside_herdr, getattr(
                    herdr_tabs, "DEFAULT_AGY_GUARD_ALLOW", ("research",)
                )
            except Exception:
                break
    return (
        lambda: bool(os.environ.get("HC_TERMINAL_SOCKET")) or os.environ.get("HERDR_ENV") == "1"
    ), ("research",)


def _allow() -> None:
    print(json.dumps({"decision": "allow"}))


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        _allow()
        return

    tool = (payload.get("toolCall") or {}) if isinstance(payload, dict) else {}
    if tool.get("name") != "invoke_subagent" or os.environ.get("HERDR_ALLOW_INPROCESS_AGENTS") == "1":
        _allow()
        return

    inside_herdr, default_allow = _load_policy()
    if not inside_herdr():
        _allow()
        return

    raw = os.environ.get("HERDR_AGENT_GUARD_ALLOW")
    allow = {a.strip().lower() for a in (raw.split(",") if raw is not None else default_allow) if a.strip()}
    args = tool.get("args") or {}
    type_name = str(args.get("TypeName") or args.get("typeName") or "self").strip()
    if type_name.lower() in allow:
        _allow()
        return

    role = str(args.get("Role") or args.get("role") or type_name).strip()
    agent_flag = f"--agent {type_name} " if type_name and type_name.lower() != "self" else ""
    if type_name.lower().startswith("df-"):
        tpl = type_name[3:]
        launch_prefix = (
            f"For dev-forge stages, use `python3 ~/.gemini/config/plugins/dev-forge/scripts/herdr-stage.py "
            f'open-tab --tab-name "<stage-tab>" --pane-name "{role}" --worker-name <slug> '
            f'--cwd "$PWD" --template {tpl} --task "<brief>"` (or `add-pane` for parallel workers).\n'
            "Otherwise, launch this worker visibly via run_command:\n"
        )
    else:
        launch_prefix = "Launch this worker visibly via run_command:\n"
    reason = (
        "Inside Herdr, in-process invoke_subagent workers are invisible to the user. "
        + launch_prefix
        + f'  herdr-agent-tab --group agents --pane-name "{role}" --worker-name <slug> '
        f'--cwd "$PWD" -- agy {agent_flag}"<self-contained task brief>"\n'
        "(use a git worktree path for --cwd when the worker edits files). Then chain "
        "`hc wait <slug> --timeout 300` and `hc read <slug>` to collect its output. "
        + (
            "Read-only helper types (" + ", ".join(sorted(allow)) + ") may still use invoke_subagent. "
            if allow
            else ""
        )
        + "The user can set HERDR_ALLOW_INPROCESS_AGENTS=1 to disable this guard."
    )
    print(json.dumps({"decision": "deny", "reason": reason}))


if __name__ == "__main__":
    main()
