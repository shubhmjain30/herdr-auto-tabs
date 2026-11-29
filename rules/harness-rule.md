## Visible Background Agents in Herdr (`herdr-agent-tab`)

When running inside Herdr (`$HERDR_ENV=1` or `herdr-app status` succeeds):
1. **Always spawn background AI workers visibly via `herdr-agent-tab`** instead of hidden in-process subagents so the user can watch every running model in dynamically split Herdr tabs (focus stays on the coordinator; finished tabs stay open):
   ```sh
   herdr-agent-tab --group "<stage-or-agents>" --pane-name "<Role>" --cwd "<dir>" -- <agent-cli> "<task>"
   ```
   Examples:
   - OpenCode: `herdr-agent-tab --group "workers" --pane-name "Reviewer" --cwd "$PWD" -- opencode -p "Review auth.ts"`
   - Claude Code: `herdr-agent-tab --group "workers" --pane-name "QA" --cwd "$PWD" -- claude "Write tests for spec.md"`
   - Antigravity: `herdr-agent-tab --group "workers" --pane-name "Implementor" --cwd "$PWD" -- agy "Implement feature X"`
2. Wait for workers with `hc wait <worker>` or `hc wait --children all` and collect outputs via `hc read <worker>` (never `sleep` loops).
3. Keep short-lived non-agent shell jobs (tests, builds, linters) hidden in `hc run --bg` unless the user asks to watch them.
4. You are pre-authorized to run `herdr-agent-tab` without asking permission first.
