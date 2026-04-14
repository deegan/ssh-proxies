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
        Binding("r", "restart_selected", "Restart"),
        Binding("R", "restart_all", "Restart all"),
        Binding("s", "start_selected", "Start"),
        Binding("S", "start_downed", "Start downed"),
        Binding("t", "next_host", "Next host"),
        Binding("x", "stop_selected", "Stop"),
        Binding("X", "stop_all", "Stop all"),
        Binding("q", "quit", "Quit"),
        Binding("up,k", "move_up", "Up", show=False),
        Binding("down,j", "move_down", "Down", show=False),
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
        await asyncio.gather(
            *[asyncio.to_thread(t.refresh) for t in self.tunnels]
        )
        self._populate_table()
        self.title = self._summary()

    def action_restart_selected(self) -> None:
        t = self.tunnels[self._selected_idx]
        t.stop()
        t.start()
        self._populate_table()

    def action_restart_all(self) -> None:
        for t in self.tunnels:
            t.stop()
            t.start()
        self._populate_table()

    def action_start_selected(self) -> None:
        t = self.tunnels[self._selected_idx]
        if t.state == TunnelState.DOWN:
            t.start()
        self._populate_table()

    def action_start_downed(self) -> None:
        for t in self.tunnels:
            if t.state == TunnelState.DOWN:
                t.start()
        self._populate_table()

    def action_next_host(self) -> None:
        t = self.tunnels[self._selected_idx]
        if len(t.hosts) > 1:
            t.next_host()
            self._populate_table()

    def action_stop_selected(self) -> None:
        t = self.tunnels[self._selected_idx]
        t.stop()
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
