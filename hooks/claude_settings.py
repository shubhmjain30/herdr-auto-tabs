#!/usr/bin/env python3
"""Add/remove the herdr Agent guard PreToolUse entry in Claude Code settings.json.

  claude_settings.py add <settings.json> <hook_path>   (idempotent)
  claude_settings.py remove <settings.json>
Only touches entries whose command mentions `claude-herdr-agent-guard`.
"""
from __future__ import annotations

import json
import pathlib
import sys

MARK = "claude-herdr-agent-guard"


def _is_ours(group: dict) -> bool:
    return any(MARK in h.get("command", "") for h in group.get("hooks", []))


def main() -> None:
    action, path = sys.argv[1], pathlib.Path(sys.argv[2])
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    hooks = data.setdefault("hooks", {})
    pre = [g for g in hooks.get("PreToolUse", []) if not _is_ours(g)]
    if action == "add":
        hook_path = sys.argv[3]
        pre.append({
            "matcher": "Agent",
            "hooks": [{"type": "command", "command": f"python3 '{hook_path}'", "timeout": 10}],
        })
    elif action != "remove":
        sys.exit(f"unknown action: {action}")
    if pre:
        hooks["PreToolUse"] = pre
    else:
        hooks.pop("PreToolUse", None)
    if not hooks:
        data.pop("hooks", None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
