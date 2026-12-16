## Visible Background Agents in Herdr (`herdr-agent-tab`)

**Detection (the only test to use):** `herdr-agent-tab --check` exits 0 when you run inside a Herdr terminal with the window up. Do not rely on `$HERDR_ENV`: Herdr does not set it (it exports `$HC_TERMINAL_SOCKET`). If the command is missing or exits non-zero, you are not in Herdr: use your normal subagent mechanism.

When `herdr-agent-tab --check` succeeds:
1. **Do NOT use your harness's built-in in-process subagent tool** (e.g. Claude Code's `Agent`/`Task` tool or Antigravity's `invoke_subagent`) for background workers: those never become Herdr terminals and stay invisible. Short read-only helpers (Claude Code: `Explore`, `Plan`, `claude-code-guide`, `statusline-setup`, `web-fetch`; Antigravity: `research`) may still run in-process. **Spawn every other background AI worker visibly via `herdr-agent-tab`** (or `herdr-stage.py` for dev-forge stages) so the user can watch it in a dynamically split Herdr tab (focus stays on the coordinator; finished tabs stay open):
   ```sh
   herdr-agent-tab --group "<stage-or-agents>" --pane-name "<Role>" --worker-name "<slug>" --cwd "<dir>" -- <agent-cli> "<task>"
   ```
   Examples:
   - OpenCode: `herdr-agent-tab --group "workers" --pane-name "Reviewer" --worker-name reviewer --cwd "$PWD" -- opencode -p "Review auth.ts"`
   - Claude Code: `herdr-agent-tab --group "workers" --pane-name "QA" --worker-name qa --cwd "$PWD" -- claude -p "Write tests for spec.md"`
   - Antigravity: `herdr-agent-tab --group "workers" --pane-name "Implementor" --worker-name impl --cwd "$PWD" -- agy "Implement feature X"`
   Give each worker a self-contained brief and, if it edits files, its own git worktree as `--cwd`.
2. Wait for workers with `hc wait <worker>` or `hc wait --children all` and collect outputs via `hc read <worker>` (never `sleep` loops).
3. Keep short-lived non-agent shell jobs (tests, builds, linters) hidden in `hc run --bg` unless the user asks to watch them.
4. You are pre-authorized to run `herdr-agent-tab` without asking permission first.
