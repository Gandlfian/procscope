"""ProcScope FastAPI 后端服务入口。

架构亮点：
- 无论同时打开多少个浏览器标签页，后端始终只有 1 个后台采集协程（每 2 秒采样一次），
  然后通过 WebSocket 广播给所有在线客户端，对 1 GB 内存云服务器极度友好。
- 首次建立 WebSocket 连接时会立即下发最近 60 条历史采样，打开网页曲线就是满的。
"""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.proc_reader import ProcCollector

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
SAMPLE_INTERVAL_SEC = 2.0

collector = ProcCollector(history_size=60)
connected_clients: set[WebSocket] = set()


async def _broadcast_loop() -> None:
    """后台单线程定时采集并通过 WebSocket 广播给所有前端连接。"""
    while True:
        snapshot = collector.collect()
        if connected_clients:
            payload = {"type": "update", "data": snapshot}
            stale_clients: list[WebSocket] = []
            for ws in list(connected_clients):
                try:
                    await ws.send_json(payload)
                except Exception:
                    stale_clients.append(ws)
            for ws in stale_clients:
                connected_clients.discard(ws)
        await asyncio.sleep(SAMPLE_INTERVAL_SEC)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    """管理 FastAPI 启动/关闭时的后台采样任务生命周期。"""
    if not collector.history:
        collector.collect()
    task = asyncio.create_task(_broadcast_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="ProcScope",
    description="轻量级 Linux /proc 内核状态实时可视化面板",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    """返回可视化监控首页。"""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
async def favicon() -> FileResponse:
    """返回站点 SVG 图标，消除浏览器自动请求 /favicon.ico 产生的 404。"""
    return FileResponse(STATIC_DIR / "favicon.svg", media_type="image/svg+xml")


@app.get("/api/metrics")
async def get_metrics() -> dict[str, Any]:
    """获取最新一帧系统指标快照。"""
    if not collector.history:
        return collector.collect()
    return collector.history[-1]


@app.get("/api/history")
async def get_history() -> list[dict[str, Any]]:
    """获取最近 60 条历史采样记录（用于图表初始化）。"""
    if not collector.history:
        collector.collect()
    return list(collector.history)


@app.websocket("/ws/metrics")
async def ws_metrics(websocket: WebSocket) -> None:
    """WebSocket 实时推送通道。"""
    await websocket.accept()
    connected_clients.add(websocket)

    try:
        history = list(collector.history)
        if not history:
            history = [collector.collect()]
        await websocket.send_json(
            {
                "type": "init",
                "history": history,
                "latest": history[-1],
            }
        )
        # 保持连接存活，直到客户端主动断开
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        connected_clients.discard(websocket)
