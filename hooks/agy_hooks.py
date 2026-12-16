#!/usr/bin/env python3
"""Add/remove the herdr-agent-guard PreToolUse entry in Antigravity hooks.json.

  agy_hooks.py add <hooks.json> <hook_path>   (idempotent)
  agy_hooks.py remove <hooks.json>
Only touches the `herdr-agent-guard` top-level key; all other hooks are preserved.
"""
from __future__ import annotations

import json
import pathlib
import sys

HOOK_KEY = "herdr-agent-guard"


def main() -> None:
    action, path = sys.argv[1], pathlib.Path(sys.argv[2])
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if action == "add":
        hook_path = sys.argv[3]
        data[HOOK_KEY] = {
            "PreToolUse": [
                {
                    "matcher": "invoke_subagent",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"python3 '{hook_path}'",
                            "timeout": 10,
                        }
                    ],
                }
            ]
        }
    elif action == "remove":
        data.pop(HOOK_KEY, None)
    else:
        sys.exit(f"unknown action: {action}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
