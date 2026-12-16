#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

NON_INTERACTIVE=false
DRY_RUN=false
HARNESSES="auto"            # auto | all | none | comma-separated (antigravity,claude,opencode,codex)
TAB_GROUP="agents"
ENABLE_WATCHER="true"
INSTALL_VSCODE_LINKS="true"
BIN_DIR="$HOME/.local/bin"
PLIST_LABEL="com.herdr.auto-tab-watcher"
PLIST_PATH="$HOME/Library/LaunchAgents/${PLIST_LABEL}.plist"
LIB_DIR="$HOME/.local/share/herdr-auto-tabs"
CLAUDE_HOOK_DIR="$HOME/.claude/hooks"
CLAUDE_HOOK_PATH="$CLAUDE_HOOK_DIR/claude-herdr-agent-guard.py"
CLAUDE_SETTINGS="$HOME/.claude/settings.json"
AGY_HOOK_DIR="$HOME/.gemini/config/hooks"
AGY_HOOK_PATH="$AGY_HOOK_DIR/agy-herdr-agent-guard.py"
AGY_HOOKS_JSON="$HOME/.gemini/config/hooks.json"

# launchd runs with a minimal PATH, so `/usr/bin/env python3` can resolve to an
# old system Python. Pin the LaunchAgent to an absolute interpreter (3.9+).
resolve_python() {
  local cand
  for cand in \
    "$(command -v python3 2>/dev/null || true)" \
    /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
    [[ -n "$cand" && -x "$cand" ]] || continue
    if "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
      # Keep the stable path (e.g. /opt/homebrew/...); resolving symlinks would
      # pin a versioned Cellar path that `brew upgrade` deletes.
      echo "$cand"
      return 0
    fi
  done
  return 1
}

usage() {
  cat << 'EOF'
Usage: ./install.sh [OPTIONS]

Installs universal Herdr auto-tabs for any AI coding harness (OpenCode,
Claude Code, Antigravity, Codex, Pi):
  1. ~/.local/bin/herdr-agent-tab         (explicit launcher with dynamic equal splits)
  2. ~/.local/bin/herdr-auto-tab-watcher  (catch-all daemon for hidden `hc run --bg` agents)
     + ~/.local/share/herdr-auto-tabs/herdr_tabs.py (shared library, also used by dev-forge)
  3. Optional macOS LaunchAgent to keep the watcher running automatically
  4. Harness rule snippet in global memory files so harnesses prefer visible Herdr tabs
     (+ PreToolUse guards for Claude Code and Antigravity that block invisible in-process subagents in Herdr)
  5. Optional Herdr `vscode-links` mod (Cmd/Ctrl+Click -> VS Code per worktree/workspace)

Options:
  --non-interactive                Skip prompts; use defaults/flags
  --dry-run                        Show planned actions without changing files
  --harnesses <list>               auto | all | none | csv of antigravity,claude,opencode,codex (default: auto)
  --tab-group <name>               Default tab name for promoted agents (default: agents)
  --enable-watcher <bool>          Install & start macOS LaunchAgent watcher (true|false, default: true)
  --install-vscode-links <bool>    Install Herdr vscode-links mod + main-vscode layout (true|false, default: true)
  -h, --help                       Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --non-interactive) NON_INTERACTIVE=true; shift ;;
    --dry-run) DRY_RUN=true; shift ;;
    --harnesses) HARNESSES="$2"; shift 2 ;;
    --tab-group) TAB_GROUP="$2"; shift 2 ;;
    --enable-watcher) ENABLE_WATCHER="$2"; shift 2 ;;
    --install-vscode-links) INSTALL_VSCODE_LINKS="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

normalize_bool() {
  case "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" in
    true|t|yes|y|1) echo "true" ;;
    false|f|no|n|0) echo "false" ;;
    *) echo "Invalid boolean value: $1 (expected true/false)" >&2; exit 1 ;;
  esac
}

prompt_val() {
  local prompt_text="$1"
  local default_val="$2"
  local reply=""
  read -r -p "${prompt_text} [${default_val}]: " reply || true
  if [[ -z "$reply" ]]; then printf '%s' "$default_val"; else printf '%s' "$reply"; fi
}

detect_harnesses() {
  local found=()
  (command -v agy >/dev/null 2>&1 || [[ -d "$HOME/.gemini" ]]) && found+=("antigravity")
  (command -v claude >/dev/null 2>&1 || [[ -d "$HOME/.claude" ]]) && found+=("claude")
  (command -v opencode >/dev/null 2>&1 || [[ -d "$HOME/.config/opencode" ]]) && found+=("opencode")
  (command -v codex >/dev/null 2>&1 || [[ -d "$HOME/.codex" ]]) && found+=("codex")
  if [[ ${#found[@]} -eq 0 ]]; then
    echo "none"
  else
    local IFS=","
    echo "${found[*]}"
  fi
}

if [[ "$NON_INTERACTIVE" == "false" && -t 0 ]]; then
  echo "=== herdr-auto-tabs Installer ==="
  echo "Press Enter to accept defaults shown in [brackets]."
  echo ""
  DETECTED="$(detect_harnesses)"
  HARNESSES="$(prompt_val "Inject Herdr tab rule into harnesses (auto=$DETECTED | all | none | csv)" "$HARNESSES")"
  TAB_GROUP="$(prompt_val "Default tab name for background agents" "$TAB_GROUP")"
  ENABLE_WATCHER="$(prompt_val "Enable catch-all background watcher daemon (true|false)" "$ENABLE_WATCHER")"
  INSTALL_VSCODE_LINKS="$(prompt_val "Install Herdr Cmd/Ctrl+Click -> VS Code mod (true|false)" "$INSTALL_VSCODE_LINKS")"
fi

ENABLE_WATCHER="$(normalize_bool "$ENABLE_WATCHER")"
INSTALL_VSCODE_LINKS="$(normalize_bool "$INSTALL_VSCODE_LINKS")"

if [[ "$HARNESSES" == "auto" ]]; then
  RESOLVED_HARNESSES="$(detect_harnesses)"
elif [[ "$HARNESSES" == "all" ]]; then
  RESOLVED_HARNESSES="antigravity,claude,opencode,codex"
else
  RESOLVED_HARNESSES="$HARNESSES"
fi

echo ""
echo "=== Configuration Summary ==="
echo "  Binaries:             $BIN_DIR/{herdr-agent-tab,herdr-auto-tab-watcher}"
echo "  Target harnesses:     $RESOLVED_HARNESSES"
echo "  Default tab group:    $TAB_GROUP"
echo "  Watcher LaunchAgent:  $ENABLE_WATCHER"
echo "  VS Code links mod:    $INSTALL_VSCODE_LINKS"
echo "  Dry run:              $DRY_RUN"
echo ""

if [[ "$DRY_RUN" == "true" ]]; then
  echo "[dry-run] Would install:"
  echo "  - $BIN_DIR/herdr-agent-tab"
  echo "  - $BIN_DIR/herdr-auto-tab-watcher"
  echo "  - $LIB_DIR/herdr_tabs.py"
  [[ "$RESOLVED_HARNESSES" != "none" ]] && echo "  - Harness rules for: $RESOLVED_HARNESSES"
  [[ ",$RESOLVED_HARNESSES," == *",antigravity,"* ]] && echo "  - Antigravity subagent guard: $AGY_HOOK_PATH (+ PreToolUse entry in $AGY_HOOKS_JSON)"
  [[ ",$RESOLVED_HARNESSES," == *",claude,"* ]] && echo "  - Claude Code Agent guard: $CLAUDE_HOOK_PATH (+ PreToolUse entry in $CLAUDE_SETTINGS)"
  [[ "$ENABLE_WATCHER" == "true" ]] && echo "  - Watcher python: $(resolve_python || echo 'NOT FOUND (3.9+ required)')"
  [[ "$ENABLE_WATCHER" == "true" ]] && echo "  - macOS LaunchAgent: $PLIST_PATH (group=$TAB_GROUP)"
  [[ "$INSTALL_VSCODE_LINKS" == "true" ]] && echo "  - Herdr mod: ~/.config/herdr-app/mods/vscode-links/ + layout main-vscode"
  exit 0
fi

# 1. Install CLI scripts
mkdir -p "$BIN_DIR"
cp "$SCRIPT_DIR/bin/herdr-agent-tab" "$BIN_DIR/herdr-agent-tab"
cp "$SCRIPT_DIR/bin/herdr-auto-tab-watcher" "$BIN_DIR/herdr-auto-tab-watcher"
chmod +x "$BIN_DIR/herdr-agent-tab" "$BIN_DIR/herdr-auto-tab-watcher"
mkdir -p "$LIB_DIR"
cp "$SCRIPT_DIR/lib/herdr_tabs.py" "$LIB_DIR/herdr_tabs.py"
echo "[ok] Installed binaries -> $BIN_DIR, shared library -> $LIB_DIR"

# 2. Inject marker-delimited rule snippet into selected harness memory files
inject_rule() {
  local target_file="$1"
  mkdir -p "$(dirname "$target_file")"
  python3 - "$target_file" "$SCRIPT_DIR/rules/harness-rule.md" << 'PY'
import pathlib, re, sys
target = pathlib.Path(sys.argv[1])
snippet = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8").strip()
block = f"<!-- herdr-auto-tabs-start -->\n{snippet}\n<!-- herdr-auto-tabs-end -->\n"
existing = target.read_text(encoding="utf-8") if target.is_file() else ""
pattern = re.compile(r"<!-- herdr-auto-tabs-start -->.*?<!-- herdr-auto-tabs-end -->\n?", re.S)
if pattern.search(existing):
    updated = pattern.sub(block, existing)
else:
    sep = "\n\n" if existing and not existing.endswith("\n\n") else ""
    updated = existing + sep + block
target.write_text(updated, encoding="utf-8")
PY
  echo "[ok] Updated harness rule -> $target_file"
}

# Claude Code's in-process `Agent` subagents can never become Herdr panes, so a
# PreToolUse hook denies them inside Herdr and points Claude at herdr-agent-tab.
install_claude_guard() {
  mkdir -p "$CLAUDE_HOOK_DIR"
  cp "$SCRIPT_DIR/hooks/claude-herdr-agent-guard.py" "$CLAUDE_HOOK_PATH"
  chmod +x "$CLAUDE_HOOK_PATH"
  python3 "$SCRIPT_DIR/hooks/claude_settings.py" add "$CLAUDE_SETTINGS" "$CLAUDE_HOOK_PATH"
  echo "[ok] Installed Claude Code Agent guard -> $CLAUDE_HOOK_PATH (registered in $CLAUDE_SETTINGS)"
}

# Antigravity's in-process `invoke_subagent` workers can never become Herdr panes,
# so a PreToolUse hook denies them inside Herdr and points agy at herdr-agent-tab.
install_agy_guard() {
  mkdir -p "$AGY_HOOK_DIR"
  cp "$SCRIPT_DIR/hooks/agy-herdr-agent-guard.py" "$AGY_HOOK_PATH"
  chmod +x "$AGY_HOOK_PATH"
  python3 "$SCRIPT_DIR/hooks/agy_hooks.py" add "$AGY_HOOKS_JSON" "$AGY_HOOK_PATH"
  echo "[ok] Installed Antigravity subagent guard -> $AGY_HOOK_PATH (registered in $AGY_HOOKS_JSON)"
}

if [[ "$RESOLVED_HARNESSES" != "none" ]]; then
  IFS="," read -r -a HARNESS_ARR <<< "$RESOLVED_HARNESSES"
  for h in "${HARNESS_ARR[@]}"; do
    case "$(printf '%s' "$h" | tr '[:upper:]' '[:lower:]' | xargs)" in
      antigravity) inject_rule "$HOME/.gemini/GEMINI.md"; install_agy_guard ;;
      claude)      inject_rule "$HOME/.claude/CLAUDE.md"; install_claude_guard ;;
      opencode)    inject_rule "$HOME/.config/opencode/AGENTS.md" ;;
      codex)       inject_rule "$HOME/.codex/AGENTS.md" ;;
      "")          ;;
      *)           echo "[warn] Unknown harness '$h' skipped" ;;
    esac
  done
fi

# 3. Optional macOS LaunchAgent for catch-all watcher
if [[ "$ENABLE_WATCHER" == "true" ]]; then
  if [[ "$(uname -s)" == "Darwin" ]]; then
    PYTHON_BIN="$(resolve_python)" || { echo "[error] No python3 >= 3.9 found for the watcher LaunchAgent" >&2; exit 1; }
    mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
    cat > "$PLIST_PATH" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${PLIST_LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>${PYTHON_BIN}</string>
    <string>${BIN_DIR}/herdr-auto-tab-watcher</string>
    <string>--group</string>
    <string>${TAB_GROUP}</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>${BIN_DIR}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>${HOME}/Library/Logs/herdr-auto-tab-watcher.log</string>
  <key>StandardErrorPath</key>
  <string>${HOME}/Library/Logs/herdr-auto-tab-watcher.err</string>
</dict>
</plist>
EOF
    # bootout is asynchronous: wait for the old job to disappear before
    # bootstrapping, otherwise bootstrap fails ("Input/output error").
    DOMAIN="gui/$(id -u)"
    launchctl bootout "$DOMAIN/${PLIST_LABEL}" 2>/dev/null || true
    for _ in $(seq 1 50); do
      launchctl print "$DOMAIN/${PLIST_LABEL}" >/dev/null 2>&1 || break
      sleep 0.1
    done
    if ! launchctl bootstrap "$DOMAIN" "$PLIST_PATH" 2>/dev/null; then
      launchctl load -w "$PLIST_PATH" 2>/dev/null || true
    fi
    if launchctl print "$DOMAIN/${PLIST_LABEL}" >/dev/null 2>&1; then
      echo "[ok] Installed & started macOS LaunchAgent -> $PLIST_PATH (python: $PYTHON_BIN)"
    else
      echo "[error] LaunchAgent written to $PLIST_PATH but failed to load. Try: launchctl bootstrap $DOMAIN $PLIST_PATH" >&2
      exit 1
    fi
  else
    echo "[note] Non-macOS detected; start watcher manually or via systemd: $BIN_DIR/herdr-auto-tab-watcher --group $TAB_GROUP"
  fi
fi

# 4. Optional Herdr vscode-links mod
if [[ "$INSTALL_VSCODE_LINKS" == "true" ]]; then
  MOD_DST="$HOME/.config/herdr-app/mods/vscode-links"
  mkdir -p "$MOD_DST"
  cp "$SCRIPT_DIR/mods/vscode-links/mod.json" "$MOD_DST/mod.json"
  cp "$SCRIPT_DIR/mods/vscode-links/link.js" "$MOD_DST/link.js"
  echo "[ok] Installed Herdr vscode-links mod -> $MOD_DST"

  if command -v herdr-app >/dev/null 2>&1; then
    herdr-app check "$MOD_DST" || true
    if [[ ! -f "$HOME/.config/herdr-app/layouts/main-vscode.json" ]]; then
      herdr-app do layout.clone '{"name":"main","as":"main-vscode"}' >/dev/null 2>&1 || true
    fi
    if [[ -f "$HOME/.config/herdr-app/layouts/main-vscode.json" ]]; then
      python3 - "$HOME/.config/herdr-app/layouts/main-vscode.json" << 'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
data = json.loads(p.read_text(encoding="utf-8"))
handlers = data.get("link_handlers") or []
if "vscode-links" not in handlers:
    handlers.insert(0, "vscode-links")
data["link_handlers"] = handlers
p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY
      herdr-app do layout.switch '{"name":"main-vscode"}' >/dev/null 2>&1 || true
      echo "[ok] Enabled vscode-links on Herdr layout 'main-vscode'"
    fi
  else
    echo "[note] herdr-app not found in PATH; skipped layout activation."
  fi
fi

if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
  echo ""
  echo "[action needed] Add $BIN_DIR to your PATH (e.g., in ~/.zshrc):"
  echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
fi

echo ""
echo "=== Install Complete ==="
echo "Try it inside Herdr:"
echo "  herdr-agent-tab --check"
echo "  herdr-agent-tab --group workers --pane-name Reviewer -- opencode -p 'Review README.md'"
