(() => {
  "use strict";

  const MAX_POINTS = 60;
  const FONT_FAMILY = '"Inter","Segoe UI Variable","Segoe UI","PingFang SC","Microsoft YaHei",system-ui,sans-serif';
  const FONT_MONO = '"JetBrains Mono","Cascadia Mono",Consolas,monospace';

  const COLORS = {
    border: "#27272a",
    text: "#fafafa",
    text2: "#a1a1aa",
    text3: "#71717a",
    surface2: "#18181b",
    accent: "#3b82f6",
    cpuUser: "#3b82f6",
    cpuSys: "#a855f7",
    cpuIowait: "#f59e0b",
    netRx: "#3b82f6",
    netTx: "#14b8a6",
    memUsed: "#3b82f6",
    memCache: "#6366f1",
    memBuffers: "#a855f7",
    memFree: "#27272a",
    ok: "#22c55e",
    warn: "#f59e0b",
    crit: "#ef4444",
    other: "#52525b",
  };

  // 环形历史缓冲（最近 60 个采样点）
  const seriesData = {
    times: [],
    cpuUser: [],
    cpuSys: [],
    cpuIowait: [],
    cpuTotal: [],
    memPct: [],
    netRx: [],
    netTx: [],
  };

  function hexToRgba(hex, alpha) {
    const clean = hex.replace("#", "");
    const num = parseInt(clean, 16);
    const r = (num >> 16) & 255;
    const g = (num >> 8) & 255;
    const b = num & 255;
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  function areaGrad(hex, topAlpha = 0.25) {
    return new echarts.graphic.LinearGradient(0, 0, 0, 1, [
      { offset: 0, color: hexToRgba(hex, topAlpha) },
      { offset: 1, color: hexToRgba(hex, 0) },
    ]);
  }

  function baseChart(overrides = {}) {
    return {
      backgroundColor: "transparent",
      animationDuration: 300,
      animationDurationUpdate: 250,
      textStyle: {
        fontFamily: FONT_FAMILY,
        color: COLORS.text2,
      },
      tooltip: {
        backgroundColor: COLORS.surface2,
        borderColor: COLORS.border,
        borderWidth: 1,
        textStyle: { color: COLORS.text, fontSize: 12, fontFamily: FONT_FAMILY },
        extraCssText: "box-shadow: 0 4px 16px rgba(0,0,0,0.45); border-radius: 6px;",
      },
      ...overrides,
    };
  }

  function baseAxis() {
    return {
      axisLine: { lineStyle: { color: COLORS.border } },
      axisTick: { show: false },
      axisLabel: { color: COLORS.text3, fontSize: 11, fontFamily: FONT_MONO },
      splitLine: { lineStyle: { color: COLORS.border, type: "solid", opacity: 0.6 } },
    };
  }

  function sparkOption(series) {
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: { left: 0, right: 0, top: 4, bottom: 2 },
      xAxis: { type: "category", boundaryGap: false, show: false, data: [] },
      yAxis: { type: "value", show: false, min: 0 },
      tooltip: { show: false },
      series,
    };
  }

  // 初始化 7 个图表实例（3 条 sparkline + 4 个主图）
  const sparkCpu = echarts.init(document.getElementById("spark-cpu"));
  const sparkMem = echarts.init(document.getElementById("spark-mem"));
  const sparkNet = echarts.init(document.getElementById("spark-net"));
  const cpuChart = echarts.init(document.getElementById("chart-cpu"));
  const memChart = echarts.init(document.getElementById("chart-mem"));
  const netChart = echarts.init(document.getElementById("chart-net"));
  const tcpChart = echarts.init(document.getElementById("chart-tcp"));

  const allCharts = [sparkCpu, sparkMem, sparkNet, cpuChart, memChart, netChart, tcpChart];

  sparkCpu.setOption(
    sparkOption([
      {
        type: "line",
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 1.5, color: COLORS.cpuUser },
        areaStyle: { color: areaGrad(COLORS.cpuUser, 0.25) },
        data: [],
      },
    ])
  );
  sparkCpu.setOption({ yAxis: { min: 0, max: 100 } });

  sparkMem.setOption(
    sparkOption([
      {
        type: "line",
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 1.5, color: COLORS.memCache },
        areaStyle: { color: areaGrad(COLORS.memCache, 0.25) },
        data: [],
      },
    ])
  );
  sparkMem.setOption({ yAxis: { min: 0, max: 100 } });

  sparkNet.setOption(
    sparkOption([
      {
        type: "line",
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 1.5, color: COLORS.netRx },
        areaStyle: { color: areaGrad(COLORS.netRx, 0.22) },
        data: [],
      },
      {
        type: "line",
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 1.5, color: COLORS.netTx },
        data: [],
      },
    ])
  );

  // 主图 1: CPU 使用率堆叠面积图
  cpuChart.setOption(
    baseChart({
      tooltip: {
        ...baseChart().tooltip,
        trigger: "axis",
        axisPointer: { lineStyle: { color: COLORS.border, type: "solid" } },
      },
      grid: { left: 42, right: 12, top: 14, bottom: 26 },
      xAxis: { type: "category", boundaryGap: false, data: [], ...baseAxis() },
      yAxis: {
        type: "value",
        min: 0,
        max: 100,
        interval: 25,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: COLORS.text3, fontSize: 11, fontFamily: FONT_MONO, formatter: "{value}%" },
        splitLine: baseAxis().splitLine,
      },
      series: [
        {
          name: "User",
          type: "line",
          stack: "cpu",
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 1.5, color: COLORS.cpuUser },
          itemStyle: { color: COLORS.cpuUser },
          areaStyle: { color: areaGrad(COLORS.cpuUser, 0.25) },
          data: [],
        },
        {
          name: "Sys",
          type: "line",
          stack: "cpu",
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 1.5, color: COLORS.cpuSys },
          itemStyle: { color: COLORS.cpuSys },
          areaStyle: { color: areaGrad(COLORS.cpuSys, 0.25) },
          data: [],
        },
        {
          name: "IOWait",
          type: "line",
          stack: "cpu",
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 1.5, color: COLORS.cpuIowait },
          itemStyle: { color: COLORS.cpuIowait },
          areaStyle: { color: areaGrad(COLORS.cpuIowait, 0.25) },
          data: [],
        },
      ],
    })
  );

  // 主图 2: 内存构成环形图
  memChart.setOption(
    baseChart({
      tooltip: {
        ...baseChart().tooltip,
        trigger: "item",
        formatter: "{b}：{c} MB（{d}%）",
      },
      title: {
        text: "--%",
        subtext: "已用内存",
        left: "center",
        top: "33%",
        itemGap: 4,
        textStyle: {
          color: COLORS.text,
          fontSize: 24,
          fontWeight: 600,
          fontFamily: FONT_MONO,
        },
        subtextStyle: {
          color: COLORS.text3,
          fontSize: 12,
          fontFamily: FONT_FAMILY,
        },
      },
      legend: {
        bottom: 0,
        left: "center",
        icon: "roundRect",
        itemWidth: 8,
        itemHeight: 8,
        itemGap: 12,
        textStyle: {
          color: COLORS.text2,
          fontSize: 11,
          fontFamily: FONT_FAMILY,
        },
      },
      series: [
        {
          name: "内存构成",
          type: "pie",
          radius: ["62%", "80%"],
          center: ["50%", "41%"],
          avoidLabelOverlap: false,
          label: { show: false },
          emphasis: { scale: true, scaleSize: 4 },
          itemStyle: {
            borderColor: "#111113",
            borderWidth: 2,
          },
          data: [
            { value: 0, name: "已用", itemStyle: { color: COLORS.memUsed } },
            { value: 0, name: "Page Cache", itemStyle: { color: COLORS.memCache } },
            { value: 0, name: "Buffers", itemStyle: { color: COLORS.memBuffers } },
            { value: 0, name: "空闲", itemStyle: { color: COLORS.memFree } },
          ],
        },
      ],
    })
  );

  // 主图 3: 网络吞吐双折线图
  netChart.setOption(
    baseChart({
      tooltip: {
        ...baseChart().tooltip,
        trigger: "axis",
        axisPointer: { lineStyle: { color: COLORS.border, type: "solid" } },
      },
      grid: { left: 48, right: 12, top: 14, bottom: 26 },
      xAxis: { type: "category", boundaryGap: false, data: [], ...baseAxis() },
      yAxis: {
        type: "value",
        min: 0,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: COLORS.text3, fontSize: 11, fontFamily: FONT_MONO },
        splitLine: baseAxis().splitLine,
      },
      series: [
        {
          name: "下行 RX",
          type: "line",
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 1.75, color: COLORS.netRx },
          itemStyle: { color: COLORS.netRx },
          areaStyle: { color: areaGrad(COLORS.netRx, 0.2) },
          data: [],
        },
        {
          name: "上行 TX",
          type: "line",
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 1.75, color: COLORS.netTx },
          itemStyle: { color: COLORS.netTx },
          data: [],
        },
      ],
    })
  );

  // 主图 4: TCP 连接状态横向条形图
  tcpChart.setOption(
    baseChart({
      tooltip: {
        ...baseChart().tooltip,
        trigger: "axis",
        axisPointer: { type: "shadow", shadowStyle: { color: "rgba(255,255,255,0.03)" } },
      },
      grid: { left: 96, right: 32, top: 10, bottom: 24 },
      xAxis: {
        type: "value",
        minInterval: 1,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: COLORS.text3, fontSize: 11, fontFamily: FONT_MONO },
        splitLine: baseAxis().splitLine,
      },
      yAxis: {
        type: "category",
        inverse: true,
        data: [],
        axisLine: { lineStyle: { color: COLORS.border } },
        axisTick: { show: false },
        axisLabel: { color: COLORS.text2, fontSize: 11, fontFamily: FONT_MONO },
      },
      series: [
        {
          name: "连接数",
          type: "bar",
          barMaxWidth: 14,
          itemStyle: { borderRadius: [0, 4, 4, 0] },
          label: {
            show: true,
            position: "right",
            color: COLORS.text2,
            fontSize: 11,
            fontFamily: FONT_MONO,
          },
          data: [],
        },
      ],
    })
  );

  function thresholdLevel(pct) {
    if (pct > 85) return "crit";
    if (pct >= 60) return "warn";
    return "ok";
  }

  function formatUptime(sec) {
    const total = Math.max(0, Math.floor(sec || 0));
    const days = Math.floor(total / 86400);
    const hours = Math.floor((total % 86400) / 3600);
    const mins = Math.floor((total % 3600) / 60);
    if (days > 0) return `${days}天 ${hours}小时`;
    if (hours > 0) return `${hours}小时 ${mins}分`;
    return `${mins}分钟`;
  }

  function formatLocalTime(date) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
  }

  function startLiveClock() {
    const el = document.getElementById("last-updated");
    if (!el) return;
    const tick = () => {
      el.textContent = formatLocalTime(new Date());
    };
    tick();
    const delay = 1000 - (Date.now() % 1000);
    setTimeout(() => {
      tick();
      setInterval(tick, 1000);
    }, delay);
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = String(text ?? "");
    return div.innerHTML;
  }

  function pushPoint(snap) {
    const timeLabel = snap.epoch ? formatLocalTime(new Date(snap.epoch * 1000)) : snap.timestamp;
    seriesData.times.push(timeLabel);
    seriesData.cpuUser.push(snap.cpu.user_pct);
    seriesData.cpuSys.push(snap.cpu.sys_pct);
    seriesData.cpuIowait.push(snap.cpu.iowait_pct);
    seriesData.cpuTotal.push(snap.cpu.total_pct);
    seriesData.memPct.push(snap.memory.used_pct);
    seriesData.netRx.push(snap.network.rx_kbps);
    seriesData.netTx.push(snap.network.tx_kbps);

    if (seriesData.times.length > MAX_POINTS) {
      seriesData.times.shift();
      seriesData.cpuUser.shift();
      seriesData.cpuSys.shift();
      seriesData.cpuIowait.shift();
      seriesData.cpuTotal.shift();
      seriesData.memPct.shift();
      seriesData.netRx.shift();
      seriesData.netTx.shift();
    }
  }

  function resetSeries() {
    seriesData.times = [];
    seriesData.cpuUser = [];
    seriesData.cpuSys = [];
    seriesData.cpuIowait = [];
    seriesData.cpuTotal = [];
    seriesData.memPct = [];
    seriesData.netRx = [];
    seriesData.netTx = [];
  }

  function render(snap) {
    if (!snap) return;

    // 导航栏
    document.getElementById("nav-host").textContent = snap.host.hostname;
    const syncTime = snap.epoch ? formatLocalTime(new Date(snap.epoch * 1000)) : snap.timestamp;
    const syncHint = `上次数据同步：${syncTime}（每 2 秒自动推送）`;
    document.getElementById("last-updated").title = syncHint;
    document.getElementById("conn-status").title = syncHint;

    const modeDot = document.getElementById("mode-dot");
    const modeText = document.getElementById("mode-text");
    if (snap.mode === "linux") {
      modeDot.className = "dot dot-ok";
      modeText.textContent = "Live · Linux /proc";
    } else {
      modeDot.className = "dot dot-warn";
      modeText.textContent = "Demo · 模拟数据";
    }

    // Meta 行
    document.getElementById("meta-os").textContent = snap.host.os_name;
    document.getElementById("meta-cores").textContent = `${snap.host.cpu_count} vCPU`;
    document.getElementById("meta-uptime").textContent = formatUptime(snap.host.uptime_sec);
    const la = snap.host.load_avg;
    document.getElementById("meta-load").textContent = `${Number(la["1m"]).toFixed(2)} ${Number(la["5m"]).toFixed(2)} ${Number(la["15m"]).toFixed(2)}`;

    // KPI: CPU
    const cpuLevel = thresholdLevel(snap.cpu.total_pct);
    document.getElementById("kpi-cpu-dot").className = `dot dot-${cpuLevel}`;
    document.getElementById("kpi-cpu-val").textContent = snap.cpu.total_pct.toFixed(1);
    document.getElementById("kpi-cpu-sub").textContent =
      `User ${snap.cpu.user_pct.toFixed(1)}% · Sys ${snap.cpu.sys_pct.toFixed(1)}% · IOWait ${snap.cpu.iowait_pct.toFixed(1)}%`;

    // KPI: Memory
    const memLevel = thresholdLevel(snap.memory.used_pct);
    document.getElementById("kpi-mem-dot").className = `dot dot-${memLevel}`;
    document.getElementById("kpi-mem-val").textContent = snap.memory.used_pct.toFixed(1);
    document.getElementById("kpi-mem-sub").textContent =
      `${snap.memory.used_mb.toFixed(0)} / ${snap.memory.total_mb.toFixed(0)} MB · Swap ${snap.memory.swap_used_mb.toFixed(0)} MB`;

    // KPI: Disk
    const diskLevel = thresholdLevel(snap.disk.used_pct);
    document.getElementById("kpi-disk-dot").className = `dot dot-${diskLevel}`;
    document.getElementById("kpi-disk-val").textContent = snap.disk.used_pct.toFixed(1);
    document.getElementById("kpi-disk-sub").textContent =
      `已用 ${snap.disk.used_gb.toFixed(2)} GB / 共 ${snap.disk.total_gb.toFixed(2)} GB`;
    document.getElementById("kpi-disk-free").textContent = `可用空间 ${snap.disk.free_gb.toFixed(2)} GB`;
    const diskBar = document.getElementById("kpi-disk-bar");
    diskBar.style.width = `${Math.min(100, snap.disk.used_pct)}%`;
    diskBar.className = `bar-fill bg-${diskLevel}`;

    // KPI: Network
    document.getElementById("kpi-net-rx").textContent = snap.network.rx_kbps.toFixed(1);
    document.getElementById("kpi-net-tx").textContent = snap.network.tx_kbps.toFixed(1);
    document.getElementById("kpi-net-sub").textContent =
      `累计 ↓ ${snap.network.rx_total_mb.toFixed(1)} MB · ↑ ${snap.network.tx_total_mb.toFixed(1)} MB`;

    // 3 条 Sparkline
    sparkCpu.setOption({
      xAxis: { data: seriesData.times },
      series: [{ data: seriesData.cpuTotal }],
    });
    sparkMem.setOption({
      xAxis: { data: seriesData.times },
      series: [{ data: seriesData.memPct }],
    });
    sparkNet.setOption({
      xAxis: { data: seriesData.times },
      series: [{ data: seriesData.netRx }, { data: seriesData.netTx }],
    });

    // 主图 1: CPU
    cpuChart.setOption({
      xAxis: { data: seriesData.times },
      series: [
        { data: seriesData.cpuUser },
        { data: seriesData.cpuSys },
        { data: seriesData.cpuIowait },
      ],
    });

    // 主图 2: 内存环形图
    const memData = [
      { value: snap.memory.used_mb, name: "已用", itemStyle: { color: COLORS.memUsed } },
      { value: snap.memory.cached_mb, name: "Page Cache", itemStyle: { color: COLORS.memCache } },
      { value: snap.memory.buffers_mb, name: "Buffers", itemStyle: { color: COLORS.memBuffers } },
      { value: snap.memory.free_mb, name: "空闲", itemStyle: { color: COLORS.memFree } },
    ];
    memChart.setOption({
      title: { text: `${snap.memory.used_pct.toFixed(1)}%` },
      legend: {
        formatter: (name) => {
          const hit = memData.find((d) => d.name === name);
          return hit ? `${name} ${Number(hit.value).toFixed(0)} MB` : name;
        },
      },
      series: [{ data: memData }],
    });

    // 主图 3: 网络
    netChart.setOption({
      xAxis: { data: seriesData.times },
      series: [{ data: seriesData.netRx }, { data: seriesData.netTx }],
    });

    // 主图 4: TCP 状态横向条形图（按数量降序，仅显示 > 0 的状态）
    const tcpStates = snap.tcp_states || {};
    const tcpEntries = Object.entries(tcpStates)
      .filter(([, count]) => count > 0)
      .sort((a, b) => b[1] - a[1]);

    const tcpPalette = {
      ESTABLISHED: COLORS.ok,
      LISTEN: COLORS.accent,
      TIME_WAIT: COLORS.warn,
      CLOSE_WAIT: COLORS.crit,
    };

    tcpChart.setOption({
      yAxis: { data: tcpEntries.map(([state]) => state) },
      series: [
        {
          data: tcpEntries.map(([state, count]) => ({
            value: count,
            itemStyle: { color: tcpPalette[state] || COLORS.other },
          })),
        },
      ],
    });

    // 进程表 Top 10
    const tbody = document.getElementById("proc-tbody");
    const totalMem = snap.memory.total_mb || 1;
    const procs = snap.processes || [];
    if (procs.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty-row">暂无可读取进程</td></tr>';
      return;
    }

    const stateMeta = {
      R: { text: "运行", dot: "dot-ok" },
      S: { text: "休眠", dot: "dot-muted" },
      D: { text: "IO 等待", dot: "dot-warn" },
      Z: { text: "僵尸", dot: "dot-crit" },
    };

    tbody.innerHTML = procs
      .map((p) => {
        const pct = Math.min(100, (p.rss_mb / totalMem) * 100);
        const st = stateMeta[p.state] || { text: p.state, dot: "dot-muted" };
        return `
          <tr>
            <td class="proc-pid">${escapeHtml(p.pid)}</td>
            <td class="proc-name">${escapeHtml(p.name)}</td>
            <td><span class="state-cell"><span class="dot ${st.dot}"></span>${escapeHtml(st.text)}</span></td>
            <td class="num">${escapeHtml(p.threads)}</td>
            <td class="num rss-cell">${Number(p.rss_mb).toFixed(1)} MB</td>
            <td class="pct-col">
              <div class="pct-wrap">
                <div class="bar-track bar-track-sm"><div class="bar-fill bg-accent" style="width:${pct.toFixed(1)}%"></div></div>
                <span class="pct-text">${pct.toFixed(1)}%</span>
              </div>
            </td>
          </tr>`;
      })
      .join("");
  }

  function setConnStatus(state, text) {
    const dot = document.getElementById("conn-dot");
    const label = document.getElementById("conn-text");
    label.textContent = text;
    if (state === "online") {
      dot.className = "dot dot-ok dot-pulse";
    } else if (state === "reconnecting") {
      dot.className = "dot dot-warn";
    } else {
      dot.className = "dot dot-crit";
    }
  }

  let reconnectTimer = null;
  let pingTimer = null;

  async function fallbackFetch() {
    try {
      const resp = await fetch("/api/metrics");
      if (resp.ok) {
        const data = await resp.json();
        pushPoint(data);
        render(data);
      }
    } catch (_) {
      // 忽略临时网络错误
    }
  }

  function connectWebSocket() {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${proto}//${window.location.host}/ws/metrics`;
    const ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      setConnStatus("online", "实时");
      if (pingTimer) clearInterval(pingTimer);
      pingTimer = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send("ping");
        }
      }, 25000);
    };

    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      if (msg.type === "init") {
        resetSeries();
        (msg.history || []).forEach(pushPoint);
        render(msg.latest || (msg.history && msg.history[msg.history.length - 1]));
      } else if (msg.type === "update" && msg.data) {
        pushPoint(msg.data);
        render(msg.data);
      }
    };

    ws.onclose = () => {
      setConnStatus("offline", "已断开");
      if (pingTimer) clearInterval(pingTimer);
      if (!reconnectTimer) {
        reconnectTimer = setTimeout(() => {
          setConnStatus("reconnecting", "重连中");
          reconnectTimer = null;
          connectWebSocket();
        }, 3000);
      }
    };

    ws.onerror = () => {
      fallbackFetch();
      ws.close();
    };
  }

  let resizeTimer = null;
  window.addEventListener("resize", () => {
    if (resizeTimer) clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      allCharts.forEach((chart) => chart.resize());
    }, 150);
  });

  startLiveClock();
  fallbackFetch();
  connectWebSocket();
})();
