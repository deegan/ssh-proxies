# ssh-proxies

A terminal UI for managing persistent SOCKS5 SSH proxy tunnels via `autossh`. Monitor tunnel status, bandwidth, and control tunnels interactively — all from a single screen.

```
SSH Proxy Monitor  —  3 up · 1 down
┌──────────────────────────────────────────────────────────┐
│     HOST              PORT    STATUS     KB/S    TOTAL   │
│ ▶   bastion-eu        :10000  ● UP       42 KB/s  1.2 MB │
│     bastion-us        :10001  ● UP       7 KB/s   320 KB │
│     bastion-ap        :10009  ● DOWN     —        —      │
│     bastion-fallback  :10010  ● UP       1 KB/s   88 KB  │
└──────────────────────────────────────────────────────────┘
 r Restart  R Restart all  s Start  S Start downed  x Stop  X Stop all  q Quit
```

## Features

- **Live status** — polls each tunnel every second, shows UP / STARTING / DOWN
- **Bandwidth monitoring** — per-tunnel KB/s throughput and cumulative data transferred
- **Redundancy groups** — multiple SSH hosts sharing the same SOCKS5 port automatically fail over; when the active host goes down, the next one is tried
- **Persistent tunnels** — `autossh` processes outlive the TUI; closing the monitor does not disconnect your proxies
- **Full keyboard control** — start, stop, and restart individual tunnels or all at once

## Requirements

- macOS or Linux (including WSL2)
- Python 3.11+
- `autossh`
  - macOS: `brew install autossh`
  - Linux/WSL: `sudo apt install autossh` (or `dnf`/`pacman`)
- `lsof` (port detection — pre-installed on macOS; `sudo apt install lsof` on Linux if missing)

## Installation

```bash
git clone https://github.com/deegan/ssh-proxies.git
cd ssh-proxies
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Configuration

### 1. SSH config (`~/.ssh/config`)

Add `DynamicForward` to the hosts you want to proxy through:

```
Host bastion-eu
    HostName eu.example.com
    User myuser
    DynamicForward 10000

Host bastion-eu-fallback
    HostName eu2.example.com
    User myuser
    DynamicForward 10000   # same port = redundancy group

Host bastion-us
    HostName us.example.com
    User myuser
    DynamicForward 10001
```

Multiple hosts sharing the same `DynamicForward` port form a **redundancy group**. If the active host fails, the next one in the group is tried automatically. After all hosts in a group are exhausted, the tunnel waits for a manual restart.

### 2. Port allowlist (`~/.config/ssh-proxies/config.toml`)

Create the ~/.config/ssh-proxies/ directory and copy the config.toml.example and edit it to your preference.
```bash
>  mkdir ~/.config/ssh-proxies
>  cp config.toml.example ~/.config/ssh-proxies/config.toml
```

Only ports listed here are managed. Copy `config.toml.example` as a starting point.
```toml
ports = [10000, 10001, 10009, 10010]
```

## Usage

```bash
.venv/bin/python proxies.py
```

All tunnels start immediately. The TUI opens showing live status.

### Keybindings

| Key | Action |
|-----|--------|
| `j` / `↓` | Move selection down |
| `k` / `↑` | Move selection up |
| `r` | Restart selected tunnel |
| `R` | Restart all tunnels |
| `s` | Start selected tunnel (if down) |
| `S` | Start all downed tunnels |
| `x` | Stop selected tunnel |
| `X` | Stop all tunnels |
| `q` | Quit (tunnels keep running) |

## How It Works

Each tunnel group runs a single `autossh` process with `AUTOSSH_PORT=0` (keepalives via `ServerAlive*`) and `ControlMaster=no` to avoid stale mux sockets. PID files and logs are written to `~/.ssh/proxies/<port>.pid` and `~/.ssh/proxies/<port>.log`.

Port liveness is checked with `lsof -ti TCP:<port> -sTCP:LISTEN`. Bandwidth is sampled by targeting the `ssh` child process of `autossh` — via `nettop` on macOS, and `ss -tinp` on Linux (requires kernel ≥ 4.2; silently shows `—` on older kernels).

Stopping a tunnel with `x` or `X` marks it as manually stopped — the auto-restart logic will not bring it back up until you explicitly press `s` or `r`.

## Running Tests

```bash
.venv/bin/pytest tests/
```
