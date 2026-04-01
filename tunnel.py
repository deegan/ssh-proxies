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
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def refresh(self) -> None:
        raise NotImplementedError


class BandwidthSampler:
    def __init__(self) -> None:
        self._last_bytes: int | None = None
        self._last_time: float = time.monotonic()
        self._total_bytes: int = 0

    def sample(self, ssh_pid: int) -> tuple[float, int]:
        raise NotImplementedError

    def reset(self) -> None:
        self._last_bytes = None
        self._last_time = time.monotonic()
        self._total_bytes = 0

    def _read_nettop(self, pid: int) -> int | None:
        raise NotImplementedError
