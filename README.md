<div align="center">

# ProcScope

**A lightweight, zero-`psutil` real-time Linux `/proc` kernel observability dashboard.**

English | [简体中文](README.zh-CN.md)

[![CI](https://github.com/Gandlfian/procscope/actions/workflows/ci.yml/badge.svg)](https://github.com/Gandlfian/procscope/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3b82f6?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-WebSocket-10b981?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Zero psutil](https://img.shields.io/badge/psutil-zero%20dependency-a855f7)](#proc-kernel-interface-mapping)
[![License: MIT](https://img.shields.io/badge/License-MIT-fafafa)](LICENSE)

</div>

---

![ProcScope Dashboard](docs/dashboard-overview.png)

## Why ProcScope?

Most server monitors hide Linux internals behind heavy agents, databases, or third-party C extensions. **ProcScope** reads the Linux kernel virtual filesystem (`/proc`) directly with **pure Python standard library** and streams live metrics over WebSocket to a clean, low-noise observability UI built with ECharts.

It is designed both as a **ready-to-deploy lightweight monitor for 1 GB RAM cloud VMs** (GCP, AWS, Aliyun, Tencent Cloud, Raspberry Pi) and as an **educational showcase** bridging Operating Systems & Computer Networks fundamentals with modern web engineering.

## Key Features

- **Zero `psutil`, Pure `/proc` Parsing** — Directly parses `/proc/stat`, `/proc/meminfo`, `/proc/net/dev`, `/proc/net/tcp`, `/proc/net/tcp6`, `/proc/[pid]/status`, `/proc/uptime`, and `/proc/loadavg`.
- **Ultra-Lightweight (~35 MB RAM)** — Single background `asyncio` sampling coroutine (every 2 seconds) broadcasts to all connected WebSocket clients; 60-point in-memory ring buffer; zero database or Node.js build step required.
- **Privacy-First by Design** —
  - TCP state analytics strictly counts kernel hex state codes without extracting or exposing any IP addresses or port numbers.
  - Process ranking reads only `/proc/[pid]/status` (`Name`, `State`, `Threads`, `VmRSS`) and **never touches `/proc/[pid]/cmdline`**, preventing accidental leakage of secrets or CLI flags.
- **Auto Environment Detection** — Automatically runs in **Live Linux `/proc` Mode** on any Linux host, and switches to **Demo Simulation Mode** on Windows/macOS for instant local preview.
- **Browser Local Timezone Alignment** — Cloud VMs typically default to UTC; ProcScope automatically converts chart timestamps and the continuous 1-second navbar clock to the viewer's local timezone.

## Architecture

```mermaid
flowchart LR
    subgraph Kernel["Linux Kernel (/proc)"]
        P1["/proc/stat"]
        P2["/proc/meminfo"]
        P3["/proc/net/dev & tcp"]
        P4["/proc/[pid]/status"]
    end

    subgraph Backend["FastAPI Server (app/)"]
        R["proc_reader.py\nPure stdlib parser & delta math"]
        B["main.py\nSingle-loop sampler (2s)\n60-point ring buffer"]
    end

    subgraph Frontend["Browser UI (static/)"]
        WS["WebSocket Client\nAuto-reconnect + REST fallback"]
        EC["ECharts 5\nKPI Sparklines · 4 Charts · Top 10"]
    end

    P1 & P2 & P3 & P4 --> R
    R --> B
    B -- "WS /ws/metrics & REST /api/*" --> WS
    WS --> EC
```

## `/proc` Kernel Interface Mapping

| Dashboard Panel | Linux Data Source | Parsing Principle |
| :--- | :--- | :--- |
| **CPU Multi-State Area** | `/proc/stat` | Cumulative `USER_HZ` ticks; computes delta ratios for `User`, `Sys`, `IOWait`, and `Idle` |
| **Memory Composition Donut** | `/proc/meminfo` | Real usage `MemTotal - MemAvailable`, visualizing reclaimable `Page Cache` and `Buffers` |
| **Network Throughput** | `/proc/net/dev` | Sums Rx/Tx bytes across all non-loopback (`!= lo`) NICs and divides by sample interval (`KB/s`) |
| **TCP Connection States** | `/proc/net/tcp`, `tcp6` | Aggregates kernel hex states (`01`=ESTABLISHED, `0A`=LISTEN, `06`=TIME_WAIT, etc.) |
| **Top 10 Processes (RSS)** | `/proc/[pid]/status` | Extracts `Name`, `State` (`R/S/D/Z`), `Threads`, and physical `VmRSS` |
| **Uptime & Load Average** | `/proc/uptime`, `/proc/loadavg` | Displays host uptime and 1 / 5 / 15-minute run-queue load averages |

## Quick Start

### 1. Local Preview (Windows / macOS / Linux)

**Windows one-click launch:**
Double-click [`start.bat`](start.bat) — it automatically creates `.venv`, installs dependencies on first run, starts the server on `http://127.0.0.1:8080`, and opens your browser.

**Manual CLI:**
```bash
git clone https://github.com/Gandlfian/procscope.git
cd procscope

python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows PowerShell:
# .\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
python -m pytest -v
uvicorn app.main:app --reload --port 8080
```

Open `http://127.0.0.1:8080` in your browser.  
*(Tip: set `PROCSCOPE_MOCK=1` on Linux if you want to preview Demo Mode.)*

### 2. Deploy on Any Linux Cloud VM (Ubuntu / Debian)

ProcScope runs cleanly on **port `8080`** by default so it does not conflict with existing services on ports `80` or `443`.

```bash
# 1. Clone repository
mkdir -p ~/projects && cd ~/projects
git clone https://github.com/Gandlfian/procscope.git
cd procscope

# 2. Set up Python virtual environment
sudo apt update && sudo apt install -y python3-venv
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 3. Install & start systemd service (auto-fills your current username)
sed "s/YOUR_USER/$(whoami)/g" deploy/procscope.service \
  | sudo tee /etc/systemd/system/procscope.service > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now procscope

# 4. Verify service status
sudo systemctl status procscope
```

Open inbound **TCP `8080`** in your cloud provider's firewall (e.g., GCP VPC Firewall / Security Group), then visit:
```text
http://<YOUR_SERVER_IP>:8080
```

> **Security Tip**: When exposing a monitoring dashboard to the public Internet, consider restricting port `8080` to your IP range in the cloud firewall or placing it behind an authenticated Nginx/Caddy reverse proxy.

## API & WebSocket Reference

| Endpoint | Protocol | Description |
| :--- | :--- | :--- |
| `GET /` | HTTP | Serves the ProcScope dashboard |
| `GET /favicon.ico` | HTTP | Serves the SVG site icon |
| `GET /api/metrics` | HTTP JSON | Latest system metrics snapshot |
| `GET /api/history` | HTTP JSON | Up to 60 recent snapshots from the ring buffer |
| `WS /ws/metrics` | WebSocket | Sends `{"type":"init","history":[...],"latest":{...}}` on connect, then `{"type":"update","data":{...}}` every 2s |

## Project Structure

```text
procscope/
├── app/
│   ├── __init__.py
│   ├── proc_reader.py          # Pure stdlib /proc parsers + Linux/Demo collector
│   └── main.py                 # FastAPI app, REST endpoints & WebSocket broadcaster
├── static/
│   ├── index.html              # Dashboard markup
│   ├── style.css               # Zinc dark design system & responsive layout
│   ├── app.js                  # ECharts rendering, WebSocket client & 1s live clock
│   └── favicon.svg             # Minimal pulse icon
├── deploy/
│   └── procscope.service       # Ubuntu/Debian systemd service template (MemoryMax=128M)
├── tests/
│   └── test_proc_reader.py     # Unit tests for /proc parsers + API/WebSocket tests
├── docs/
│   └── dashboard-overview.png  # Dashboard preview screenshot
├── .github/workflows/
│   └── ci.yml                  # GitHub Actions CI (Ubuntu + Python 3.10 / 3.12)
├── start.bat                   # Windows one-click launcher
├── requirements.txt
├── LICENSE
├── README.md                   # English documentation
└── README.zh-CN.md             # 简体中文文档
```

## Roadmap

- [ ] Per-core CPU breakdown (`cpu0`, `cpu1`, ...) toggle
- [ ] Optional Webhook alerts (Feishu / DingTalk / Slack / Telegram) for CPU, memory, and disk thresholds
- [ ] One-line shell installer script for Linux VMs
- [ ] Optional lightweight SQLite persistence for 24-hour historical trends

## License

Released under the [MIT License](LICENSE).
