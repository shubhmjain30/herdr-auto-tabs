# herdr-auto-tabs

Universal, harness-agnostic **automatic visible Herdr tabs + dynamic equal-split panes** for **OpenCode**, **Claude Code**, **Antigravity (`agy`)**, **Codex**, and **Pi**—plus automatic **Cmd/Ctrl+Click -> VS Code** routing across isolated Git worktrees.

---

## Why This Exists

When AI coding harnesses launch background models, they typically run either:
1. **Hidden `hc run --bg` terminals** with no pane in your Herdr window, or
2. **In-process subagents** hidden inside the parent CLI's process.

`herdr-auto-tabs` solves both cleanly on macOS and Linux (the watcher auto-starts only on macOS; see below):

| Component | What It Does |
| :--- | :--- |
| **`herdr-agent-tab`** (`~/.local/bin/`) | Universal CLI launcher that spawns any background AI model into a clean named Herdr tab (**zero ghost `zsh` shell**), dynamically splits 1/2/3/4+ panes equally, names each pane, keeps focus on your coordinator tab, and leaves completed tabs open. |
| **`herdr-auto-tab-watcher`** (`~/.local/bin/` + macOS LaunchAgent) | Catch-all background daemon driven by `hc events` (with a periodic resync). If **any** harness launches a hidden AI child terminal (`opencode`, `claude`, `agy`, `codex`, `pi`, `gemini`, `aider`) via raw `hc run --bg`, the watcher automatically promotes it into a clean, dynamically split Herdr tab. |
| **Harness Rule Snippet** (`rules/harness-rule.md`) | Concise marker-delimited rule injected into `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md`, `~/.config/opencode/AGENTS.md`, and/or `~/.codex/AGENTS.md` instructing each harness to use `herdr-agent-tab` (not its in-process subagent tool) when running inside Herdr (detected with `herdr-agent-tab --check`). |
| **Shared library** (`lib/herdr_tabs.py` → `~/.local/share/herdr-auto-tabs/`) | Single source of truth for Herdr detection, layout policy, launching/placing workers, focus handling and tab cleanup. Used by every tool here and by [dev-forge](https://github.com/shubhmjain30/dev-forge). |
| **Claude Code Agent Guard** (`hooks/claude-herdr-agent-guard.py`) | `PreToolUse` hook registered in `~/.claude/settings.json`. Inside Herdr it denies Claude Code's in-process `Agent` tool (whose subagents can never become visible panes) and tells Claude to use `herdr-agent-tab` instead. Read-only helpers (`Explore`, `Plan`, `claude-code-guide`, `statusline-setup`, `web-fetch`) stay allowed. `HERDR_AGENT_GUARD_ALLOW=<csv>` replaces that list (`none` blocks all); `HERDR_ALLOW_INPROCESS_AGENTS=1` disables the guard. |
| **Antigravity Subagent Guard** (`hooks/agy-herdr-agent-guard.py`) | `PreToolUse` hook registered in `~/.gemini/config/hooks.json`. Inside Herdr it denies Antigravity's in-process `invoke_subagent` tool and points `agy` at `herdr-agent-tab` (or `herdr-stage.py` for `df-*` dev-forge workers). Read-only `research` stays allowed. Respects the same `HERDR_AGENT_GUARD_ALLOW` and `HERDR_ALLOW_INPROCESS_AGENTS=1` overrides. |
| **`vscode-links` Herdr Mod** (`mods/vscode-links/`) | Cmd/Ctrl+Click any file path or `file:///` link in any pane to open it at the exact `:line` in VS Code (automatically opening a **new VS Code window** if the file is in a different Git worktree/workspace). |

---

## Dynamic Equal-Split Layout

Every worker added to the same `--group` tab splits automatically:

- **1 worker:** `100%` (zero placeholder `zsh` terminal)
- **2 workers:** `50% | 50%`
- **3 workers:** `50% left | 25% top-right + 25% bottom-right`
- **4 workers:** Equal `2×2` grid (`25%` each)
- **5+ workers:** Balanced binary splits: each new worker halves one of the largest panes (5–8 workers → `2×4`, 9–16 → `4×4`, alternating `right` / `down` per level)

Panes are ordered by creation (hc terminal address), not by the order `herdr-app ls` lists them, so the layout stays correct no matter which tool added each pane.

Focus stays on your coordinator tab by default (pass `--focus` to switch), and completed tabs stay open so you can inspect outputs afterward.

---

## Prerequisites

- **Herdr (`hc` + `herdr-app`)**
- **Python 3.9+** (stdlib only — zero pip dependencies; the installer pins the LaunchAgent to an absolute interpreter path because launchd's `PATH` would otherwise resolve macOS's system Python)
- Any CLI coding harness (`opencode`, `claude`, `agy`, `codex`, `pi`)
- Optional: **VS Code (`code` CLI)** for `vscode-links`

---

## Quickstart (Personal MacBook)

```bash
git clone https://github.com/shubhmjain30/herdr-auto-tabs.git
cd herdr-auto-tabs
./install.sh
```

The CLIs install to `~/.local/bin`. If that directory is not on your `PATH` (the installer warns at the end), add it and reload your shell:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

Then open a **new** Herdr tab (so it picks up the new `PATH`) and verify:

```bash
herdr-agent-tab --check   # exits 0 and prints {"inside_herdr": true, ...}
```

### Non-Interactive / Custom Flags

```bash
./install.sh --non-interactive \
  --harnesses antigravity,claude,opencode,codex \
  --tab-group agents \
  --enable-watcher true \
  --install-vscode-links true
```

Use `--dry-run` to preview what will be installed without touching your system.

---

## Usage Examples

### From Any Harness or Terminal

```bash
# OpenCode worker in a "review" tab
herdr-agent-tab --group review --pane-name "OpenCode Review" --cwd "$PWD" -- \
  opencode -p "Audit src/auth.ts for security issues"

# Claude Code worker added to the SAME "review" tab (auto 50/50 split!)
herdr-agent-tab --group review --pane-name "Claude QA" --cwd "$PWD" -- \
  claude "Write edge-case tests for src/auth.ts"

# Antigravity worker using an hc template (auto 3-pane split!)
herdr-agent-tab --group review --pane-name "Ponytail" --cwd "$PWD" \
  --template ponytail-reviewer --task "Review git diff"

# Codex worker (auto equal 2x2 grid!)
herdr-agent-tab --group review --pane-name "Codex Fix" --cwd "$PWD" -- \
  codex --no-daemon "Fix failing unit tests"
```

### Catch-All Automatic Promotion (Watcher Daemon)
If the watcher is running (on macOS the installer starts it as a LaunchAgent with `--enable-watcher true`; on Linux start it yourself, e.g. from a systemd user service, with `herdr-auto-tab-watcher --group agents`), even plain `hc run --bg` commands get visible tabs automatically (about 1s after start; unmanaged agents get a 2-second grace period in case their harness places them itself). Workers launched via `herdr-agent-tab` carry the `herdr-auto-tabs.managed=1` label and are never touched by the watcher:

```bash
hc run --bg --name qa-worker --cwd "$PWD" claude "Write unit tests"
```

Short-lived non-AI shell jobs (`pytest`, `ruff`, `cargo build`, `zsh`) are **ignored** by the watcher and stay hidden as normal.

---

## Why Claude Code and Antigravity Need Agent Guards

Both Claude Code's `Agent` tool and Antigravity's `invoke_subagent` tool run subagents **inside the parent CLI process**. They never become `hc` terminals, so neither `herdr-agent-tab` nor the watcher can show them. The rule snippet asks each harness to use `herdr-agent-tab` instead, and the `PreToolUse` guards enforce it. Note that Herdr does **not** export `$HERDR_ENV`; detection relies on `$HC_TERMINAL_SOCKET` via `herdr-agent-tab --check`.

---

## Detection & Use From Other Tools

```bash
herdr-agent-tab --check   # exit 0 + JSON {"inside_herdr": true, "window": true, "visible_tabs": true, "api_version": 1}
```

Use this as the one gate for "show workers in Herdr". It fails (or the command is missing) outside Herdr, so callers fall back to their normal subagent path.

Python tools can import the shared library directly (stdlib only, Python 3.9+):

```python
import os, sys
sys.path.insert(0, os.environ.get("HERDR_TABS_LIB") or os.path.expanduser("~/.local/share/herdr-auto-tabs"))
import herdr_tabs  # check herdr_tabs.API_VERSION before use
```

`API_VERSION` is bumped on breaking changes to the public functions. dev-forge's `herdr-stage.py` is a thin wrapper built this way.

### Development

```bash
python3 -m unittest discover -s tests              # pure-logic unit tests
HERDR_TABS_LIB=$PWD/lib bin/herdr-agent-tab --check  # run tools against the working copy
```

---

## Managing the Watcher (macOS)

On Linux the installer does not start the watcher; run `herdr-auto-tab-watcher --group agents` yourself (for example as a systemd user service). The commands below are macOS-only.

```bash
# Check status
launchctl list | grep com.herdr.auto-tab-watcher

# View logs (promotions in .log, errors in .err)
tail -f ~/Library/Logs/herdr-auto-tab-watcher.log ~/Library/Logs/herdr-auto-tab-watcher.err

# Run a single manual reconcile pass
herdr-auto-tab-watcher --once --group agents
```

---

## Uninstall

```bash
./uninstall.sh
```

Cleanly unloads the LaunchAgent, removes `~/.local/bin/herdr-agent-tab` and `~/.local/bin/herdr-auto-tab-watcher`, removes the shared library (`~/.local/share/herdr-auto-tabs/`), removes both the Claude Code and Antigravity guard hooks and their config entries, and strips only the `<!-- herdr-auto-tabs-start -->` rule blocks from your harness memory files.
