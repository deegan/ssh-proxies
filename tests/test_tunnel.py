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


# --- Process management tests ---

import signal
from unittest.mock import patch, MagicMock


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
    mock_kill.assert_called_once_with(1234, signal.SIGTERM)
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
