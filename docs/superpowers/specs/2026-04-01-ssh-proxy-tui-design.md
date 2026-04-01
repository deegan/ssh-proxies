# SSH Proxy TUI — Design Spec

**Date:** 2026-04-01
**Replaces:** `proxies.sh`

---

## Overview

A Python + Textual TUI that fully replaces `proxies.sh`. It manages persistent background SOCKS5 SSH proxy tunnels via `autossh`, displays live status and bandwidth stats, and supports keyboard-driven control. Configuration is sourced from `~/.ssh/config` (for host/port structure) filtered by a small TOML allowlist.

---

## File Structure

```
ssh-proxies/
├── proxies.py                        # entry point: python proxies.py
├── config.py                         # parses ~/.ssh/config + TOML, produces TunnelGroups
├── tunnel.py                         # TunnelGroup: autossh lifecycle + host rotation
├── app.py                            # Textual TUI: widgets, keybindings, refresh loop
└── config.toml.example               # documented example TOML
```

---

## Configuration

**TOML** lives at `~/.config/ssh-proxies/config.toml`:

```toml
ports = [10000, 10001, 10009, 10010]
```

**`config.py`** parses `~/.ssh/config` (honoring `Include` directives), groups all `DynamicForward` hosts by port, then filters to only the ports listed in the TOML. The result is an ordered list of `TunnelGroup` objects.

- Port in TOML but absent from `~/.ssh/config` → warning logged, port skipped (no crash).
- Missing TOML → print message pointing to `config.toml.example` and exit.
- Duplicate host detection: hosts are deduplicated within a port group (same host alias appearing under multiple `Host` stanzas for the same port is collapsed to one entry).

---

## TunnelGroup & Process Management (`tunnel.py`)

```
TunnelGroup
  port: int
  hosts: list[str]          # ordered as they appear in ~/.ssh/config
  current_host_idx: int     # index of the host currently being used
  pid: int | None           # autossh PID (persisted to ~/.ssh/proxies/<port>.pid)
  state: UP | DOWN | STARTING
```

### Start
Launch `autossh` against `hosts[current_host_idx]` with:
- `AUTOSSH_PORT=0` — use `ServerAlive*` for keepalive, no monitor port
- `AUTOSSH_GATETIME=0` — keep retrying even if the first attempt fails fast
- `-N` — no remote command
- `-o ControlMaster=no -o ControlPath=none` — bypass mux sockets so autossh restart logic isn't fooled by stale sockets
- `-o ExitOnForwardFailure=yes` — fail if port forwarding setup fails
- `-o ServerAliveInterval=60 -o ServerAliveCountMax=3` — keepalive settings
- `-A` — agent forwarding

PID saved to `~/.ssh/proxies/<port>.pid`. Stdout/stderr logged to `~/.ssh/proxies/<port>.log`.

### Status Detection
Every second: `lsof -ti TCP:<port> -sTCP:LISTEN` to confirm the port is bound. If the port is unbound and the autossh PID is dead → tunnel is DOWN.

### Host Rotation on Failure
When DOWN is detected, increment `current_host_idx` (mod len(hosts)) and restart automatically. If all hosts in the group have been tried and all fail, mark state as DOWN, stop rotating, and wait for a manual restart. The TUI shows `hostname (idx/total)` for groups with >1 host.

### Stop
Kill autossh PID. Kill any remaining process holding the port (stale ControlPersist cleanup). Remove pidfile.

### Stale Pidfile Handling
On start, if a pidfile exists but the PID is dead, clean it up silently and start fresh. If the port is already bound by something else, kill the holder before launching.

---

## TUI (`app.py`)

### Layout

```
┌─ SSH Proxy Monitor ─────────────────────────────────── 3 up · 1 down ┐
│   HOST                          PORT    STATUS    BIT/S      TOTAL   │
│ ▶ ymer-jfa-jump-1 (1/2)        :10010  ● UP      142 KB/s   1.2 GB  │
│   ymer-hgd-jump-5g (1/2)       :10000  ● UP       38 KB/s   340 MB  │
│   jfa1-netjgs-1                :10001  ● DOWN      —         —       │
│   infra2-sto (1/3)             :10009  ● UP        5 KB/s    78 MB   │
├────────────────────────────────────────────────────────────────────── ┤
│  [r] restart all  [s] start downed  [x] stop all                     │
│  [↑/k] up  [↓/j] down  [enter] restart selected  [q] quit           │
└───────────────────────────────────────────────────────────────────────┘
```

### Widgets
- **Header:** app name + live summary (`N up · N down`)
- **DataTable:** one row per `TunnelGroup`. Host column shows `current_host (idx/total)` for multi-host groups; plain hostname for single-host groups. Alternating row backgrounds. Selected row: white `▶`, blue-tinted background, blue left accent border.
- **Footer:** static keybinding reference

### Refresh
`set_interval(1.0)` drives both the `lsof` status poll and bandwidth sampling.

**Bandwidth on macOS:** `psutil` does not expose per-connection byte counters on macOS. Instead, bandwidth is measured via `nettop -p <pid> -x -J bytes_in,bytes_out -s 1 -c` targeting the `ssh` child process that `autossh` spawns (found via `psutil.Process(autossh_pid).children()`). Delta between two 1-second samples gives KB/s. Total is accumulated across the session (resets on tunnel restart). If `nettop` output is unavailable, the BIT/S and TOTAL columns show `—`.

### Keybindings

| Key | Action |
|-----|--------|
| `r` | Restart all tunnels |
| `s` | Start only DOWN tunnels |
| `x` | Stop all tunnels |
| `↑` / `k` | Move selection up |
| `↓` / `j` | Move selection down |
| `enter` | Restart selected tunnel |
| `q` | Quit (tunnels keep running) |

---

## Error Handling

| Condition | Behaviour |
|-----------|-----------|
| `autossh` not in PATH | Exit immediately with install instructions |
| TOML missing | Exit with message pointing to `config.toml.example` |
| Port in TOML, not in `~/.ssh/config` | Log warning, skip port |
| Stale pidfile (PID dead) | Clean up silently, start fresh |
| Port held by stale process | Kill holder, then launch |
| All hosts in group exhausted | Mark DOWN, stop rotating, await manual restart |
| `q` to quit | Leave autossh processes running in background |

---

## Dependencies

- `textual` — TUI framework
- `psutil` — per-connection bandwidth stats
- `autossh` — persistent tunnel management (system install: `brew install autossh`)
- Python 3.11+ (uses stdlib `tomllib`; 3.11 is the minimum supported version)
- Python stdlib: `asyncio`, `tomllib`, `re`, `pathlib`, `subprocess`
