from __future__ import annotations
import re
import sys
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
    import tomllib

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
            print(
                f"Warning: port {port} listed in config but not found in ~/.ssh/config — skipping",
                file=sys.stderr,
            )
            continue
        result.append(all_groups[port])
    return result
