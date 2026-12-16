"""Unit tests for hooks/agy-herdr-agent-guard.py and hooks/agy_hooks.py."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GUARD = str(REPO_ROOT / "hooks" / "agy-herdr-agent-guard.py")
HOOKS_CLI = str(REPO_ROOT / "hooks" / "agy_hooks.py")
LIB_DIR = str(REPO_ROOT / "lib")


def _run_guard(payload: dict | str, env_overrides: dict[str, str] | None = None) -> dict:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HERDR_TABS_LIB": LIB_DIR,
    }
    if env_overrides:
        env.update(env_overrides)
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    res = subprocess.run(
        [sys.executable, GUARD],
        input=raw,
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return json.loads(res.stdout)


class AgyAgentGuardTests(unittest.TestCase):
    def test_outside_herdr_allows_all(self):
        out = _run_guard(
            {"toolCall": {"name": "invoke_subagent", "args": {"TypeName": "df-architect-reviewer", "Role": "Arch"}}},
            env_overrides={},
        )
        self.assertEqual(out["decision"], "allow")

    def test_inside_herdr_blocks_dev_forge_with_stage_hint(self):
        out = _run_guard(
            {"toolCall": {"name": "invoke_subagent", "args": {"TypeName": "df-architect-reviewer", "Role": "Arch R1"}}},
            env_overrides={"HC_TERMINAL_SOCKET": "/tmp/herdr.sock"},
        )
        self.assertEqual(out["decision"], "deny")
        self.assertIn("herdr-stage.py", out["reason"])
        self.assertIn("--template architect-reviewer", out["reason"])
        self.assertIn("herdr-agent-tab", out["reason"])
        self.assertIn("--agent df-architect-reviewer", out["reason"])

    def test_inside_herdr_blocks_self_without_agent_flag(self):
        out = _run_guard(
            {"toolCall": {"name": "invoke_subagent", "args": {"TypeName": "self", "Role": "Worker"}}},
            env_overrides={"HC_TERMINAL_SOCKET": "/tmp/herdr.sock"},
        )
        self.assertEqual(out["decision"], "deny")
        self.assertNotIn("--agent self", out["reason"])
        self.assertIn("herdr-agent-tab", out["reason"])

    def test_inside_herdr_allows_research_by_default(self):
        out = _run_guard(
            {"toolCall": {"name": "invoke_subagent", "args": {"TypeName": "research", "Role": "Explorer"}}},
            env_overrides={"HC_TERMINAL_SOCKET": "/tmp/herdr.sock"},
        )
        self.assertEqual(out["decision"], "allow")

    def test_allow_override_none_blocks_research(self):
        out = _run_guard(
            {"toolCall": {"name": "invoke_subagent", "args": {"TypeName": "research", "Role": "Explorer"}}},
            env_overrides={"HC_TERMINAL_SOCKET": "/tmp/herdr.sock", "HERDR_AGENT_GUARD_ALLOW": "none"},
        )
        self.assertEqual(out["decision"], "deny")

    def test_escape_hatch_allows_everything(self):
        out = _run_guard(
            {"toolCall": {"name": "invoke_subagent", "args": {"TypeName": "df-implementor", "Role": "Impl"}}},
            env_overrides={"HC_TERMINAL_SOCKET": "/tmp/herdr.sock", "HERDR_ALLOW_INPROCESS_AGENTS": "1"},
        )
        self.assertEqual(out["decision"], "allow")

    def test_unrelated_tool_allowed(self):
        out = _run_guard(
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "ls"}}},
            env_overrides={"HC_TERMINAL_SOCKET": "/tmp/herdr.sock"},
        )
        self.assertEqual(out["decision"], "allow")

    def test_malformed_json_fails_open(self):
        out = _run_guard("{not-json", env_overrides={"HC_TERMINAL_SOCKET": "/tmp/herdr.sock"})
        self.assertEqual(out["decision"], "allow")


class AgyHooksJsonTests(unittest.TestCase):
    def test_add_idempotent_and_remove_preserves_other_hooks(self):
        with tempfile.TemporaryDirectory() as tmp:
            hooks_file = Path(tmp) / "hooks.json"
            existing = {"herdr": {"PreInvocation": [{"command": "foo"}]}, "write-permission-gate": {"PreToolUse": []}}
            hooks_file.write_text(json.dumps(existing), encoding="utf-8")

            subprocess.run([sys.executable, HOOKS_CLI, "add", str(hooks_file), "/opt/guard.py"], check=True)
            subprocess.run([sys.executable, HOOKS_CLI, "add", str(hooks_file), "/opt/guard.py"], check=True)
            data = json.loads(hooks_file.read_text(encoding="utf-8"))
            self.assertIn("herdr", data)
            self.assertIn("write-permission-gate", data)
            self.assertEqual(data["herdr-agent-guard"]["PreToolUse"][0]["matcher"], "invoke_subagent")
            self.assertEqual(data["herdr-agent-guard"]["PreToolUse"][0]["hooks"][0]["command"], "python3 '/opt/guard.py'")

            subprocess.run([sys.executable, HOOKS_CLI, "remove", str(hooks_file)], check=True)
            data_after = json.loads(hooks_file.read_text(encoding="utf-8"))
            self.assertNotIn("herdr-agent-guard", data_after)
            self.assertEqual(data_after["herdr"], existing["herdr"])
            self.assertEqual(data_after["write-permission-gate"], existing["write-permission-gate"])


if __name__ == "__main__":
    unittest.main()
