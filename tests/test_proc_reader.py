"""ProcScope 核心解析函数单元测试与 FastAPI API / WebSocket 集成测试。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.proc_reader import (
    compute_cpu_usage,
    parse_proc_loadavg,
    parse_proc_meminfo,
    parse_proc_net_dev,
    parse_proc_net_tcp,
    parse_proc_pid_status,
    parse_proc_stat,
    parse_proc_uptime,
)


def test_parse_proc_stat_and_compute_cpu_usage() -> None:
    stat_t1 = """\
cpu  1000 50 300 8000 100 20 30 0 0 0
cpu0 500 25 150 4000 50 10 15 0 0 0
intr 123456
"""
    stat_t2 = """\
cpu  1100 50 340 8260 120 20 40 0 0 0
cpu0 550 25 170 4130 60 10 20 0 0 0
"""
    s1 = parse_proc_stat(stat_t1)
    s2 = parse_proc_stat(stat_t2)

    assert s1["user"] == 1000
    assert s1["system"] == 300
    assert s1["idle"] == 8000

    # Δuser=100, Δsys=40+10=50, Δiowait=20, Δidle=260, Δtotal=430
    usage = compute_cpu_usage(s1, s2)
    assert usage["user_pct"] == round(100 / 430 * 100, 1)
    assert usage["sys_pct"] == round(50 / 430 * 100, 1)
    assert usage["iowait_pct"] == round(20 / 430 * 100, 1)
    assert usage["idle_pct"] == round(260 / 430 * 100, 1)
    assert usage["total_pct"] == round(170 / 430 * 100, 1)


def test_compute_cpu_usage_zero_delta() -> None:
    sample = {"user": 10, "nice": 0, "system": 5, "idle": 100, "iowait": 1, "irq": 0, "softirq": 0, "steal": 0}
    usage = compute_cpu_usage(sample, sample)
    assert usage == {
        "total_pct": 0.0,
        "user_pct": 0.0,
        "sys_pct": 0.0,
        "iowait_pct": 0.0,
        "idle_pct": 100.0,
    }


def test_parse_proc_meminfo() -> None:
    meminfo = """\
MemTotal:        1024000 kB
MemFree:          102400 kB
MemAvailable:     512000 kB
Buffers:           51200 kB
Cached:           204800 kB
SReclaimable:      51200 kB
SwapTotal:       1048576 kB
SwapFree:         943718 kB
"""
    mem = parse_proc_meminfo(meminfo)
    assert mem["total_mb"] == 1000.0
    assert mem["available_mb"] == 500.0
    assert mem["used_mb"] == 500.0
    assert mem["used_pct"] == 50.0
    assert mem["free_mb"] == 100.0
    assert mem["buffers_mb"] == 50.0
    assert mem["cached_mb"] == 250.0  # Cached + SReclaimable
    assert mem["swap_total_mb"] == 1024.0
    assert mem["swap_used_mb"] == 102.4


def test_parse_proc_net_dev_excludes_loopback() -> None:
    net_dev = """\
Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo: 9999999     100    0    0    0     0          0         0  9999999     100    0    0    0     0       0          0
  ens4:  102400      50    0    0    0     0          0         0   204800      80    0    0    0     0       0          0
  eth0:   51200      20    0    0    0     0          0         0   102400      40    0    0    0     0       0          0
"""
    rx, tx = parse_proc_net_dev(net_dev)
    assert rx == 153600
    assert tx == 307200


def test_parse_proc_net_tcp_counts_states_without_exposing_addresses() -> None:
    tcp_sample = """\
  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000:0016 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 12345
   1: 0100007F:1F90 0100007F:D432 01 00000000:00000000 00:00000000 00000000  1000        0 12346
   2: 0100007F:1F90 0100007F:D433 01 00000000:00000000 00:00000000 00000000  1000        0 12347
   3: 0100007F:D434 0100007F:0050 06 00000000:00000000 03:00000200 00000000     0        0 0
   4: 00000000:01BB 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 12348
"""
    counts = parse_proc_net_tcp(tcp_sample)
    assert counts == {"LISTEN": 2, "ESTABLISHED": 2, "TIME_WAIT": 1}


def test_parse_proc_pid_status() -> None:
    status_sample = """\
Name:\tpython3
Umask:\t0022
State:\tS (sleeping)
Tgid:\t1234
Pid:\t1234
VmRSS:\t   43008 kB
Threads:\t4
"""
    info = parse_proc_pid_status(1234, status_sample)
    assert info == {
        "pid": 1234,
        "name": "python3",
        "state": "S",
        "threads": 4,
        "rss_mb": 42.0,
    }


def test_parse_uptime_and_loadavg() -> None:
    assert parse_proc_uptime("12345.67 23456.78\n") == 12345.7
    assert parse_proc_loadavg("0.15 0.22 0.18 1/142 3210\n") == {
        "1m": 0.15,
        "5m": 0.22,
        "15m": 0.18,
    }


def test_api_and_websocket_endpoints() -> None:
    with TestClient(app) as client:
        # 首页 HTML
        res_home = client.get("/")
        assert res_home.status_code == 200
        assert "ProcScope" in res_home.text

        # 静态 JS 文件
        res_js = client.get("/static/app.js")
        assert res_js.status_code == 200
        assert "connectWebSocket" in res_js.text

        # Favicon 图标与 /favicon.ico 路由
        res_fav_svg = client.get("/static/favicon.svg")
        assert res_fav_svg.status_code == 200
        res_fav_ico = client.get("/favicon.ico")
        assert res_fav_ico.status_code == 200
        assert "svg" in res_fav_ico.headers.get("content-type", "").lower()

        # 最新指标 API
        res_metrics = client.get("/api/metrics")
        assert res_metrics.status_code == 200
        data = res_metrics.json()
        for key in ("timestamp", "mode", "host", "cpu", "memory", "disk", "network", "tcp_states", "processes"):
            assert key in data

        # 历史指标 API
        res_history = client.get("/api/history")
        assert res_history.status_code == 200
        history = res_history.json()
        assert isinstance(history, list)
        assert len(history) >= 1

        # WebSocket 初始化推送
        with client.websocket_connect("/ws/metrics") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "init"
            assert "history" in msg and len(msg["history"]) >= 1
            assert "latest" in msg and "cpu" in msg["latest"]
