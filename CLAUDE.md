# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Single-file bash utility (`proxies.sh`) for managing persistent background SOCKS5 SSH proxy tunnels via `autossh`. Targets Tele2 internal jump hosts.

## Usage

```bash
./proxies.sh start               # Launch all tunnels
./proxies.sh stop                # Terminate all tunnels
./proxies.sh status              # Show UP/DOWN state for each tunnel
./proxies.sh restart             # stop + sleep 1 + start
./proxies.sh log [host]          # Tail autossh log (defaults to first host)
./proxies.sh debug [host]        # Foreground verbose SSH for troubleshooting
```

**Dependency:** `brew install autossh`

## Architecture

**Configuration** — two parallel arrays at the top of the script (`HOSTS[]` / `PORTS[]`) must stay in sync by index. Each entry maps an SSH jump host to its local SOCKS5 port. The `DynamicForward` directives that actually bind those ports live in `~/.ssh/config`, not in the script.

**Process model** — `autossh` is launched without `-f` so its PID can be captured and stored in `~/.ssh/proxies/<host>.pid`. Logs go to `~/.ssh/proxies/<host>.log`. Status checks use `lsof` to verify a process is actually listening on the expected port rather than trusting the pidfile alone.

**Key design choices:**
- `ControlMaster=no` + `ControlPath=none` — prevents stale mux sockets from fooling autossh's restart logic
- `AUTOSSH_PORT=0` — uses `ServerAlive*` keepalives instead of a dedicated monitor port
- `AUTOSSH_GATETIME=0` — keeps retrying even if the first connection attempt fails immediately
- `ExitOnForwardFailure=yes` — ensures autossh restarts if port forwarding setup fails
