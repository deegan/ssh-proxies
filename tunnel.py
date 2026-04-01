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
