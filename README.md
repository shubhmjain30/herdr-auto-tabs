# herdr-auto-tabs

Universal, harness-agnostic **automatic visible Herdr tabs + dynamic equal-split panes** for **OpenCode**, **Claude Code**, **Antigravity (`agy`)**, **Codex**, and **Pi**—plus automatic **Cmd/Ctrl+Click -> VS Code** routing across isolated Git worktrees.

---

## Why This Exists

When AI coding harnesses launch background models, they typically run either:
1. **Hidden `hc run --bg` terminals** with no pane in your Herdr window, or
2. **In-process subagents** hidden inside the parent CLI's process.

`herdr-auto-tabs` solves both cleanly on macOS/Linux:

| Component | What It Does |
| :--- | :--- |
| **`herdr-agent-tab`** (`~/.local/bin/`) | Universal CLI launcher that spawns any background AI model into a clean named Herdr tab (**zero ghost `zsh` shell**), dynamically splits 1/2/3/4+ panes equally, names each pane, keeps focus on your coordinator tab, and leaves completed tabs open. |
| **`herdr-auto-tab-watcher`** (`~/.local/bin/` + macOS LaunchAgent) | Catch-all background daemon watching `hc ls --json`. If **any** harness launches a hidden AI child terminal (`opencode`, `claude`, `agy`, `codex`, `pi`, `gemini`, `aider`) via raw `hc run --bg`, the watcher automatically promotes it into a clean, dynamically split Herdr tab. |
| **Harness Rule Snippet** (`rules/harness-rule.md`) | Concise marker-delimited rule injected into `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md`, `~/.config/opencode/AGENTS.md`, and/or `~/.codex/AGENTS.md` instructing each harness to use `herdr-agent-tab` when running inside Herdr (`$HERDR_ENV=1`). |
| **`vscode-links` Herdr Mod** (`mods/vscode-links/`) | Cmd/Ctrl+Click any file path or `file:///` link in any pane to open it at the exact `:line` in VS Code (automatically opening a **new VS Code window** if the file is in a different Git worktree/workspace). |

---

## Dynamic Equal-Split Layout

Every worker added to the same `--group` tab splits automatically:

- **1 worker:** `100%` (zero placeholder `zsh` terminal)
- **2 workers:** `50% | 50%`
- **3 workers:** `50% left | 25% top-right + 25% bottom-right`
- **4 workers:** Equal `2×2` grid (`25%` each)
- **5+ workers:** Round-robin balanced splits alternating `right` / `down`

Focus stays on your coordinator tab by default (pass `--focus` to switch), and completed tabs stay open so you can inspect outputs afterward.

---

## Prerequisites

- **Herdr (`hc` + `herdr-app`)**
- **Python 3.10+** (stdlib only — zero pip dependencies)
- Any CLI coding harness (`opencode`, `claude`, `agy`, `codex`, `pi`)
- Optional: **VS Code (`code` CLI)** for `vscode-links`

---

## Quickstart (Personal MacBook)

```bash
git clone <your-repo-url> herdr-auto-tabs
cd herdr-auto-tabs
./install.sh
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
If the macOS LaunchAgent is enabled (`--enable-watcher true`), even plain `hc run --bg` commands get visible tabs automatically after a 2-second grace period:

```bash
hc run --bg --name qa-worker --cwd "$PWD" claude "Write unit tests"
```

Short-lived non-AI shell jobs (`pytest`, `ruff`, `cargo build`, `zsh`) are **ignored** by the watcher and stay hidden as normal.

---

## Managing the Watcher (macOS)

```bash
# Check status
launchctl list | grep com.herdr.auto-tab-watcher

# View logs
tail -f ~/Library/Logs/herdr-auto-tab-watcher.err

# Run a single manual scan pass
herdr-auto-tab-watcher --once --group agents
```

---

## Uninstall

```bash
./uninstall.sh
```

Cleanly unloads the LaunchAgent, removes `~/.local/bin/herdr-agent-tab` and `~/.local/bin/herdr-auto-tab-watcher`, and strips only the `<!-- herdr-auto-tabs-start -->` rule blocks from your harness memory files.
