"""Linux /proc 虚拟文件系统解析与采集模块（零第三方依赖）。

核心设计理念：
在 Linux（Ubuntu）中，“一切皆文件”。内核把 CPU 时间片、内存构成、网卡流量、
TCP 连接状态和每个进程的运行信息，都以纯文本的形式暴露在 `/proc` 目录下。
本模块直接用 Python 标准库读取并解析这些文件，不依赖 `psutil`，方便计算机专业同学
对照《操作系统》和《计算机网络》课本理解底层原理。

隐私与安全边界：
- 解析 `/proc/net/tcp` 和 `/proc/net/tcp6` 时，仅统计各 TCP 状态的数量，
  绝不提取或返回任何 IP 地址与端口号。
- 解析进程信息时，仅读取 `/proc/[pid]/status` 的 Name / State / Threads / VmRSS，
  绝不读取 `/proc/[pid]/cmdline`，避免泄露命令行参数或敏感密钥。
"""

from __future__ import annotations

import collections
import datetime as dt
import os
import platform
import random
import shutil
import socket
import time
from pathlib import Path
from typing import Any

# Linux 内核 include/net/tcp_states.h 中定义的 TCP 状态十六进制编码映射
TCP_STATE_MAP: dict[str, str] = {
    "01": "ESTABLISHED",
    "02": "SYN_SENT",
    "03": "SYN_RECV",
    "04": "FIN_WAIT1",
    "05": "FIN_WAIT2",
    "06": "TIME_WAIT",
    "07": "CLOSE",
    "08": "CLOSE_WAIT",
    "09": "LAST_ACK",
    "0A": "LISTEN",
    "0B": "CLOSING",
}


def parse_proc_stat(content: str) -> dict[str, int]:
    """解析 `/proc/stat` 的汇总 `cpu ` 行。

    Linux 内核自开机以来累加的 CPU 时间片（单位：USER_HZ，通常为 10ms）：
    user nice system idle iowait irq softirq steal [guest] [guest_nice]
    """
    for line in content.splitlines():
        if line.startswith("cpu "):
            parts = line.split()
            values = [int(v) for v in parts[1:]]
            # 补齐至少 8 列，兼容精简或旧版内核输出
            while len(values) < 8:
                values.append(0)
            return {
                "user": values[0],
                "nice": values[1],
                "system": values[2],
                "idle": values[3],
                "iowait": values[4],
                "irq": values[5],
                "softirq": values[6],
                "steal": values[7],
            }
    raise ValueError("未在 /proc/stat 内容中找到汇总 cpu 行")


def compute_cpu_usage(prev: dict[str, int], curr: dict[str, int]) -> dict[str, float]:
    """根据前后两次 `/proc/stat` 采样差值计算 CPU 各状态百分比。

    因为 `/proc/stat` 记录的是累计值，单次读取没有意义，
    必须用 `Δ某状态 / Δ总时间` 才能得到这一时间窗口的真实占比。
    """
    keys = ("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal")
    deltas = {k: max(0, curr.get(k, 0) - prev.get(k, 0)) for k in keys}
    total_delta = sum(deltas.values())

    if total_delta <= 0:
        return {
            "total_pct": 0.0,
            "user_pct": 0.0,
            "sys_pct": 0.0,
            "iowait_pct": 0.0,
            "idle_pct": 100.0,
        }

    # 将 user+nice 归为用户态，system+irq+softirq+steal 归为内核/虚拟化开销
    user_delta = deltas["user"] + deltas["nice"]
    sys_delta = deltas["system"] + deltas["irq"] + deltas["softirq"] + deltas["steal"]
    iowait_delta = deltas["iowait"]
    idle_delta = deltas["idle"]

    user_pct = round(user_delta / total_delta * 100.0, 1)
    sys_pct = round(sys_delta / total_delta * 100.0, 1)
    iowait_pct = round(iowait_delta / total_delta * 100.0, 1)
    idle_pct = round(idle_delta / total_delta * 100.0, 1)
    total_pct = round((total_delta - idle_delta) / total_delta * 100.0, 1)

    return {
        "total_pct": total_pct,
        "user_pct": user_pct,
        "sys_pct": sys_pct,
        "iowait_pct": iowait_pct,
        "idle_pct": idle_pct,
    }


def parse_proc_meminfo(content: str) -> dict[str, float]:
    """解析 `/proc/meminfo`（单位均为 kB），并换算为 MB。

    Linux 内存管理的关键常识：
    内核会把空闲物理内存用于 Page Cache（文件缓存）和 Buffers（块设备缓冲），
    加速磁盘读写。这些缓存会在程序需要内存时自动释放，因此：
    实际已用内存 ≈ MemTotal - MemAvailable（而不是 MemTotal - MemFree）。
    """
    raw_kb: dict[str, int] = {}
    for line in content.splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        parts = rest.strip().split()
        if parts and parts[0].isdigit():
            raw_kb[key.strip()] = int(parts[0])

    mem_total_kb = raw_kb.get("MemTotal", 0)
    mem_free_kb = raw_kb.get("MemFree", 0)
    buffers_kb = raw_kb.get("Buffers", 0)
    cached_kb = raw_kb.get("Cached", 0) + raw_kb.get("SReclaimable", 0)

    # 若极老内核缺少 MemAvailable，则用 free + buffers + cached 近似估算
    mem_available_kb = raw_kb.get(
        "MemAvailable",
        min(mem_total_kb, mem_free_kb + buffers_kb + cached_kb),
    )
    mem_used_kb = max(0, mem_total_kb - mem_available_kb)

    swap_total_kb = raw_kb.get("SwapTotal", 0)
    swap_free_kb = raw_kb.get("SwapFree", 0)
    swap_used_kb = max(0, swap_total_kb - swap_free_kb)

    def kb_to_mb(val: int) -> float:
        return round(val / 1024.0, 1)

    used_pct = round(mem_used_kb / mem_total_kb * 100.0, 1) if mem_total_kb > 0 else 0.0
    swap_pct = round(swap_used_kb / swap_total_kb * 100.0, 1) if swap_total_kb > 0 else 0.0

    return {
        "total_mb": kb_to_mb(mem_total_kb),
        "used_mb": kb_to_mb(mem_used_kb),
        "free_mb": kb_to_mb(mem_free_kb),
        "buffers_mb": kb_to_mb(buffers_kb),
        "cached_mb": kb_to_mb(cached_kb),
        "available_mb": kb_to_mb(mem_available_kb),
        "used_pct": used_pct,
        "swap_total_mb": kb_to_mb(swap_total_kb),
        "swap_used_mb": kb_to_mb(swap_used_kb),
        "swap_pct": swap_pct,
    }


def parse_proc_net_dev(content: str) -> tuple[int, int]:
    """解析 `/proc/net/dev`，汇总除本地回环 `lo` 外所有网卡的累计收发字节数。

    返回: (rx_bytes_total, tx_bytes_total)
    """
    rx_total = 0
    tx_total = 0
    for line in content.splitlines()[2:]:  # 前两行为表头
        if ":" not in line:
            continue
        iface, data = line.split(":", 1)
        if iface.strip() == "lo":
            continue
        cols = data.split()
        if len(cols) >= 9:
            rx_total += int(cols[0])  # 第 0 列：Receive bytes
            tx_total += int(cols[8])  # 第 8 列：Transmit bytes
    return rx_total, tx_total


def parse_proc_net_tcp(content: str) -> dict[str, int]:
    """解析 `/proc/net/tcp` 或 `/proc/net/tcp6`，仅统计 TCP 连接状态分布。

    每一行第 3 列（索引 3，从 0 开始）为 `st` 状态码（两位十六进制）。
    出于隐私保护，本函数严格忽略 local_address 和 rem_address 列。
    """
    counts: dict[str, int] = {}
    for line in content.splitlines()[1:]:  # 跳过首行表头
        cols = line.split()
        if len(cols) < 4:
            continue
        state_hex = cols[3].upper()
        state_name = TCP_STATE_MAP.get(state_hex, f"UNKNOWN_{state_hex}")
        counts[state_name] = counts.get(state_name, 0) + 1
    return counts


def parse_proc_pid_status(pid: int, content: str) -> dict[str, Any] | None:
    """解析 `/proc/[pid]/status`，提取进程名、状态、线程数和物理内存占用（VmRSS）。

    VmRSS（Resident Set Size）表示该进程当前实际驻留在物理内存中的大小，
    不包含被换出到 Swap 或仅映射未访问的虚拟内存。
    """
    name = ""
    state = "?"
    threads = 1
    rss_kb = 0

    for line in content.splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        value = rest.strip()
        if key == "Name":
            name = value
        elif key == "State":
            state = value.split()[0] if value else "?"
        elif key == "Threads":
            parts = value.split()
            if parts and parts[0].isdigit():
                threads = int(parts[0])
        elif key == "VmRSS":
            parts = value.split()
            if parts and parts[0].isdigit():
                rss_kb = int(parts[0])

    if not name:
        return None

    return {
        "pid": pid,
        "name": name,
        "state": state,
        "threads": threads,
        "rss_mb": round(rss_kb / 1024.0, 1),
    }


def parse_proc_uptime(content: str) -> float:
    """解析 `/proc/uptime` 第一列：系统开机至今的秒数。"""
    parts = content.strip().split()
    if not parts:
        return 0.0
    return round(float(parts[0]), 1)


def parse_proc_loadavg(content: str) -> dict[str, float]:
    """解析 `/proc/loadavg`：1 分钟、5 分钟、15 分钟平均系统负载。"""
    parts = content.strip().split()
    if len(parts) < 3:
        return {"1m": 0.0, "5m": 0.0, "15m": 0.0}
    return {
        "1m": round(float(parts[0]), 2),
        "5m": round(float(parts[1]), 2),
        "15m": round(float(parts[2]), 2),
    }


def _read_os_pretty_name() -> str:
    """读取 `/etc/os-release` 中的系统发行版名称。"""
    os_release = Path("/etc/os-release")
    if os_release.exists():
        try:
            for line in os_release.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
        except OSError:
            pass
    return f"{platform.system()} {platform.release()}"


class ProcCollector:
    """指标采集器：在 Linux 下读取真实 `/proc`，在 Windows 或指定环境变量下进入模拟模式。"""

    def __init__(self, history_size: int = 60) -> None:
        self.mock_mode = (os.getenv("PROCSCOPE_MOCK") == "1") or (not Path("/proc/stat").exists())
        self.history: collections.deque[dict[str, Any]] = collections.deque(maxlen=history_size)

        self._prev_cpu: dict[str, int] | None = None
        self._prev_net: tuple[float, int, int] | None = None
        self._os_name = "Ubuntu 22.04.5 LTS (Demo)" if self.mock_mode else _read_os_pretty_name()
        self._hostname = "ubuntu-demo" if self.mock_mode else socket.gethostname()
        self._cpu_count = 2 if self.mock_mode else (os.cpu_count() or 1)

        # 模拟模式状态（贴合 GCP e2-micro：2 vCPU / 1024 MB 内存 / 10 GB 硬盘）
        self._mock_start = time.time() - 3600 * 14 - 23 * 60
        self._mock_cpu_user = 11.5
        self._mock_cpu_sys = 3.8
        self._mock_cpu_iowait = 1.2
        self._mock_rx_bytes = 248.0 * 1024 * 1024
        self._mock_tx_bytes = 312.0 * 1024 * 1024

        # 在真实 Linux 上预采集一次基准点，保证首次调用 collect() 就有合理的 CPU/网速值
        if not self.mock_mode:
            try:
                self._prev_cpu = parse_proc_stat(Path("/proc/stat").read_text(encoding="utf-8"))
                rx, tx = parse_proc_net_dev(Path("/proc/net/dev").read_text(encoding="utf-8"))
                self._prev_net = (time.monotonic(), rx, tx)
            except OSError:
                pass

    def collect(self) -> dict[str, Any]:
        """采集一帧完整的系统状态快照并写入历史环形缓冲区。"""
        snapshot = self._collect_mock() if self.mock_mode else self._collect_linux()
        self.history.append(snapshot)
        return snapshot

    def _collect_linux(self) -> dict[str, Any]:
        now_epoch = time.time()
        now_mono = time.monotonic()
        ts_str = dt.datetime.now().strftime("%H:%M:%S")

        # 1. CPU
        stat_text = Path("/proc/stat").read_text(encoding="utf-8")
        curr_cpu = parse_proc_stat(stat_text)
        if self._prev_cpu is None:
            cpu_usage = compute_cpu_usage(curr_cpu, curr_cpu)
        else:
            cpu_usage = compute_cpu_usage(self._prev_cpu, curr_cpu)
        self._prev_cpu = curr_cpu

        # 2. Memory
        mem_text = Path("/proc/meminfo").read_text(encoding="utf-8")
        memory = parse_proc_meminfo(mem_text)

        # 3. Disk (根分区)
        du = shutil.disk_usage("/")
        disk = {
            "total_gb": round(du.total / (1024**3), 2),
            "used_gb": round(du.used / (1024**3), 2),
            "free_gb": round(du.free / (1024**3), 2),
            "used_pct": round(du.used / du.total * 100.0, 1) if du.total > 0 else 0.0,
        }

        # 4. Network
        net_text = Path("/proc/net/dev").read_text(encoding="utf-8")
        rx_bytes, tx_bytes = parse_proc_net_dev(net_text)
        rx_kbps = 0.0
        tx_kbps = 0.0
        if self._prev_net is not None:
            prev_mono, prev_rx, prev_tx = self._prev_net
            elapsed = max(0.001, now_mono - prev_mono)
            rx_kbps = round(max(0, rx_bytes - prev_rx) / elapsed / 1024.0, 1)
            tx_kbps = round(max(0, tx_bytes - prev_tx) / elapsed / 1024.0, 1)
        self._prev_net = (now_mono, rx_bytes, tx_bytes)
        network = {
            "rx_kbps": rx_kbps,
            "tx_kbps": tx_kbps,
            "rx_total_mb": round(rx_bytes / (1024**2), 1),
            "tx_total_mb": round(tx_bytes / (1024**2), 1),
        }

        # 5. TCP 连接状态（合并 IPv4 和 IPv6，不读取 IP/端口）
        tcp_states: dict[str, int] = {}
        for tcp_path in (Path("/proc/net/tcp"), Path("/proc/net/tcp6")):
            try:
                part = parse_proc_net_tcp(tcp_path.read_text(encoding="utf-8"))
                for state_name, count in part.items():
                    tcp_states[state_name] = tcp_states.get(state_name, 0) + count
            except (FileNotFoundError, PermissionError, OSError):
                continue

        # 6. Top 10 进程物理内存占用（绝不读取 cmdline）
        processes: list[dict[str, Any]] = []
        proc_dir = Path("/proc")
        for entry in proc_dir.iterdir():
            if not entry.name.isdigit():
                continue
            status_path = entry / "status"
            try:
                info = parse_proc_pid_status(
                    int(entry.name),
                    status_path.read_text(encoding="utf-8", errors="ignore"),
                )
                if info is not None and info["rss_mb"] > 0:
                    processes.append(info)
            except (FileNotFoundError, PermissionError, OSError):
                # 进程在扫描瞬间可能已经退出或权限不足，直接跳过
                continue
        processes.sort(key=lambda item: item["rss_mb"], reverse=True)
        top_processes = processes[:10]

        # 7. Uptime & Loadavg
        try:
            uptime_sec = parse_proc_uptime(Path("/proc/uptime").read_text(encoding="utf-8"))
        except OSError:
            uptime_sec = 0.0
        try:
            load_avg = parse_proc_loadavg(Path("/proc/loadavg").read_text(encoding="utf-8"))
        except OSError:
            load_avg = {"1m": 0.0, "5m": 0.0, "15m": 0.0}

        return {
            "timestamp": ts_str,
            "epoch": round(now_epoch, 2),
            "mode": "linux",
            "host": {
                "hostname": self._hostname,
                "os_name": self._os_name,
                "cpu_count": self._cpu_count,
                "uptime_sec": uptime_sec,
                "load_avg": load_avg,
            },
            "cpu": cpu_usage,
            "memory": memory,
            "disk": disk,
            "network": network,
            "tcp_states": tcp_states,
            "processes": top_processes,
        }

    def _collect_mock(self) -> dict[str, Any]:
        """在 Windows 本地预览时生成平滑波动的 GCP e2-micro 模拟指标。"""
        now_epoch = time.time()
        ts_str = dt.datetime.now().strftime("%H:%M:%S")

        # 平滑随机游走模拟 CPU 负载
        self._mock_cpu_user = max(3.0, min(68.0, self._mock_cpu_user + random.uniform(-3.2, 3.4)))
        self._mock_cpu_sys = max(1.0, min(22.0, self._mock_cpu_sys + random.uniform(-1.2, 1.3)))
        self._mock_cpu_iowait = max(0.2, min(12.0, self._mock_cpu_iowait + random.uniform(-0.8, 0.8)))

        user_pct = round(self._mock_cpu_user, 1)
        sys_pct = round(self._mock_cpu_sys, 1)
        iowait_pct = round(self._mock_cpu_iowait, 1)
        total_pct = round(min(100.0, user_pct + sys_pct + iowait_pct), 1)
        idle_pct = round(max(0.0, 100.0 - total_pct), 1)

        # 模拟 1024 MB 物理内存 + 1024 MB Swap
        total_mb = 980.0
        used_mb = round(310.0 + random.uniform(-14.0, 18.0) + total_pct * 0.8, 1)
        buffers_mb = round(42.0 + random.uniform(-2.0, 2.0), 1)
        cached_mb = round(295.0 + random.uniform(-8.0, 8.0), 1)
        free_mb = round(max(40.0, total_mb - used_mb - buffers_mb - cached_mb), 1)
        available_mb = round(max(0.0, total_mb - used_mb), 1)
        swap_total_mb = 1024.0
        swap_used_mb = round(24.0 + random.uniform(-1.5, 1.5), 1)

        # 模拟 10 GB GCP 标准永久性磁盘
        disk = {
            "total_gb": 9.52,
            "used_gb": 3.48,
            "free_gb": 6.04,
            "used_pct": 36.6,
        }

        # 模拟网卡收发速率（KB/s）
        rx_kbps = round(max(2.0, random.uniform(8.0, 86.0) + (45.0 if random.random() > 0.8 else 0.0)), 1)
        tx_kbps = round(max(1.5, random.uniform(6.0, 62.0) + (38.0 if random.random() > 0.82 else 0.0)), 1)
        self._mock_rx_bytes += rx_kbps * 1024.0 * 2.0
        self._mock_tx_bytes += tx_kbps * 1024.0 * 2.0

        # 模拟 TCP 状态分布
        tcp_states = {
            "ESTABLISHED": random.randint(10, 22),
            "LISTEN": 7,
            "TIME_WAIT": random.randint(2, 11),
            "CLOSE_WAIT": random.randint(0, 2),
            "SYN_RECV": random.randint(0, 2),
            "FIN_WAIT2": random.randint(0, 3),
        }

        # 模拟 Top 10 进程列表（不含任何 cmdline）
        jitter = lambda base: round(max(1.0, base + random.uniform(-1.2, 1.2)), 1)
        processes = [
            {"pid": 1142, "name": "nginx", "state": "S", "threads": 4, "rss_mb": jitter(68.4)},
            {"pid": 1208, "name": "postgres", "state": "S", "threads": 8, "rss_mb": jitter(54.2)},
            {"pid": 2410, "name": "uvicorn", "state": "R", "threads": 4, "rss_mb": jitter(42.8)},
            {"pid": 318, "name": "systemd-journal", "state": "S", "threads": 1, "rss_mb": jitter(28.6)},
            {"pid": 782, "name": "dockerd", "state": "S", "threads": 10, "rss_mb": jitter(26.1)},
            {"pid": 544, "name": "containerd", "state": "S", "threads": 9, "rss_mb": jitter(24.5)},
            {"pid": 1, "name": "systemd", "state": "S", "threads": 1, "rss_mb": jitter(12.4)},
            {"pid": 825, "name": "sshd", "state": "S", "threads": 1, "rss_mb": jitter(10.8)},
            {"pid": 602, "name": "networkd-dispat", "state": "S", "threads": 1, "rss_mb": jitter(9.6)},
            {"pid": 412, "name": "systemd-resolve", "state": "S", "threads": 1, "rss_mb": jitter(8.9)},
        ]
        processes.sort(key=lambda item: item["rss_mb"], reverse=True)

        load_1m = round(max(0.05, total_pct / 100.0 * 1.4 + random.uniform(-0.04, 0.04)), 2)

        return {
            "timestamp": ts_str,
            "epoch": round(now_epoch, 2),
            "mode": "mock",
            "host": {
                "hostname": self._hostname,
                "os_name": self._os_name,
                "cpu_count": self._cpu_count,
                "uptime_sec": round(now_epoch - self._mock_start, 1),
                "load_avg": {
                    "1m": load_1m,
                    "5m": round(max(0.05, load_1m * 0.92), 2),
                    "15m": round(max(0.05, load_1m * 0.85), 2),
                },
            },
            "cpu": {
                "total_pct": total_pct,
                "user_pct": user_pct,
                "sys_pct": sys_pct,
                "iowait_pct": iowait_pct,
                "idle_pct": idle_pct,
            },
            "memory": {
                "total_mb": total_mb,
                "used_mb": used_mb,
                "free_mb": free_mb,
                "buffers_mb": buffers_mb,
                "cached_mb": cached_mb,
                "available_mb": available_mb,
                "used_pct": round(used_mb / total_mb * 100.0, 1),
                "swap_total_mb": swap_total_mb,
                "swap_used_mb": swap_used_mb,
                "swap_pct": round(swap_used_mb / swap_total_mb * 100.0, 1),
            },
            "disk": disk,
            "network": {
                "rx_kbps": rx_kbps,
                "tx_kbps": tx_kbps,
                "rx_total_mb": round(self._mock_rx_bytes / (1024**2), 1),
                "tx_total_mb": round(self._mock_tx_bytes / (1024**2), 1),
            },
            "tcp_states": tcp_states,
            "processes": processes,
        }
