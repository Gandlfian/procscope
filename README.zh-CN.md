<div align="center">

# ProcScope

**零 `psutil` 依赖的超轻量 Linux `/proc` 内核状态实时可视化面板**

[English](README.md) | 简体中文

[![CI](https://github.com/Gandlfian/procscope/actions/workflows/ci.yml/badge.svg)](https://github.com/Gandlfian/procscope/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3b82f6?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-WebSocket-10b981?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Zero psutil](https://img.shields.io/badge/psutil-%E9%9B%B6%E4%BE%9D%E8%B5%96-a855f7)](#proc-内核文件与原理对照)
[![License: MIT](https://img.shields.io/badge/License-MIT-fafafa)](LICENSE)

</div>

---

![ProcScope 仪表盘预览](docs/dashboard-overview.png)

## 项目简介

传统的服务器监控工具通常依赖重量级 Agent、时序数据库或第三方 C 扩展库。**ProcScope** 仅使用 **Python 标准库** 直接读取并解析 Linux 内核的虚拟文件系统 `/proc`，通过 FastAPI + WebSocket 将真实的 CPU、内存构成、网卡流量、TCP 状态与进程占用实时推送到基于 ECharts 的现代可观测性界面。

它既是一款**专为 1 GB 内存低配云主机打造的轻量自托管监控面板**（适配 GCP、AWS、阿里云、腾讯云、树莓派等所有 Linux 主机），也是一个将**《操作系统》与《计算机网络》底层原理可视化**的开源实战项目。

## 核心特性

- **零 `psutil`，直读 Linux 内核接口**：纯 Python 标准库解析 `/proc/stat`、`/proc/meminfo`、`/proc/net/dev`、`/proc/net/tcp`、`/proc/net/tcp6`、`/proc/[pid]/status`、`/proc/uptime` 和 `/proc/loadavg`。
- **极低资源占用（常驻内存约 35 MB）**：后端始终保持**单协程每 2 秒采样一次**并广播给所有在线浏览器；内存 60 帧环形缓冲，无需数据库，也无需 Node.js / Webpack 编译。
- **隐私与安全优先设计**：
  - 统计 TCP 连接状态时，仅聚合内核十六进制状态码，**绝不提取或暴露任何 IP 地址与端口号**。
  - 进程排行仅读取 `/proc/[pid]/status` 中的 `Name`、`State`、`Threads` 和 `VmRSS`，**绝不读取 `/proc/[pid]/cmdline`**，防止泄露命令行参数或敏感密钥。
- **跨平台自动切换**：部署到任意 Linux 服务器时自动进入 **`Live · Linux /proc`** 真实采集模式；在 Windows / macOS 本地运行时自动切换为 **`Demo · 模拟数据`** 模式，开箱即可预览效果。
- **自动适配浏览者本地时区**：云服务器默认多为 UTC 时区，前端自动将图表横轴时间与右上角 1 秒连续时钟转换为访问者的本地时间。

## 系统架构

```mermaid
flowchart LR
    subgraph Kernel["Linux 内核 (/proc)"]
        P1["/proc/stat"]
        P2["/proc/meminfo"]
        P3["/proc/net/dev & tcp"]
        P4["/proc/[pid]/status"]
    end

    subgraph Backend["FastAPI 后端 (app/)"]
        R["proc_reader.py\n纯标准库解析与差分计算"]
        B["main.py\n单协程定时采样 (2s)\n60 帧环形历史缓冲"]
    end

    subgraph Frontend["浏览器前端 (static/)"]
        WS["WebSocket 客户端\n自动重连 + REST 回退"]
        EC["ECharts 5\nKPI 趋势图 · 4 大主图 · Top 10"]
    end

    P1 & P2 & P3 & P4 --> R
    R --> B
    B -- "WS /ws/metrics & REST /api/*" --> WS
    WS --> EC
```

## `/proc` 内核文件与原理对照

| 面板模块 | Linux 数据源 | 核心解析原理 |
| :--- | :--- | :--- |
| **CPU 多态堆叠面积图** | `/proc/stat` | 累计时间片（`USER_HZ`），按前后两次采样差分计算 `User` / `Sys` / `IOWait` / `Idle` 占比 |
| **内存构成环形图** | `/proc/meminfo` | 真实占用 ≈ `MemTotal - MemAvailable`，清晰区分可自动回收的 `Page Cache` 与 `Buffers` |
| **实时网络吞吐量** | `/proc/net/dev` | 汇总除回环网卡 `lo` 外所有网卡的累计收发字节数，按采样间隔差分求 `KB/s` 速率 |
| **TCP 连接状态分布** | `/proc/net/tcp`, `tcp6` | 映射内核十六进制状态码（`01`=ESTABLISHED、`0A`=LISTEN、`06`=TIME_WAIT 等）并计数 |
| **Top 10 进程物理内存** | `/proc/[pid]/status` | 提取进程名、状态（`R/S/D/Z`）、线程数与实际常驻物理内存 `VmRSS` |
| **运行时长与系统负载** | `/proc/uptime`, `/proc/loadavg` | 展示系统开机时长及 1 / 5 / 15 分钟平均就绪队列负载 |

## 快速开始

### 1. 本地预览（Windows / macOS / Linux）

**Windows 一键启动：**  
直接双击项目根目录的 [`start.bat`](start.bat)，首次运行会自动创建 `.venv`、安装依赖、在 `http://127.0.0.1:8080` 启动服务并自动打开浏览器。

**手动命令行启动：**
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

浏览器访问 `http://127.0.0.1:8080` 即可。  
*(小提示：在 Linux 上如果也想强制体验演示模式，可设置环境变量 `PROCSCOPE_MOCK=1`。)*

### 2. 部署到你的 Linux 云主机（Ubuntu / Debian 通用）

默认使用独立端口 **`8080`**，不会与云主机上 `80` / `443` 等已有服务冲突：

```bash
# 1. 克隆仓库
mkdir -p ~/projects && cd ~/projects
git clone https://github.com/Gandlfian/procscope.git
cd procscope

# 2. 创建虚拟环境并安装依赖
sudo apt update && sudo apt install -y python3-venv
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 3. 配置 systemd 后台常驻（自动替换为当前用户名）
sed "s/YOUR_USER/$(whoami)/g" deploy/procscope.service \
  | sudo tee /etc/systemd/system/procscope.service > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now procscope

# 4. 检查运行状态
sudo systemctl status procscope
```

最后在云厂商控制台的防火墙 / 安全组中放行入站 **TCP `8080`**，即可通过浏览器访问：
```text
http://<你的服务器公网IP>:8080
```

> **安全建议**：如需长期在公网访问监控面板，建议在云防火墙中仅放行你自己的 IP，或通过 Nginx / Caddy 反向代理加上 Basic Auth 认证与 HTTPS。

## 接口说明

| 路由 | 协议 | 说明 |
| :--- | :--- | :--- |
| `GET /` | HTTP | 返回可视化仪表盘主页 |
| `GET /favicon.ico` | HTTP | 返回 SVG 站点图标 |
| `GET /api/metrics` | HTTP JSON | 获取最新一帧系统指标快照 |
| `GET /api/history` | HTTP JSON | 获取环形缓冲区中最近 60 条历史采样 |
| `WS /ws/metrics` | WebSocket | 连接后立即推送 `{"type":"init","history":[...],"latest":{...}}`，随后每 2 秒推送 `{"type":"update","data":{...}}` |

## 目录结构

```text
procscope/
├── app/
│   ├── __init__.py
│   ├── proc_reader.py          # 纯标准库 /proc 解析 + Linux/模拟模式采集器
│   └── main.py                 # FastAPI 应用、REST 接口与 WebSocket 广播
├── static/
│   ├── index.html              # 仪表盘页面结构
│   ├── style.css               # Zinc 深色设计系统与响应式样式
│   ├── app.js                  # ECharts 图表渲染、WebSocket 客户端与 1 秒时钟
│   └── favicon.svg             # 极简脉冲图标
├── deploy/
│   └── procscope.service       # Linux systemd 后台服务模板（MemoryMax=128M）
├── tests/
│   └── test_proc_reader.py     # /proc 解析单元测试 + API/WebSocket 集成测试
├── docs/
│   └── dashboard-overview.png  # 仪表盘效果图
├── .github/workflows/
│   └── ci.yml                  # GitHub Actions 自动测试（Ubuntu + Python 3.10/3.12）
├── start.bat                   # Windows 双击一键启动脚本
├── requirements.txt
├── LICENSE
├── README.md                   # English documentation
└── README.zh-CN.md             # 简体中文文档
```

## 后续规划

- [ ] 支持按核心展开查看 `cpu0`、`cpu1` 单核利用率
- [ ] 支持 CPU / 内存 / 磁盘阈值告警推送（飞书 / 钉钉 / Slack / Telegram Webhook）
- [ ] 提供 Linux 一键安装/卸载 Shell 脚本
- [ ] 可选轻量 SQLite 持久化，支持查看 24 小时历史趋势

## 开源协议

本项目基于 [MIT License](LICENSE) 开源，欢迎自由使用、学习与贡献代码。
