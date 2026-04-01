# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Python + Textual TUI that manages persistent background SOCKS5 SSH proxy tunnels via `autossh`. Replaces `proxies.sh` (kept for reference). Requires Python 3.11+ and `brew install autossh`.

## Commands

```bash
# Setup
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# Run
.venv/bin/python proxies.py

# Tests
.venv/bin/pytest tests/                          # all tests
.venv/bin/pytest tests/test_config.py -v         # single file
.venv/bin/pytest tests/test_tunnel.py::test_name # single test
```

## Configuration

Two config sources are required at runtime:

- **`~/.config/ssh-proxies/config.toml`** — allowlist of ports to manage (see `config.toml.example`)
- **`~/.ssh/config`** — provides the actual host→port mapping via `DynamicForward` directives

`config.py` parses `~/.ssh/config` (honoring `Include` directives), groups all `DynamicForward` hosts by port into `TunnelGroupConfig` objects, then filters to only the ports in the TOML. Multiple `Host` stanzas sharing the same `DynamicForward` port automatically form a redundancy group — they are not duplicates.

## Architecture

**`config.py`** — pure parsing, no side effects. `parse_ssh_config(path)` walks the SSH config recursively. `load_config()` is the entry point that combines both sources into `list[TunnelGroupConfig]`.

**`tunnel.py`** — `TunnelGroup` owns one `autossh` process. Key behaviours:
- `start()` — launches autossh with `AUTOSSH_PORT=0`, `AUTOSSH_GATETIME=0`, `ControlMaster=no`, `ExitOnForwardFailure=yes`. PID written to `~/.ssh/proxies/<port>.pid`, logs to `~/.ssh/proxies/<port>.log`.
- `stop()` — kills autossh PID + any stale port-holder via `lsof`, removes pidfile.
- `refresh()` — called every second by the TUI. Uses `lsof -ti TCP:<port> -sTCP:LISTEN` to check port binding. On failure: increments `current_host_idx` (mod len(hosts)) and calls `start()` again. After all hosts exhausted (`_hosts_tried >= len(hosts)`), sets `_exhausted=True` and stops rotating — waits for manual restart.
- `BandwidthSampler` — reads bytes via `nettop -P -l 1 -J bytes_in,bytes_out -n`, targeting the `ssh` child PID of autossh (found via `psutil.Process(autossh_pid).children()`). Returns `(0.0, total)` gracefully if nettop is unavailable.

**`app.py`** — Textual `ProxyApp`. `set_interval(1.0, _refresh_all)` runs each `group.refresh()` in a thread executor to avoid blocking the event loop. `_populate_table()` rebuilds the `DataTable` from scratch each tick — selected row tracked by `_selected_idx` (managed manually, not via Textual's cursor). The `▶` arrow and blue-tinted row background are applied by including the arrow as a column value and via CSS on `.datatable--cursor`.

**`proxies.py`** — thin entry point: checks for `autossh` in PATH, calls `load_config()`, starts all tunnels, runs the app. Tunnels keep running after the TUI exits.

## Key Design Decisions

- **`ControlMaster=no` + `ControlPath=none`** — prevents stale mux sockets from fooling autossh's restart detection.
- **`AUTOSSH_PORT=0`** — uses `ServerAlive*` keepalives rather than a dedicated monitor port.
- **Port as identity** — pidfiles and logs are keyed by port number (`<port>.pid`, `<port>.log`), not hostname, because the active host rotates.
- **`_populate_table()` full rebuild** — simpler than diffing rows; acceptable at 1Hz with 4–10 rows.
