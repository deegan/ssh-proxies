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
