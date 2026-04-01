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
