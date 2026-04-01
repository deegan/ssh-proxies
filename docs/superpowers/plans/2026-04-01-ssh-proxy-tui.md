# SSH Proxy TUI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rewrite `proxies.sh` as a Python + Textual TUI that manages SOCKS5 SSH proxy tunnels via autossh with live status, bandwidth stats, and keyboard-driven control.

**Architecture:** Three focused modules (`config.py`, `tunnel.py`, `app.py`) plus a thin `proxies.py` entry point. Config is sourced from `~/.ssh/config` (host/port groups, honoring `Include`) filtered by a TOML allowlist at `~/.config/ssh-proxies/config.toml`. Tunnel management is synchronous (autossh is a fire-and-forget background process); the Textual app runs a 1-second interval that calls `group.refresh()` in a thread executor to avoid blocking the event loop.

**Tech Stack:** Python 3.11+, Textual, psutil, pytest, pytest-asyncio, tomllib (stdlib), subprocess, asyncio

---

## File Map

| File | Responsibility |
|------|---------------|
| `proxies.py` | Entry point: dependency checks, load config, launch app |
| `config.py` | Parse `~/.ssh/config` + TOML, produce `TunnelGroupConfig` list |
| `tunnel.py` | `TunnelGroup`: autossh lifecycle, host rotation, bandwidth sampling |
| `app.py` | Textual `ProxyApp`: layout, keybindings, 1-second refresh |
| `config.toml.example` | Documented TOML example |
| `requirements.txt` | `textual`, `psutil` |
| `tests/test_config.py` | Unit tests for SSH config parsing + TOML loading |
| `tests/test_tunnel.py` | Unit tests for TunnelGroup model, rotation, process mgmt |

---

## Task 1: Project Scaffold

**Files:**
- Create: `requirements.txt`
- Create: `config.toml.example`
- Create: `proxies.py` (stub)
- Create: `config.py` (stub)
- Create: `tunnel.py` (stub)
- Create: `app.py` (stub)
- Create: `tests/__init__.py`

- [ ] **Step 1: Create `requirements.txt`**

```
textual>=0.70.0
psutil>=5.9.0
pytest>=8.0.0
pytest-asyncio>=0.23.0
```

- [ ] **Step 2: Install dependencies**

```bash
pip install -r requirements.txt
```

Expected: packages install without errors.

- [ ] **Step 3: Create `config.toml.example`**

```toml
# ~/.config/ssh-proxies/config.toml
#
# List the SOCKS5 ports you want managed as background proxies.
# Each port must have a matching Host entry with DynamicForward in ~/.ssh/config.
# Hosts sharing the same DynamicForward port form a redundancy group —
# if the active host goes down, the next one in the group is tried automatically.

ports = [10000, 10001, 10009, 10010]
```

- [ ] **Step 4: Create `tests/__init__.py`**

```python
```

(empty file)

- [ ] **Step 5: Create module stubs**

`config.py`:
```python
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TunnelGroupConfig:
    port: int
    hosts: list[str]


def parse_ssh_config(path: Path) -> list[TunnelGroupConfig]:
    raise NotImplementedError


def load_config(
    ssh_config_path: Path | None = None,
    toml_path: Path | None = None,
) -> list[TunnelGroupConfig]:
    raise NotImplementedError
```

`tunnel.py`:
```python
from __future__ import annotations
from enum import Enum

from config import TunnelGroupConfig


class TunnelState(Enum):
    UP = "up"
    DOWN = "down"
    STARTING = "starting"


class TunnelGroup:
    def __init__(self, config: TunnelGroupConfig) -> None:
        raise NotImplementedError
```

`app.py`:
```python
from __future__ import annotations
from textual.app import App, ComposeResult

from tunnel import TunnelGroup


class ProxyApp(App):
    def __init__(self, tunnels: list[TunnelGroup]) -> None:
        super().__init__()
        self.tunnels = tunnels

    def compose(self) -> ComposeResult:
        raise NotImplementedError
```

`proxies.py`:
```python
from __future__ import annotations
import sys


def main() -> None:
    raise NotImplementedError


if __name__ == "__main__":
    main()
```

- [ ] **Step 6: Verify imports work**

```bash
python -c "import config, tunnel, app; print('ok')"
```

Expected: `ok`

- [ ] **Step 7: Commit**

```bash
git add requirements.txt config.toml.example proxies.py config.py tunnel.py app.py tests/__init__.py
git commit -m "feat: project scaffold with stubs and dependencies"
```

---

## Task 2: SSH Config Parser

**Files:**
- Modify: `config.py`
- Create: `tests/test_config.py`

- [ ] **Step 1: Write failing tests**

`tests/test_config.py`:
```python
from __future__ import annotations
import textwrap
from pathlib import Path

import pytest

from config import TunnelGroupConfig, parse_ssh_config


def write_config(tmp_path: Path, content: str) -> Path:
    p = tmp_path / "config"
    p.write_text(textwrap.dedent(content))
    return p


def test_single_host_single_port(tmp_path):
    cfg = write_config(tmp_path, """
        Host jfa1-netjgs-1
            DynamicForward 10001
    """)
    result = parse_ssh_config(cfg)
    assert result == [TunnelGroupConfig(port=10001, hosts=["jfa1-netjgs-1"])]


def test_two_hosts_same_port_form_group(tmp_path):
    cfg = write_config(tmp_path, """
        Host ymer-hgd-jump-5g.int.tele2.com
            DynamicForward 10000
        Host ymer-jfa-jump-5g.int.tele2.com
            DynamicForward 10000
    """)
    result = parse_ssh_config(cfg)
    assert len(result) == 1
    assert result[0].port == 10000
    assert result[0].hosts == [
        "ymer-hgd-jump-5g.int.tele2.com",
        "ymer-jfa-jump-5g.int.tele2.com",
    ]


def test_multiple_ports(tmp_path):
    cfg = write_config(tmp_path, """
        Host host-a
            DynamicForward 10001
        Host host-b
            DynamicForward 10002
    """)
    result = parse_ssh_config(cfg)
    ports = [g.port for g in result]
    assert ports == [10001, 10002]


def test_host_without_dynamic_forward_is_ignored(tmp_path):
    cfg = write_config(tmp_path, """
        Host host-a
            HostName 10.0.0.1
        Host host-b
            DynamicForward 10001
    """)
    result = parse_ssh_config(cfg)
    assert len(result) == 1
    assert result[0].hosts == ["host-b"]


def test_wildcard_host_is_ignored(tmp_path):
    cfg = write_config(tmp_path, """
        Host *
            ServerAliveInterval 300
        Host host-b
            DynamicForward 10001
    """)
    result = parse_ssh_config(cfg)
    assert len(result) == 1


def test_glob_host_pattern_is_ignored(tmp_path):
    cfg = write_config(tmp_path, """
        Host mcore*.tele2.net
            DynamicForward 10005
        Host host-b
            DynamicForward 10001
    """)
    result = parse_ssh_config(cfg)
    assert len(result) == 1
    assert result[0].port == 10001


def test_duplicate_host_alias_same_port_is_deduplicated(tmp_path):
    cfg = write_config(tmp_path, """
        Host myhost
            DynamicForward 10001
        Host myhost
            DynamicForward 10001
    """)
    result = parse_ssh_config(cfg)
    assert result == [TunnelGroupConfig(port=10001, hosts=["myhost"])]


def test_hosts_ordered_by_appearance(tmp_path):
    cfg = write_config(tmp_path, """
        Host zzz-host
            DynamicForward 10001
        Host aaa-host
            DynamicForward 10001
    """)
    result = parse_ssh_config(cfg)
    assert result[0].hosts == ["zzz-host", "aaa-host"]


def test_include_directive_resolved(tmp_path):
    included = tmp_path / "extra_config"
    included.write_text("Host included-host\n    DynamicForward 10002\n")
    cfg = write_config(tmp_path, f"""
        Include {included}
        Host host-a
            DynamicForward 10001
    """)
    result = parse_ssh_config(cfg)
    ports = {g.port for g in result}
    assert 10001 in ports
    assert 10002 in ports


def test_empty_config(tmp_path):
    cfg = write_config(tmp_path, "")
    assert parse_ssh_config(cfg) == []
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
pytest tests/test_config.py -v
```

Expected: all tests FAIL with `NotImplementedError`.

- [ ] **Step 3: Implement `parse_ssh_config`**

`config.py`:
```python
from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TunnelGroupConfig:
    port: int
    hosts: list[str]


def _parse_file(path: Path, visited: set[Path]) -> dict[int, list[str]]:
    """Return ordered dict: port -> [host, ...] (insertion order, deduplicated)."""
    real = path.resolve()
    if real in visited:
        return {}
    visited.add(real)

    groups: dict[int, list[str]] = {}
    current_hosts: list[str] = []
    current_forward: int | None = None

    def _flush() -> None:
        if current_forward is not None and current_hosts:
            for host in current_hosts:
                if host not in groups.get(current_forward, []):
                    groups.setdefault(current_forward, []).append(host)

    try:
        text = path.read_text()
    except OSError:
        return {}

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        m_include = re.match(r"(?i)^Include\s+(.+)$", stripped)
        if m_include:
            _flush()
            current_hosts = []
            current_forward = None
            pattern = m_include.group(1).strip()
            # Expand ~ and glob
            expanded = Path(pattern).expanduser()
            for inc_path in sorted(expanded.parent.glob(expanded.name)):
                sub = _parse_file(inc_path, visited)
                for port, hosts in sub.items():
                    for h in hosts:
                        if h not in groups.get(port, []):
                            groups.setdefault(port, []).append(h)
            continue

        m_host = re.match(r"(?i)^Host\s+(.+)$", stripped)
        if m_host:
            _flush()
            raw = m_host.group(1).strip()
            # Skip wildcard/glob patterns
            if any(c in raw for c in ("*", "?")):
                current_hosts = []
                current_forward = None
            else:
                # Host line may list multiple names (space-separated)
                current_hosts = raw.split()
                current_forward = None
            continue

        m_df = re.match(r"(?i)^DynamicForward\s+(\d+)$", stripped)
        if m_df:
            current_forward = int(m_df.group(1))
            continue

    _flush()
    return groups


def parse_ssh_config(path: Path) -> list[TunnelGroupConfig]:
    groups = _parse_file(path, set())
    return [TunnelGroupConfig(port=port, hosts=hosts) for port, hosts in groups.items()]


def load_config(
    ssh_config_path: Path | None = None,
    toml_path: Path | None = None,
) -> list[TunnelGroupConfig]:
    raise NotImplementedError
```

- [ ] **Step 4: Run tests to confirm they pass**

```bash
pytest tests/test_config.py -v
```

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add config.py tests/test_config.py
git commit -m "feat: SSH config parser with Include support and DynamicForward grouping"
```

---

## Task 3: TOML Config Loader

**Files:**
- Modify: `config.py`
- Modify: `tests/test_config.py`

- [ ] **Step 1: Add failing tests**

Append to `tests/test_config.py`:
```python
import tomllib

from config import load_config


def write_toml(tmp_path: Path, ports: list[int]) -> Path:
    p = tmp_path / "config.toml"
    p.write_text(f"ports = {ports}\n")
    return p


def test_load_config_filters_to_toml_ports(tmp_path):
    ssh_cfg = write_config(tmp_path, """
        Host host-a
            DynamicForward 10001
        Host host-b
            DynamicForward 10002
        Host host-c
            DynamicForward 10003
    """)
    toml = write_toml(tmp_path, [10001, 10003])
    result = load_config(ssh_config_path=ssh_cfg, toml_path=toml)
    assert [g.port for g in result] == [10001, 10003]


def test_load_config_port_in_toml_not_in_ssh_config_is_skipped(tmp_path, capsys):
    ssh_cfg = write_config(tmp_path, """
        Host host-a
            DynamicForward 10001
    """)
    toml = write_toml(tmp_path, [10001, 9999])
    result = load_config(ssh_config_path=ssh_cfg, toml_path=toml)
    assert [g.port for g in result] == [10001]
    captured = capsys.readouterr()
    assert "9999" in captured.err


def test_load_config_missing_toml_raises_system_exit(tmp_path):
    ssh_cfg = write_config(tmp_path, "")
    with pytest.raises(SystemExit):
        load_config(ssh_config_path=ssh_cfg, toml_path=tmp_path / "missing.toml")


def test_load_config_preserves_host_order(tmp_path):
    ssh_cfg = write_config(tmp_path, """
        Host first-host
            DynamicForward 10000
        Host second-host
            DynamicForward 10000
    """)
    toml = write_toml(tmp_path, [10000])
    result = load_config(ssh_config_path=ssh_cfg, toml_path=toml)
    assert result[0].hosts == ["first-host", "second-host"]
```

- [ ] **Step 2: Run new tests to confirm they fail**

```bash
pytest tests/test_config.py::test_load_config_filters_to_toml_ports tests/test_config.py::test_load_config_port_in_toml_not_in_ssh_config_is_skipped tests/test_config.py::test_load_config_missing_toml_raises_system_exit tests/test_config.py::test_load_config_preserves_host_order -v
```

Expected: all FAIL with `NotImplementedError`.

- [ ] **Step 3: Implement `load_config`**

Replace the `load_config` stub in `config.py`:
```python
import sys
import tomllib


def load_config(
    ssh_config_path: Path | None = None,
    toml_path: Path | None = None,
) -> list[TunnelGroupConfig]:
    if ssh_config_path is None:
        ssh_config_path = Path.home() / ".ssh" / "config"
    if toml_path is None:
        toml_path = Path.home() / ".config" / "ssh-proxies" / "config.toml"

    if not toml_path.exists():
        print(
            f"Error: config file not found: {toml_path}\n"
            f"Create it using config.toml.example as a template.",
            file=sys.stderr,
        )
        sys.exit(1)

    with toml_path.open("rb") as f:
        data = tomllib.load(f)
    allowed_ports: list[int] = data.get("ports", [])

    all_groups = {g.port: g for g in parse_ssh_config(ssh_config_path)}

    result: list[TunnelGroupConfig] = []
    for port in allowed_ports:
        if port not in all_groups:
            print(f"Warning: port {port} listed in config but not found in ~/.ssh/config — skipping", file=sys.stderr)
            continue
        result.append(all_groups[port])
    return result
```

- [ ] **Step 4: Run all config tests**

```bash
pytest tests/test_config.py -v
```

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add config.py tests/test_config.py
git commit -m "feat: TOML config loader with port allowlist filtering"
```

---

## Task 4: TunnelGroup Model

**Files:**
- Modify: `tunnel.py`
- Create: `tests/test_tunnel.py`

- [ ] **Step 1: Write failing tests**

`tests/test_tunnel.py`:
```python
from __future__ import annotations
import pytest
from config import TunnelGroupConfig
from tunnel import TunnelGroup, TunnelState


def make_group(hosts: list[str], port: int = 10001) -> TunnelGroup:
    return TunnelGroup(TunnelGroupConfig(port=port, hosts=hosts))


def test_initial_state_is_down():
    g = make_group(["host-a"])
    assert g.state == TunnelState.DOWN


def test_current_host_returns_first_host():
    g = make_group(["host-a", "host-b"])
    assert g.current_host == "host-a"


def test_display_host_single_host_no_index():
    g = make_group(["host-a"])
    assert g.display_host == "host-a"


def test_display_host_multi_host_shows_index():
    g = make_group(["host-a", "host-b"])
    assert g.display_host == "host-a (1/2)"


def test_rotate_host_advances_index():
    g = make_group(["host-a", "host-b", "host-c"])
    g.rotate_host()
    assert g.current_host == "host-b"
    assert g.display_host == "host-b (2/3)"


def test_rotate_host_wraps_around():
    g = make_group(["host-a", "host-b"])
    g.rotate_host()
    g.rotate_host()
    assert g.current_host == "host-a"


def test_kbps_is_none_when_down():
    g = make_group(["host-a"])
    g.state = TunnelState.DOWN
    assert g.kbps is None


def test_total_bytes_is_none_when_zero():
    g = make_group(["host-a"])
    assert g.total_bytes is None


def test_exhausted_flag_starts_false():
    g = make_group(["host-a", "host-b"])
    assert g._exhausted is False
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
pytest tests/test_tunnel.py -v
```

Expected: all FAIL (NotImplementedError or AttributeError).

- [ ] **Step 3: Implement TunnelGroup model**

`tunnel.py`:
```python
from __future__ import annotations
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

    def sample(self, ssh_pid: int) -> tuple[float, int]:
        raise NotImplementedError

    def reset(self) -> None:
        self._last_bytes = None
        self._last_time = time.monotonic()

    def _read_nettop(self, pid: int) -> int | None:
        raise NotImplementedError
```

- [ ] **Step 4: Run tests**

```bash
pytest tests/test_tunnel.py -v
```

Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add tunnel.py tests/test_tunnel.py
git commit -m "feat: TunnelGroup model with host rotation and state properties"
```

---

## Task 5: Process Management

**Files:**
- Modify: `tunnel.py`
- Modify: `tests/test_tunnel.py`

- [ ] **Step 1: Add failing tests**

Append to `tests/test_tunnel.py`:
```python
from unittest.mock import patch, MagicMock, call
import subprocess
import os


def test_start_launches_autossh(tmp_path):
    g = make_group(["host-a"])
    with patch("tunnel.PIDDIR", tmp_path), \
         patch("tunnel.subprocess.Popen") as mock_popen, \
         patch("tunnel.TunnelGroup._kill_port_holder"):
        mock_proc = MagicMock()
        mock_proc.pid = 1234
        mock_popen.return_value = mock_proc
        g.start()
    mock_popen.assert_called_once()
    args = mock_popen.call_args[0][0]
    assert args[0] == "autossh"
    assert "host-a" in args
    assert g.pid == 1234
    assert g.state == TunnelState.STARTING


def test_start_writes_pidfile(tmp_path):
    g = make_group(["host-a"], port=10001)
    with patch("tunnel.PIDDIR", tmp_path), \
         patch("tunnel.subprocess.Popen") as mock_popen, \
         patch("tunnel.TunnelGroup._kill_port_holder"):
        mock_proc = MagicMock()
        mock_proc.pid = 9999
        mock_popen.return_value = mock_proc
        g.start()
    pidfile = tmp_path / "10001.pid"
    assert pidfile.read_text().strip() == "9999"


def test_start_cleans_stale_pidfile(tmp_path):
    pidfile = tmp_path / "10001.pid"
    pidfile.write_text("99999")  # PID that doesn't exist
    g = make_group(["host-a"], port=10001)
    with patch("tunnel.PIDDIR", tmp_path), \
         patch("tunnel.subprocess.Popen") as mock_popen, \
         patch("tunnel.TunnelGroup._kill_port_holder"):
        mock_proc = MagicMock()
        mock_proc.pid = 1234
        mock_popen.return_value = mock_proc
        g.start()
    # Should have started fresh (no error raised)
    assert g.pid == 1234


def test_stop_kills_pid_and_removes_pidfile(tmp_path):
    pidfile = tmp_path / "10001.pid"
    pidfile.write_text("1234")
    g = make_group(["host-a"], port=10001)
    g.pid = 1234
    g.state = TunnelState.UP
    with patch("tunnel.PIDDIR", tmp_path), \
         patch("tunnel.os.kill") as mock_kill, \
         patch("tunnel.TunnelGroup._kill_port_holder"):
        g.stop()
    mock_kill.assert_called_once_with(1234, 15)  # SIGTERM
    assert not pidfile.exists()
    assert g.state == TunnelState.DOWN
    assert g.pid is None


def test_is_port_bound_returns_true_when_pid_found():
    g = make_group(["host-a"], port=10001)
    with patch("tunnel.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(stdout="4567\n", returncode=0)
        assert g._is_port_bound() is True


def test_is_port_bound_returns_false_when_no_output():
    g = make_group(["host-a"], port=10001)
    with patch("tunnel.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(stdout="", returncode=1)
        assert g._is_port_bound() is False
```

- [ ] **Step 2: Run new tests to confirm they fail**

```bash
pytest tests/test_tunnel.py::test_start_launches_autossh tests/test_tunnel.py::test_start_writes_pidfile tests/test_tunnel.py::test_start_cleans_stale_pidfile tests/test_tunnel.py::test_stop_kills_pid_and_removes_pidfile tests/test_tunnel.py::test_is_port_bound_returns_true_when_pid_found tests/test_tunnel.py::test_is_port_bound_returns_false_when_no_output -v
```

Expected: all FAIL with `NotImplementedError`.

- [ ] **Step 3: Implement process management in `tunnel.py`**

Add these imports at the top of `tunnel.py`:
```python
import os
import subprocess
import signal
```

Replace the `start`, `stop`, `_is_port_bound` stubs and add helpers:
```python
    def start(self) -> None:
        PIDDIR.mkdir(parents=True, exist_ok=True)
        self._sampler.reset()
        self._exhausted = False
        self._hosts_tried = 0

        # Clean stale pidfile
        saved_pid = self._get_pid_from_file()
        if saved_pid is not None:
            try:
                os.kill(saved_pid, 0)  # check if alive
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
```

- [ ] **Step 4: Run all tunnel tests**

```bash
pytest tests/test_tunnel.py -v
```

Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add tunnel.py tests/test_tunnel.py
git commit -m "feat: TunnelGroup start/stop with autossh process management and pidfiles"
```

---

## Task 6: Host Rotation & Refresh Loop

**Files:**
- Modify: `tunnel.py`
- Modify: `tests/test_tunnel.py`

- [ ] **Step 1: Add failing tests**

Append to `tests/test_tunnel.py`:
```python
def test_refresh_marks_up_when_port_bound():
    g = make_group(["host-a"])
    g.state = TunnelState.STARTING
    g.pid = 1234
    with patch.object(g, "_is_port_bound", return_value=True), \
         patch.object(g._sampler, "sample", return_value=(50.0, 1024)):
        g.refresh()
    assert g.state == TunnelState.UP
    assert g._kbps == 50.0


def test_refresh_when_down_triggers_rotate_and_restart():
    g = make_group(["host-a", "host-b"])
    g.state = TunnelState.UP
    g.pid = 1234
    with patch.object(g, "_is_port_bound", return_value=False), \
         patch.object(g, "start") as mock_start:
        # pid is dead
        with patch("tunnel.os.kill", side_effect=ProcessLookupError):
            g.refresh()
    assert g.current_host == "host-b"
    mock_start.assert_called_once()


def test_refresh_exhausted_after_all_hosts_tried():
    g = make_group(["host-a", "host-b"])
    g.state = TunnelState.UP
    g.pid = 1234
    g._hosts_tried = 2  # already tried all hosts

    with patch.object(g, "_is_port_bound", return_value=False), \
         patch("tunnel.os.kill", side_effect=ProcessLookupError), \
         patch.object(g, "start") as mock_start:
        g.refresh()

    assert g._exhausted is True
    mock_start.assert_not_called()
    assert g.state == TunnelState.DOWN


def test_refresh_exhausted_flag_reset_on_manual_start():
    g = make_group(["host-a", "host-b"], port=10001)
    g._exhausted = True
    with patch("tunnel.PIDDIR", __import__("pathlib").Path("/tmp/test_proxies_10001")), \
         patch("tunnel.subprocess.Popen") as mock_popen, \
         patch("tunnel.TunnelGroup._kill_port_holder"):
        mock_proc = MagicMock()
        mock_proc.pid = 1234
        mock_popen.return_value = mock_proc
        g.start()
    assert g._exhausted is False
```

- [ ] **Step 2: Run new tests to confirm they fail**

```bash
pytest tests/test_tunnel.py::test_refresh_marks_up_when_port_bound tests/test_tunnel.py::test_refresh_when_down_triggers_rotate_and_restart tests/test_tunnel.py::test_refresh_exhausted_after_all_hosts_tried tests/test_tunnel.py::test_refresh_exhausted_flag_reset_on_manual_start -v
```

Expected: all FAIL.

- [ ] **Step 3: Implement `refresh` in `tunnel.py`**

Replace the `refresh` stub:
```python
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
```

- [ ] **Step 4: Run all tunnel tests**

```bash
pytest tests/test_tunnel.py -v
```

Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add tunnel.py tests/test_tunnel.py
git commit -m "feat: host rotation on failure with exhaustion detection"
```

---

## Task 7: Bandwidth Sampler

**Files:**
- Modify: `tunnel.py`
- Modify: `tests/test_tunnel.py`

- [ ] **Step 1: Add failing tests**

Append to `tests/test_tunnel.py`:
```python
from tunnel import BandwidthSampler


def test_sampler_returns_zero_kbps_on_first_call():
    sampler = BandwidthSampler()
    with patch("tunnel.BandwidthSampler._read_nettop", return_value=1024):
        kbps, total = sampler.sample(1234)
    # First call: no delta yet, kbps is 0, total starts accumulating
    assert kbps == 0.0
    assert total == 0


def test_sampler_calculates_kbps_on_second_call():
    sampler = BandwidthSampler()
    with patch("tunnel.BandwidthSampler._read_nettop", return_value=0):
        sampler.sample(1234)  # first call: baseline

    with patch("tunnel.BandwidthSampler._read_nettop", return_value=2048), \
         patch("tunnel.time.monotonic", return_value=sampler._last_time + 1.0):
        kbps, total = sampler.sample(1234)

    assert kbps == pytest.approx(2.0, rel=0.01)  # 2048 bytes / 1024 / 1s = 2.0 KB/s
    assert total == 2048


def test_sampler_accumulates_total_across_calls():
    sampler = BandwidthSampler()
    with patch("tunnel.BandwidthSampler._read_nettop", return_value=0):
        sampler.sample(1234)
    with patch("tunnel.BandwidthSampler._read_nettop", return_value=1024), \
         patch("tunnel.time.monotonic", return_value=sampler._last_time + 1.0):
        sampler.sample(1234)
    with patch("tunnel.BandwidthSampler._read_nettop", return_value=2048), \
         patch("tunnel.time.monotonic", return_value=sampler._last_time + 1.0):
        _, total = sampler.sample(1234)
    assert total == 2048


def test_sampler_returns_zero_when_nettop_unavailable():
    sampler = BandwidthSampler()
    with patch("tunnel.BandwidthSampler._read_nettop", return_value=None):
        kbps, total = sampler.sample(1234)
    assert kbps == 0.0
    assert total == 0


def test_sampler_reset_clears_state():
    sampler = BandwidthSampler()
    with patch("tunnel.BandwidthSampler._read_nettop", return_value=0):
        sampler.sample(1234)
    with patch("tunnel.BandwidthSampler._read_nettop", return_value=4096), \
         patch("tunnel.time.monotonic", return_value=sampler._last_time + 1.0):
        sampler.sample(1234)
    sampler.reset()
    assert sampler._last_bytes is None
    assert sampler._total_bytes == 0
```

- [ ] **Step 2: Run new tests to confirm they fail**

```bash
pytest tests/test_tunnel.py::test_sampler_returns_zero_kbps_on_first_call tests/test_tunnel.py::test_sampler_calculates_kbps_on_second_call tests/test_tunnel.py::test_sampler_accumulates_total_across_calls tests/test_tunnel.py::test_sampler_returns_zero_when_nettop_unavailable tests/test_tunnel.py::test_sampler_reset_clears_state -v
```

Expected: all FAIL.

- [ ] **Step 3: Implement `BandwidthSampler`**

Replace the `BandwidthSampler` class in `tunnel.py`:
```python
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
                ["nettop", "-P", "-L", "1", "-J", "bytes_in,bytes_out", "-n"],
                capture_output=True, text=True, timeout=3,
            )
            for line in result.stdout.splitlines():
                # Lines look like: "ssh.12345       1024    2048"
                if f".{pid}" in line:
                    parts = line.split()
                    if len(parts) >= 3:
                        return int(parts[1]) + int(parts[2])
        except (subprocess.TimeoutExpired, FileNotFoundError, ValueError, IndexError):
            pass
        return None
```

- [ ] **Step 4: Run all tunnel tests**

```bash
pytest tests/test_tunnel.py -v
```

Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add tunnel.py tests/test_tunnel.py
git commit -m "feat: bandwidth sampler using nettop with KB/s and total bytes accumulation"
```

---

## Task 8: Textual App Scaffold

**Files:**
- Modify: `app.py`

- [ ] **Step 1: Implement the static app layout**

`app.py`:
```python
from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import DataTable, Footer, Header

from tunnel import TunnelGroup, TunnelState

CSS = """
Screen {
    background: #1a1a2e;
}

DataTable {
    background: #1a1a2e;
    color: #cccccc;
    height: 1fr;
}

DataTable > .datatable--cursor {
    background: #0d2a3a;
    color: #ffffff;
}

DataTable > .datatable--header {
    background: #1a1a2e;
    color: #555555;
    text-style: none;
}
"""

COLUMNS = ("", "HOST", "PORT", "STATUS", "KB/S", "TOTAL")


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 ** 2:
        return f"{n / 1024:.0f} KB"
    if n < 1024 ** 3:
        return f"{n / 1024 ** 2:.1f} MB"
    return f"{n / 1024 ** 3:.2f} GB"


def _row_for(tunnel: TunnelGroup, selected: bool) -> tuple[str, ...]:
    arrow = "▶" if selected else " "
    host = tunnel.display_host
    port = f":{tunnel.port}"
    if tunnel.state == TunnelState.UP:
        status = "● UP"
        kbps = f"{tunnel._kbps:.0f} KB/s" if tunnel.kbps is not None else "—"
        total = _fmt_bytes(tunnel._total_bytes) if tunnel.total_bytes is not None else "—"
    else:
        status = "● DOWN" if tunnel.state == TunnelState.DOWN else "● STARTING"
        kbps = "—"
        total = "—"
    return (arrow, host, port, status, kbps, total)


class ProxyApp(App):
    CSS = CSS

    BINDINGS = [
        Binding("r", "restart_all", "Restart all"),
        Binding("s", "start_downed", "Start downed"),
        Binding("x", "stop_all", "Stop all"),
        Binding("q", "quit", "Quit"),
        Binding("up,k", "move_up", "Up", show=False),
        Binding("down,j", "move_down", "Down", show=False),
        Binding("enter", "restart_selected", "Restart selected"),
    ]

    def __init__(self, tunnels: list[TunnelGroup]) -> None:
        super().__init__()
        self.tunnels = tunnels
        self._selected_idx: int = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield DataTable(show_cursor=False)
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.add_columns(*COLUMNS)
        self._populate_table()
        self.title = self._summary()

    def _summary(self) -> str:
        up = sum(1 for t in self.tunnels if t.state == TunnelState.UP)
        down = len(self.tunnels) - up
        return f"SSH Proxy Monitor  —  {up} up · {down} down"

    def _populate_table(self) -> None:
        table = self.query_one(DataTable)
        table.clear()
        for i, tunnel in enumerate(self.tunnels):
            table.add_row(*_row_for(tunnel, selected=(i == self._selected_idx)))
```

- [ ] **Step 2: Smoke test — run app with static dummy data**

```python
# paste into a temp file: /tmp/smoke.py
import sys
sys.path.insert(0, ".")
from config import TunnelGroupConfig
from tunnel import TunnelGroup, TunnelState
from app import ProxyApp

t1 = TunnelGroup(TunnelGroupConfig(port=10010, hosts=["ymer-jfa-jump-1", "ymer-hgd-jump-1"]))
t1.state = TunnelState.UP
t2 = TunnelGroup(TunnelGroupConfig(port=10001, hosts=["jfa1-netjgs-1"]))
t2.state = TunnelState.DOWN

ProxyApp([t1, t2]).run()
```

```bash
python /tmp/smoke.py
```

Expected: TUI renders with two rows, `▶` on first row, `● UP` and `● DOWN` status. Press `q` to quit.

- [ ] **Step 3: Commit**

```bash
git add app.py
git commit -m "feat: Textual app scaffold with DataTable layout and static data rendering"
```

---

## Task 9: Live Refresh + Keybinding Actions

**Files:**
- Modify: `app.py`

- [ ] **Step 1: Add live refresh and all actions**

Replace `app.py` with the full implementation:
```python
from __future__ import annotations
import asyncio

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import DataTable, Footer, Header

from tunnel import TunnelGroup, TunnelState

CSS = """
Screen {
    background: #1a1a2e;
}

DataTable {
    background: #1a1a2e;
    color: #cccccc;
    height: 1fr;
}

DataTable > .datatable--cursor {
    background: #0d2a3a;
    color: #ffffff;
}

DataTable > .datatable--header {
    background: #1a1a2e;
    color: #555555;
    text-style: none;
}
"""

COLUMNS = ("", "HOST", "PORT", "STATUS", "KB/S", "TOTAL")


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 ** 2:
        return f"{n / 1024:.0f} KB"
    if n < 1024 ** 3:
        return f"{n / 1024 ** 2:.1f} MB"
    return f"{n / 1024 ** 3:.2f} GB"


def _row_for(tunnel: TunnelGroup, selected: bool) -> tuple[str, ...]:
    arrow = "▶" if selected else " "
    host = tunnel.display_host
    port = f":{tunnel.port}"
    if tunnel.state == TunnelState.UP:
        status = "● UP"
        kbps = f"{tunnel._kbps:.0f} KB/s" if tunnel.kbps is not None else "—"
        total = _fmt_bytes(tunnel._total_bytes) if tunnel.total_bytes is not None else "—"
    elif tunnel.state == TunnelState.STARTING:
        status = "● STARTING"
        kbps = "—"
        total = "—"
    else:
        status = "● DOWN"
        kbps = "—"
        total = "—"
    return (arrow, host, port, status, kbps, total)


class ProxyApp(App):
    CSS = CSS

    BINDINGS = [
        Binding("r", "restart_all", "Restart all"),
        Binding("s", "start_downed", "Start downed"),
        Binding("x", "stop_all", "Stop all"),
        Binding("q", "quit", "Quit"),
        Binding("up,k", "move_up", "Up", show=False),
        Binding("down,j", "move_down", "Down", show=False),
        Binding("enter", "restart_selected", "Restart selected"),
    ]

    def __init__(self, tunnels: list[TunnelGroup]) -> None:
        super().__init__()
        self.tunnels = tunnels
        self._selected_idx: int = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield DataTable(show_cursor=False)
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.add_columns(*COLUMNS)
        self._populate_table()
        self.title = self._summary()
        self.set_interval(1.0, self._refresh_all)

    def _summary(self) -> str:
        up = sum(1 for t in self.tunnels if t.state == TunnelState.UP)
        down = len(self.tunnels) - up
        return f"SSH Proxy Monitor  —  {up} up · {down} down"

    def _populate_table(self) -> None:
        table = self.query_one(DataTable)
        table.clear()
        for i, tunnel in enumerate(self.tunnels):
            table.add_row(*_row_for(tunnel, selected=(i == self._selected_idx)))

    async def _refresh_all(self) -> None:
        loop = asyncio.get_event_loop()
        await asyncio.gather(
            *[loop.run_in_executor(None, t.refresh) for t in self.tunnels]
        )
        self._populate_table()
        self.title = self._summary()

    def action_restart_all(self) -> None:
        for t in self.tunnels:
            t.stop()
            t.start()
        self._populate_table()

    def action_start_downed(self) -> None:
        for t in self.tunnels:
            if t.state == TunnelState.DOWN:
                t.start()
        self._populate_table()

    def action_stop_all(self) -> None:
        for t in self.tunnels:
            t.stop()
        self._populate_table()

    def action_move_up(self) -> None:
        if self._selected_idx > 0:
            self._selected_idx -= 1
            self._populate_table()

    def action_move_down(self) -> None:
        if self._selected_idx < len(self.tunnels) - 1:
            self._selected_idx += 1
            self._populate_table()

    def action_restart_selected(self) -> None:
        t = self.tunnels[self._selected_idx]
        t.stop()
        t.start()
        self._populate_table()
```

- [ ] **Step 2: Run smoke test with live tunnels**

```bash
python /tmp/smoke.py
```

Expected: TUI renders. Press `j`/`k` or arrows to move selection. `▶` tracks. Press `q` to quit.

- [ ] **Step 3: Commit**

```bash
git add app.py
git commit -m "feat: live 1-second refresh loop and all keybinding actions"
```

---

## Task 10: Entry Point & Integration

**Files:**
- Modify: `proxies.py`

- [ ] **Step 1: Implement `proxies.py`**

```python
from __future__ import annotations
import shutil
import sys
from pathlib import Path

from config import load_config
from tunnel import TunnelGroup
from app import ProxyApp


def main() -> None:
    if not shutil.which("autossh"):
        print("Error: autossh not found. Install with: brew install autossh", file=sys.stderr)
        sys.exit(1)

    configs = load_config()
    if not configs:
        print("No tunnel groups configured. Check your config.toml and ~/.ssh/config.", file=sys.stderr)
        sys.exit(1)

    tunnels = [TunnelGroup(cfg) for cfg in configs]

    # Start all tunnels before entering the TUI
    for t in tunnels:
        t.start()

    ProxyApp(tunnels).run()
    # Tunnels keep running after TUI exits (autossh processes are independent)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Set up your config file**

```bash
mkdir -p ~/.config/ssh-proxies
cp config.toml.example ~/.config/ssh-proxies/config.toml
# Edit the ports list to match what you want managed:
# ports = [10000, 10001, 10009, 10010]
```

- [ ] **Step 3: Run the full app**

```bash
python proxies.py
```

Expected: TUI launches, tunnels start (autossh processes spawn), status shows `● STARTING` then `● UP` within a few seconds as connections establish. `j`/`k` move selection, `r` restarts all, `q` quits leaving tunnels running.

- [ ] **Step 4: Run full test suite**

```bash
pytest tests/ -v
```

Expected: all tests PASS.

- [ ] **Step 5: Final commit**

```bash
git add proxies.py
git commit -m "feat: entry point with autossh check, config loading, and tunnel startup"
```

---

## Self-Review Notes

**Spec coverage check:**
- ✅ Python + Textual TUI
- ✅ Reads `~/.ssh/config` with `Include` support
- ✅ TOML allowlist at `~/.config/ssh-proxies/config.toml`
- ✅ Redundancy groups (hosts sharing same port)
- ✅ Host rotation on failure, exhaustion detection
- ✅ Compact table layout with `▶` + blue highlight on selected row
- ✅ Per-tunnel status: UP / DOWN / STARTING
- ✅ Bandwidth: KB/s + total via nettop → BandwidthSampler
- ✅ Keybindings: r, s, x, q, j, k, ↑, ↓, enter
- ✅ autossh env vars: AUTOSSH_PORT=0, AUTOSSH_GATETIME=0
- ✅ SSH options: ControlMaster=no, ExitOnForwardFailure=yes, ServerAlive*
- ✅ Stale pidfile handling
- ✅ Stale port-holder cleanup
- ✅ `autossh` not in PATH → exit with message
- ✅ Missing TOML → exit with message
- ✅ Port in TOML but not in ssh config → warning + skip
- ✅ All hosts exhausted → stop rotating, await manual restart
- ✅ `q` quits TUI, leaves autossh running
- ✅ Python 3.11+ (tomllib)
