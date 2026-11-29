#!/usr/bin/env bash
set -euo pipefail

BIN_DIR="$HOME/.local/bin"
PLIST_LABEL="com.herdr.auto-tab-watcher"
PLIST_PATH="$HOME/Library/LaunchAgents/${PLIST_LABEL}.plist"

if [[ "$(uname -s)" == "Darwin" && -f "$PLIST_PATH" ]]; then
  launchctl bootout "gui/$(id -u)/${PLIST_LABEL}" 2>/dev/null || launchctl unload "$PLIST_PATH" 2>/dev/null || true
  rm -f "$PLIST_PATH"
  echo "[ok] Stopped and removed LaunchAgent ($PLIST_PATH)"
fi

rm -f "$BIN_DIR/herdr-agent-tab" "$BIN_DIR/herdr-auto-tab-watcher"
echo "[ok] Removed binaries from $BIN_DIR"

for f in \
  "$HOME/.gemini/GEMINI.md" \
  "$HOME/.claude/CLAUDE.md" \
  "$HOME/.config/opencode/AGENTS.md" \
  "$HOME/.codex/AGENTS.md"; do
  if [[ -f "$f" ]] && grep -q "herdr-auto-tabs-start" "$f"; then
    python3 - "$f" << 'PY'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1])
txt = p.read_text(encoding="utf-8")
cleaned = re.sub(r"\n*<!-- herdr-auto-tabs-start -->.*?<!-- herdr-auto-tabs-end -->\n*", "\n", txt, flags=re.S).strip()
p.write_text((cleaned + "\n") if cleaned else "", encoding="utf-8")
PY
    echo "[ok] Removed herdr-auto-tabs rule block from $f"
  fi
done

echo "Note: ~/.config/herdr-app/mods/vscode-links/ was left intact (remove manually if desired)."
echo "Uninstall complete."
