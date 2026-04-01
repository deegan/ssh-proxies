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


# --- Host rotation & refresh tests ---

def test_refresh_marks_up_when_port_bound():
    g = make_group(["host-a"])
    g.state = TunnelState.STARTING
    g.pid = 1234
    with patch.object(g, "_is_port_bound", return_value=True), \
         patch.object(g, "_get_ssh_child_pid", return_value=5678), \
         patch.object(g._sampler, "sample", return_value=(50.0, 1024)):
        g.refresh()
    assert g.state == TunnelState.UP
    assert g._kbps == 50.0


def test_refresh_when_down_triggers_rotate_and_restart():
    g = make_group(["host-a", "host-b"])
    g.state = TunnelState.UP
    g.pid = 1234
    with patch.object(g, "_is_port_bound", return_value=False), \
         patch.object(g, "start") as mock_start, \
         patch("tunnel.os.kill", side_effect=ProcessLookupError):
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


def test_refresh_exhausted_flag_reset_on_manual_start(tmp_path):  # noqa: F811
    g = make_group(["host-a", "host-b"], port=10001)
    g._exhausted = True
    with patch("tunnel.PIDDIR", tmp_path), \
         patch("tunnel.subprocess.Popen") as mock_popen, \
         patch("tunnel.TunnelGroup._kill_port_holder"):
        mock_proc = MagicMock()
        mock_proc.pid = 1234
        mock_popen.return_value = mock_proc
        g.start()
    assert g._exhausted is False


# --- Bandwidth sampler tests ---

from tunnel import BandwidthSampler


def test_sampler_returns_zero_kbps_on_first_call():
    sampler = BandwidthSampler()
    with patch.object(sampler, "_read_nettop", return_value=1024):
        kbps, total = sampler.sample(1234)
    assert kbps == 0.0
    assert total == 0


def test_sampler_calculates_kbps_on_second_call():
    sampler = BandwidthSampler()
    with patch.object(sampler, "_read_nettop", return_value=0):
        sampler.sample(1234)  # baseline

    first_time = sampler._last_time
    with patch.object(sampler, "_read_nettop", return_value=2048), \
         patch("tunnel.time.monotonic", return_value=first_time + 1.0):
        kbps, total = sampler.sample(1234)

    assert kbps == pytest.approx(2.0, rel=0.01)
    assert total == 2048


def test_sampler_accumulates_total_across_calls():
    sampler = BandwidthSampler()
    with patch.object(sampler, "_read_nettop", return_value=0):
        sampler.sample(1234)
    t1 = sampler._last_time
    with patch.object(sampler, "_read_nettop", return_value=1024), \
         patch("tunnel.time.monotonic", return_value=t1 + 1.0):
        sampler.sample(1234)
    t2 = sampler._last_time
    with patch.object(sampler, "_read_nettop", return_value=2048), \
         patch("tunnel.time.monotonic", return_value=t2 + 1.0):
        _, total = sampler.sample(1234)
    assert total == 2048


def test_sampler_returns_zero_when_nettop_unavailable():
    sampler = BandwidthSampler()
    with patch.object(sampler, "_read_nettop", return_value=None):
        kbps, total = sampler.sample(1234)
    assert kbps == 0.0
    assert total == 0


def test_sampler_reset_clears_state():
    sampler = BandwidthSampler()
    with patch.object(sampler, "_read_nettop", return_value=0):
        sampler.sample(1234)
    t1 = sampler._last_time
    with patch.object(sampler, "_read_nettop", return_value=4096), \
         patch("tunnel.time.monotonic", return_value=t1 + 1.0):
        sampler.sample(1234)
    sampler.reset()
    assert sampler._last_bytes is None
    assert sampler._total_bytes == 0
