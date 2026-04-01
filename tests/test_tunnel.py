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
