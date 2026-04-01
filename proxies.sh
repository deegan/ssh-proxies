#!/usr/bin/env bash
# proxies.sh - Manage background SOCKS5 SSH proxy tunnels
#
# Hosts and their SOCKS5 ports (defined in ~/.ssh/config DynamicForward):
#   ymer-jfa-jump-1.int.tele2.com    -> :10010
#   ymer-hgd-jump-5g.int.tele2.com   -> :10000
#   jfa1-netjgs-1                    -> :10001
#   10.22.0.10                       -> :10009

# Parallel arrays: index must match between the two
HOSTS=(
    "ymer-jfa-jump-1.int.tele2.com"
    "ymer-hgd-jump-5g.int.tele2.com"
    "jfa1-netjgs-1"
    "10.22.0.10"
)
PORTS=(
    10010
    10000
    10001
    10009
)

PIDDIR="$HOME/.ssh/proxies"
mkdir -p "$PIDDIR"

# Common SSH options for tunnel-only connections.
# ControlMaster=no + ControlPath=none: completely bypass multiplexing so
# autossh's restart logic isn't fooled by a stale mux socket.
SSH_OPTS=(
    -A
    -o "ControlMaster=no"
    -o "ControlPath=none"
    -o "ExitOnForwardFailure=yes"
    -o "ServerAliveInterval=60"
    -o "ServerAliveCountMax=3"
)

port_pid() {
    lsof -ti TCP:"$1" -sTCP:LISTEN 2>/dev/null | head -1
}

cmd_start() {
    if ! command -v autossh &>/dev/null; then
        echo "Error: autossh not found. Install with: brew install autossh" >&2
        exit 1
    fi

    for i in "${!HOSTS[@]}"; do
        local host="${HOSTS[$i]}"
        local port="${PORTS[$i]}"
        local pidfile="$PIDDIR/${host}.pid"

        # Check if already running (autossh process alive and port bound)
        if [[ -f "$pidfile" ]] && kill -0 "$(cat "$pidfile")" 2>/dev/null; then
            echo "Already running: $host (:$port)"
            continue
        fi

        # Kill any stale process still holding the port (e.g. from ControlPersist)
        local stale_pid
        stale_pid=$(port_pid "$port")
        if [[ -n "$stale_pid" ]]; then
            echo "Port $port held by PID $stale_pid — killing stale process..."
            kill "$stale_pid" 2>/dev/null
            sleep 1
        fi

        # Launch autossh without -f so we can capture its PID.
        # AUTOSSH_PORT=0    — rely on ServerAlive* for keepalive instead of a monitor port
        # AUTOSSH_GATETIME=0 — keep retrying even if the first connection attempt fails fast
        AUTOSSH_PORT=0 AUTOSSH_GATETIME=0 \
            autossh -N "${SSH_OPTS[@]}" "$host" \
            </dev/null >>"$PIDDIR/${host}.log" 2>&1 &
        echo $! > "$pidfile"
        echo "Started: $host (:$port) [PID $(cat "$pidfile")]"
    done
}

cmd_stop() {
    for i in "${!HOSTS[@]}"; do
        local host="${HOSTS[$i]}"
        local port="${PORTS[$i]}"
        local pidfile="$PIDDIR/${host}.pid"
        local stopped=0

        # Kill the saved autossh PID (takes its ssh child with it)
        if [[ -f "$pidfile" ]]; then
            local pid
            pid=$(cat "$pidfile")
            if kill "$pid" 2>/dev/null; then
                stopped=1
            fi
            rm -f "$pidfile"
        fi

        # Also kill anything still holding the port (covers stale ControlPersist ssh)
        local port_holder
        port_holder=$(port_pid "$port")
        if [[ -n "$port_holder" ]]; then
            kill "$port_holder" 2>/dev/null
            stopped=1
        fi

        [[ $stopped -eq 1 ]] && echo "Stopped: $host" || echo "Not running: $host"
    done
}

cmd_status() {
    local up=0 down=0
    for i in "${!HOSTS[@]}"; do
        local host="${HOSTS[$i]}"
        local port="${PORTS[$i]}"
        local pidfile="$PIDDIR/${host}.pid"
        local pid=""
        [[ -f "$pidfile" ]] && pid=$(cat "$pidfile")

        local bound_pid
        bound_pid=$(port_pid "$port")

        if [[ -n "$bound_pid" ]]; then
            echo "  UP   :$port  $host${pid:+  [autossh PID $pid]}"
            ((up++))
        else
            echo "  DOWN :$port  $host"
            ((down++))
        fi
    done
    echo ""
    echo "$up up, $down down"
}

cmd_log() {
    local host="${2:-${HOSTS[0]}}"
    local logfile="$PIDDIR/${host}.log"
    if [[ -f "$logfile" ]]; then
        tail -50 "$logfile"
    else
        echo "No log file found for $host (expected: $logfile)"
    fi
}

cmd_debug() {
    local host="${2:-${HOSTS[0]}}"
    echo "Running foreground connection to: $host (Ctrl-C to abort)"
    echo "---"
    ssh -v -N "${SSH_OPTS[@]}" "$host"
}

case "${1:-}" in
    start)   cmd_start ;;
    stop)    cmd_stop ;;
    status)  cmd_status ;;
    restart) cmd_stop; sleep 1; cmd_start ;;
    log)     cmd_log "$@" ;;
    debug)   cmd_debug "$@" ;;
    *)
        echo "Usage: $(basename "$0") {start|stop|status|restart}"
        echo "       $(basename "$0") log   [host]   # tail autossh log for a host"
        echo "       $(basename "$0") debug [host]   # foreground verbose ssh for a host"
        exit 1
        ;;
esac
