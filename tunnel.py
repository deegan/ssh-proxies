from __future__ import annotations
import os
import signal
import subprocess
import time
from enum import Enum
from pathlib import Path

from config import TunnelGroupConfig

PIDDIR = Path.home() / ".ssh" / "proxies"


class TunnelState(Enum):
    UP = "up"
    DOWN = "down"
    STARTING = "starting"


class TunnelGroup:
    def __init__(self, config: TunnelGroupConfig) -> None:
        self.config = config
        self.port = config.port
        self.hosts = config.hosts
        self.current_host_idx: int = 0
        self.state: TunnelState = TunnelState.DOWN
        self.pid: int | None = None
        self._exhausted: bool = False
        self._hosts_tried: int = 0
        self._kbps: float = 0.0
        self._total_bytes: int = 0
        self._sampler: BandwidthSampler = BandwidthSampler()

    @property
    def current_host(self) -> str:
        return self.hosts[self.current_host_idx]

    @property
    def display_host(self) -> str:
        if len(self.hosts) == 1:
            return self.hosts[0]
        return f"{self.current_host} ({self.current_host_idx + 1}/{len(self.hosts)})"

    @property
    def kbps(self) -> float | None:
        return self._kbps if self.state == TunnelState.UP else None

    @property
    def total_bytes(self) -> int | None:
        return self._total_bytes if self._total_bytes > 0 else None

    def rotate_host(self) -> None:
        self.current_host_idx = (self.current_host_idx + 1) % len(self.hosts)

    def start(self) -> None:
        PIDDIR.mkdir(parents=True, exist_ok=True)
        self._sampler.reset()
        self._exhausted = False
        self._hosts_tried = 0

        # Clean stale pidfile
        saved_pid = self._get_pid_from_file()
        if saved_pid is not None:
            try:
                os.kill(saved_pid, 0)
            except ProcessLookupError:
                self._remove_pid_file()

        self._kill_port_holder()

        log_path = PIDDIR / f"{self.port}.log"
        env = {
            **os.environ,
            "AUTOSSH_PORT": "0",
            "AUTOSSH_GATETIME": "0",
        }
        proc = subprocess.Popen(
            [
                "autossh", "-N",
                "-o", "ControlMaster=no",
                "-o", "ControlPath=none",
                "-o", "ExitOnForwardFailure=yes",
                "-o", "ServerAliveInterval=60",
                "-o", "ServerAliveCountMax=3",
                "-A",
                self.current_host,
            ],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log_path.open("a"),
            stderr=subprocess.STDOUT,
        )
        self.pid = proc.pid
        self._save_pid(proc.pid)
        self.state = TunnelState.STARTING

    def stop(self) -> None:
        if self.pid is not None:
            try:
                os.kill(self.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        self._kill_port_holder()
        self._remove_pid_file()
        self.pid = None
        self.state = TunnelState.DOWN
        self._kbps = 0.0
        self._sampler.reset()

    def refresh(self) -> None:
        port_up = self._is_port_bound()

        if port_up:
            self.state = TunnelState.UP
            ssh_pid = self._get_ssh_child_pid()
            if ssh_pid is not None:
                kbps, total = self._sampler.sample(ssh_pid)
                self._kbps = kbps
                self._total_bytes = total
            return

        # Port is not bound — check if autossh process is still alive
        pid_alive = False
        if self.pid is not None:
            try:
                os.kill(self.pid, 0)
                pid_alive = True
            except ProcessLookupError:
                pass

        if self.state == TunnelState.STARTING and pid_alive:
            # Still starting up — give it time
            return

        # Tunnel has gone down
        self._kbps = 0.0
        if self._exhausted:
            self.state = TunnelState.DOWN
            return

        if self._hosts_tried >= len(self.hosts):
            self._exhausted = True
            self.state = TunnelState.DOWN
            return

        self._hosts_tried += 1
        self.rotate_host()
        self.start()

    def _is_port_bound(self) -> bool:
        result = subprocess.run(
            ["lsof", "-ti", f"TCP:{self.port}", "-sTCP:LISTEN"],
            capture_output=True, text=True,
        )
        return bool(result.stdout.strip())

    def _get_pid_from_file(self) -> int | None:
        pidfile = PIDDIR / f"{self.port}.pid"
        if pidfile.exists():
            try:
                return int(pidfile.read_text().strip())
            except ValueError:
                return None
        return None

    def _save_pid(self, pid: int) -> None:
        (PIDDIR / f"{self.port}.pid").write_text(str(pid))

    def _remove_pid_file(self) -> None:
        pidfile = PIDDIR / f"{self.port}.pid"
        pidfile.unlink(missing_ok=True)

    def _kill_port_holder(self) -> None:
        result = subprocess.run(
            ["lsof", "-ti", f"TCP:{self.port}", "-sTCP:LISTEN"],
            capture_output=True, text=True,
        )
        holder = result.stdout.strip()
        if holder:
            try:
                os.kill(int(holder), signal.SIGTERM)
            except (ValueError, ProcessLookupError):
                pass

    def _get_ssh_child_pid(self) -> int | None:
        if self.pid is None:
            return None
        try:
            import psutil
            children = psutil.Process(self.pid).children()
            ssh_children = [c for c in children if "ssh" in c.name()]
            return ssh_children[0].pid if ssh_children else None
        except Exception:
            return None


_NETTOP_UNITS = {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}


def _nettop_to_bytes(value: str, unit: str) -> int:
    return int(float(value) * _NETTOP_UNITS.get(unit, 1))


class BandwidthSampler:
    def __init__(self) -> None:
        self._last_bytes: int | None = None
        self._last_time: float = time.monotonic()
        self._total_bytes: int = 0

    def sample(self, ssh_pid: int) -> tuple[float, int]:
        """Returns (kbps, total_bytes). Returns (0.0, total_bytes) if nettop unavailable."""
        bytes_now = self._read_nettop(ssh_pid)
        if bytes_now is None:
            return (0.0, self._total_bytes)

        if self._last_bytes is None:
            # First sample — establish baseline, no delta yet
            self._last_bytes = bytes_now
            self._last_time = time.monotonic()
            return (0.0, self._total_bytes)

        now = time.monotonic()
        delta_bytes = max(0, bytes_now - self._last_bytes)
        delta_time = now - self._last_time
        kbps = (delta_bytes / 1024) / delta_time if delta_time > 0 else 0.0
        self._total_bytes += delta_bytes
        self._last_bytes = bytes_now
        self._last_time = now
        return (kbps, self._total_bytes)

    def reset(self) -> None:
        self._last_bytes = None
        self._last_time = time.monotonic()
        self._total_bytes = 0

    def _read_nettop(self, pid: int) -> int | None:
        """Read combined bytes_in + bytes_out for pid via nettop. Returns None on failure."""
        try:
            result = subprocess.run(
                ["nettop", "-P", "-l", "1", "-J", "bytes_in,bytes_out", "-n"],
                capture_output=True, text=True, timeout=3,
            )
            for line in result.stdout.splitlines():
                # Lines look like: "ssh.12345    43 KiB    18 KiB"
                if f".{pid}" in line:
                    parts = line.split()
                    # parts: [name.pid, value_in, unit_in, value_out, unit_out]
                    if len(parts) >= 5:
                        return _nettop_to_bytes(parts[1], parts[2]) + \
                               _nettop_to_bytes(parts[3], parts[4])
        except (subprocess.TimeoutExpired, FileNotFoundError, ValueError, IndexError):
            pass
        return None
