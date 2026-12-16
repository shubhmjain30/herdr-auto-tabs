"""Shared Herdr tab/pane helpers for herdr-auto-tabs: the single source of truth.

Used by:
  - bin/herdr-agent-tab              (explicit launcher + `--check`)
  - bin/herdr-auto-tab-watcher       (promotes hidden `hc run --bg` agents)
  - hooks/claude-herdr-agent-guard.py (blocks invisible in-process subagents)
  - dev-forge's scripts/herdr-stage.py

Installed to ~/.local/share/herdr-auto-tabs/herdr_tabs.py. Stdlib only, 3.9+.
"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import time
from typing import Iterator

# Bump on any breaking change to the public functions below; consumers
# (e.g. dev-forge's herdr-stage.py) check it and fail with a clear message.
API_VERSION = 1

# Workers launched through this module carry this label so the watcher never
# races them (it skips managed terminals instead of relying on a grace delay).
MANAGED_LABEL = "herdr-auto-tabs.managed"

AI_AGENTS = frozenset({
    "antigravity", "agy", "claude", "claude-code", "opencode", "codex", "pi", "gemini", "aider",
})

# Claude Code subagent types that may stay in-process inside Herdr: short,
# read-only helpers (or tool proxies like web-fetch) where spawning a whole
# visible CLI would cost far more than it shows.
DEFAULT_GUARD_ALLOW = ("Explore", "Plan", "claude-code-guide", "statusline-setup", "web-fetch")

# Antigravity subagent types that may stay in-process inside Herdr.
DEFAULT_AGY_GUARD_ALLOW = ("research",)

KEEP_RETRY_S = 4.0
LOCATE_TIMEOUT_S = 4.0
POLL_S = 0.15


class HerdrError(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# Process helpers
# --------------------------------------------------------------------------- #
def run_json(cmd: list[str], timeout: float = 10.0) -> dict:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HerdrError(f"{' '.join(cmd)}: {exc}") from exc
    if res.returncode != 0:
        raise HerdrError(f"Command failed ({' '.join(cmd)}): {res.stderr.strip() or res.stdout.strip()}")
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError as exc:
        raise HerdrError(f"Non-JSON output from {' '.join(cmd)}: {res.stdout.strip()[:200]}") from exc


def herdr_do(command: str, payload: dict, check: bool = False) -> subprocess.CompletedProcess:
    res = subprocess.run(
        ["herdr-app", "do", command, json.dumps(payload)], capture_output=True, text=True, timeout=10
    )
    if check and res.returncode != 0:
        raise HerdrError(f"herdr-app do {command} failed: {res.stderr.strip() or res.stdout.strip()}")
    return res


def herdr_state() -> dict:
    return run_json(["herdr-app", "ls"])


def herdr_status() -> dict:
    return run_json(["herdr-app", "status"], timeout=3)


# --------------------------------------------------------------------------- #
# Detection: the ONE definition of "inside Herdr"
# --------------------------------------------------------------------------- #
def env_inside_herdr() -> str:
    """Return which env signal says we run in a Herdr terminal ('' if none).

    Herdr exports HC_TERMINAL_SOCKET into every pane; it does NOT set HERDR_ENV
    (kept only for users who export it themselves).
    """
    if os.environ.get("HC_TERMINAL_SOCKET"):
        return "HC_TERMINAL_SOCKET"
    if os.environ.get("HERDR_ENV") == "1":
        return "HERDR_ENV"
    return ""


def detect(probe_window: bool = True) -> dict:
    """inside_herdr: this process runs in an hc terminal.
    window: the Herdr window is up (needed for visible tabs); None if not probed.
    visible_tabs: workers launched now would get visible panes.
    """
    via = env_inside_herdr()
    window = None
    if probe_window:
        try:
            window = bool(herdr_status().get("space"))
        except HerdrError:
            window = False
    return {
        "inside_herdr": bool(via),
        "via": via or None,
        "window": window,
        "visible_tabs": bool(via) and window is not False,
    }


# --------------------------------------------------------------------------- #
# State queries
# --------------------------------------------------------------------------- #
def iter_tabs(state: dict, space_id: str = "") -> Iterator[tuple[dict, dict]]:
    for space in state.get("spaces", []):
        if space_id and space.get("id") != space_id:
            continue
        for tab in space.get("tabs", []):
            yield space, tab


def find_tab(state: dict, *, space_id: str = "", name: str = "", tab_id: str = "") -> dict | None:
    for _space, tab in iter_tabs(state, space_id):
        if (tab_id and tab.get("id") == tab_id) or (not tab_id and name and tab.get("name") == name):
            return tab
    return None


def locate_terminal(state: dict, addr: str) -> tuple[dict, dict, dict] | None:
    """(space, tab, terminal entry) of the pane showing terminal `addr`."""
    for space, tab in iter_tabs(state):
        for term in tab.get("terminals", []):
            if term.get("terminal") == addr and term.get("pane"):
                return space, tab, term
    return None


def visible_terminals(state: dict) -> set[str]:
    return {
        t["terminal"]
        for _s, tab in iter_tabs(state)
        for t in tab.get("terminals", [])
        if t.get("terminal") and t.get("pane")
    }


def terminal_created_ms(addr: str) -> int:
    """Creation time of an hc terminal (huge if unknown, so it sorts last).
    hc addresses are opaque (t19 -> t1b), so they cannot be used for ordering."""
    try:
        return int(run_json(["hc", "get", addr, "--json"], timeout=5).get("created_ms") or 0) or 1 << 62
    except (HerdrError, ValueError, TypeError):
        return 1 << 62


def tab_panes(tab: dict | None, created_ms: dict[str, int] | None = None) -> list[str]:
    """Pane ids of a tab in terminal creation order, independent of the
    (spatial) order `herdr-app ls` lists them in. `created_ms` maps terminal
    address -> creation time; missing entries are looked up via `hc get`."""
    if not tab:
        return []
    created_ms = dict(created_ms or {})
    terms = [t for t in tab.get("terminals", []) if t.get("pane")]
    for t in terms:
        addr = t.get("terminal") or ""
        if addr not in created_ms:
            created_ms[addr] = terminal_created_ms(addr) if addr else 1 << 62
    terms.sort(key=lambda t: created_ms[t.get("terminal") or ""])
    panes: list[str] = []
    for t in terms:
        if t["pane"] not in panes:
            panes.append(t["pane"])
    return panes


def wait_for_pane(addr: str, timeout_s: float = LOCATE_TIMEOUT_S) -> tuple[dict, dict, dict]:
    deadline = time.monotonic() + timeout_s
    while True:
        found = locate_terminal(herdr_state(), addr)
        if found:
            return found
        if time.monotonic() >= deadline:
            raise HerdrError(f"Timed out waiting for terminal {addr} to get a Herdr pane")
        time.sleep(POLL_S)


# --------------------------------------------------------------------------- #
# Layout policy
# --------------------------------------------------------------------------- #
def choose_split_target(panes: list[str]) -> tuple[str, str]:
    """Balanced binary split: always split one of the largest panes.

    With n panes (creation order) and 2^k <= n < 2^(k+1), every pane at depth k
    has area 1/2^k; split them one by one, newest first, alternating
    right (even k) / down (odd k):
      1 -> 50|50   2 -> 50 left | 25/25 right   3 -> 2x2   4..7 -> 2x4   8.. -> 4x4
    """
    n = len(panes)
    if n == 0:
        raise ValueError("choose_split_target needs at least one pane")
    k = n.bit_length() - 1
    level_start = 1 << k
    index = level_start - 1 - (n - level_start)
    return panes[index], ("right" if k % 2 == 0 else "down")


# --------------------------------------------------------------------------- #
# Actions
# --------------------------------------------------------------------------- #
def restore_focus(orig_tab_id: str) -> None:
    if not orig_tab_id:
        return
    with contextlib.suppress(Exception):
        if herdr_status().get("tab") != orig_tab_id:
            herdr_do("tab.select", {"id": orig_tab_id})


@contextlib.contextmanager
def keep_focus(enabled: bool = True, orig_tab_id: str = "") -> Iterator[None]:
    if enabled and not orig_tab_id:
        with contextlib.suppress(Exception):
            orig_tab_id = herdr_status().get("tab", "")
    try:
        yield
    finally:
        if enabled:
            restore_focus(orig_tab_id)


def name_tab(tab_id: str, name: str) -> None:
    if tab_id and name:
        herdr_do("tab.rename", {"id": tab_id, "name": name})


def name_pane(pane_id: str, name: str) -> None:
    if pane_id and name:
        herdr_do("pane.rename", {"pane": pane_id, "name": name})


def launch_hc(
    worker_name: str,
    cwd: str,
    *,
    labels: list[str] | tuple[str, ...] = (),
    template: str = "",
    task: str = "",
    argv: list[str] | tuple[str, ...] = (),
    managed: bool = True,
) -> dict:
    """Start a background hc terminal; returns hc's JSON (with `address`)."""
    cmd = ["hc", "run", "--bg", "--json", "--name", worker_name, "--cwd", cwd]
    for lbl in [*labels, *([f"{MANAGED_LABEL}=1"] if managed else [])]:
        cmd += ["--label", lbl]
    if template:
        cmd.append(template)
        if task:
            cmd.append(task)
    elif argv:
        cmd += list(argv)
    else:
        raise ValueError("Provide either a template or a command")
    data = run_json(cmd, timeout=30)
    addr = data.get("address") or data.get("id") or data.get("terminal")
    if not addr:
        raise HerdrError(f"Unexpected hc run JSON: {json.dumps(data)[:200]}")
    data["address"] = addr
    return data


def split_into(addr: str, panes: list[str]) -> None:
    """Attach running terminal `addr` beside the chosen pane of a tab."""
    target, direction = choose_split_target(panes)
    herdr_do("pane.focus", {"pane": target}, check=True)
    deadline = time.monotonic() + KEEP_RETRY_S
    last_err = ""
    while time.monotonic() < deadline:
        res = herdr_do("terminal.keep", {"terminal": addr, "place": direction})
        if res.returncode == 0:
            return
        last_err = res.stderr.strip() or res.stdout.strip()
        time.sleep(POLL_S)
    raise HerdrError(f"terminal.keep failed: {last_err}")


def launch_worker(
    *,
    space_id: str,
    worker_name: str,
    pane_name: str,
    cwd: str,
    group: str = "",
    tab_id: str = "",
    force_new_tab: bool = False,
    template: str = "",
    task: str = "",
    argv: list[str] | tuple[str, ...] = (),
) -> dict:
    """Start a worker and show it.

    tab_id        -> split into that existing tab (error if it has no panes)
    force_new_tab -> always open a fresh tab named `group`
    otherwise     -> split into the tab named `group` in space_id, or open it
    New tabs get the worker as their only pane (no placeholder shell).
    """
    tab = None
    if tab_id:
        tab = find_tab(herdr_state(), space_id=space_id, tab_id=tab_id)
        if not tab_panes(tab):
            raise HerdrError(f"Tab {tab_id} has no panes in space {space_id}")
    elif not force_new_tab:
        tab = find_tab(herdr_state(), space_id=space_id, name=group)
    panes = tab_panes(tab)

    if panes:
        data = launch_hc(worker_name, cwd, template=template, task=task, argv=argv)
        split_into(data["address"], panes)
    else:
        data = launch_hc(worker_name, cwd, labels=[f"herdr.space={space_id}"], template=template, task=task, argv=argv)
    _space, new_tab, term = wait_for_pane(data["address"])
    if not panes:
        name_tab(new_tab["id"], group)
    name_pane(term["pane"], pane_name)
    return {
        "space": space_id,
        "tab": new_tab["id"],
        "tab_name": group or new_tab.get("name"),
        "pane": term["pane"],
        "pane_name": pane_name,
        "terminal": data["address"],
        "worker": worker_name,
        "first_message": data.get("first_message"),
        "herdr_visible": True,
    }


def promote_terminal(addr: str, *, space_id: str, group: str, pane_name: str) -> bool:
    """Give an already-running hidden terminal a pane in the `group` tab."""
    panes = tab_panes(find_tab(herdr_state(), space_id=space_id, name=group))
    try:
        if panes:
            split_into(addr, panes)
        elif herdr_do("terminal.keep", {"terminal": addr, "place": "tab"}).returncode != 0:
            return False
        _space, tab, term = wait_for_pane(addr)
    except HerdrError:
        return False
    if not panes:
        name_tab(tab["id"], group)
    name_pane(term["pane"], pane_name)
    return True


def close_tab(tab_id: str) -> dict:
    """Close a tab (idempotent) and remove its finished hc terminal records."""
    tab = find_tab(herdr_state(), tab_id=tab_id)
    if not tab:
        return {"tab": tab_id, "closed": False, "already_closed": True, "terminals": []}
    term_ids = [t["terminal"] for t in tab.get("terminals", []) if t.get("terminal")]
    res = herdr_do("tab.close", {"id": tab_id, "confirmed": True})
    if res.returncode != 0 and find_tab(herdr_state(), tab_id=tab_id):
        raise HerdrError(f"tab.close failed: {res.stderr.strip() or res.stdout.strip()}")
    for term_id in term_ids:
        subprocess.run(["hc", "rm", term_id], capture_output=True, text=True)
    return {"tab": tab_id, "closed": True, "terminals": term_ids}
