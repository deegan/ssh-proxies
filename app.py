from __future__ import annotations
from textual.app import App, ComposeResult

from tunnel import TunnelGroup


class ProxyApp(App):
    def __init__(self, tunnels: list[TunnelGroup]) -> None:
        super().__init__()
        self.tunnels = tunnels

    def compose(self) -> ComposeResult:
        raise NotImplementedError
