/**
 * app.js
 * ======
 * Frontend logic for the Web Crawler & Mini Search Engine SPA.
 *
 * Responsibilities:
 *   - Load portal/scan presets from API on startup
 *   - Manage SSE connection for real-time log + events
 *   - REST calls: start crawl, stop crawl, search, save, reset
 *   - SkillMap: fetch summary, roles, skill-demand bars, co-occurrence D3 graph
 *   - Toast notifications, tab switching, UI state management
 */

"use strict";

/* ════════════════════════════════════════════════════════════════════════════
   STATE
   ════════════════════════════════════════════════════════════════════════════ */
let _isCrawling = false;
let _sse = null;
let _searchResults = [];
let _currentRole = "";
let _currentChartTab = "demand";
let _currentSkillData = [];
const MAX_LOG_LINES = 600;
let _logLineCount = 0;
let _statusPollTimer = null;   // polls /api/crawl/status every 3s while crawling
let _statsThrottleTimer = null; // throttle for live stat updates

/* ════════════════════════════════════════════════════════════════════════════
   INIT
   ════════════════════════════════════════════════════════════════════════════ */
document.addEventListener("DOMContentLoaded", () => {
  loadPresets();
  connectSSE();
  refreshSkillmap();

  // Layout: make the app fill remaining viewport height
  adjustLayout();
  window.addEventListener("resize", adjustLayout);
});

function adjustLayout() {
  // Dynamically compute heights for the split pane & skillmap body
  const headerH   = document.querySelector(".app-header")?.offsetHeight || 56;
  const controlH  = document.querySelector(".control-panel")?.offsetHeight || 130;
  const tabNavH   = document.querySelector(".tab-nav")?.offsetHeight || 40;
  const statusH   = document.querySelector(".status-bar")?.offsetHeight || 30;
  const available = window.innerHeight - headerH - controlH - tabNavH - statusH;

  const splitPane = document.querySelector(".split-pane");
  if (splitPane) splitPane.style.height = Math.max(available, 300) + "px";

  const smBody = document.querySelector(".sm-body");
  const smHeader = document.querySelector(".sm-header");
  if (smBody && smHeader) {
    smBody.style.height = Math.max(available - smHeader.offsetHeight, 300) + "px";
  }
}

/* ════════════════════════════════════════════════════════════════════════════
   PRESETS
   ════════════════════════════════════════════════════════════════════════════ */
async function loadPresets() {
  try {
    const data = await apiFetch("/api/skillmap/presets");

    // Portal dropdown
    const portalSel = document.getElementById("portal-preset");
    Object.entries(data.portals || {}).forEach(([name, url]) => {
      const opt = new Option(name, url);
      portalSel.appendChild(opt);
    });
    portalSel.addEventListener("change", () => {
      if (portalSel.value) document.getElementById("seed-url").value = portalSel.value;
    });

    // Scan preset dropdown
    const scanSel = document.getElementById("scan-preset");
    Object.entries(data.crawl_presets || {}).forEach(([name, cfg]) => {
      const opt = new Option(name, JSON.stringify(cfg));
      scanSel.appendChild(opt);
    });
    scanSel.addEventListener("change", () => {
      if (!scanSel.value) return;
      try {
        const cfg = JSON.parse(scanSel.value);
        if (cfg.max_depth)   document.getElementById("max-depth").value   = cfg.max_depth;
        if (cfg.max_pages)   document.getElementById("max-pages").value   = cfg.max_pages;
        if (cfg.num_workers) document.getElementById("num-workers").value = cfg.num_workers;
      } catch {}
    });

    // Role quick pills
    const pillsContainer = document.getElementById("role-presets");
    (data.role_presets || []).forEach(role => {
      const pill = document.createElement("button");
      pill.className = "role-pill";
      pill.textContent = role;
      pill.onclick = () => {
        document.getElementById("role-input").value = role;
        analyzeRole();
      };
      pillsContainer.appendChild(pill);
    });

  } catch (err) {
    console.warn("Could not load presets:", err);
  }
}

/* ════════════════════════════════════════════════════════════════════════════
   SERVER-SENT EVENTS (SSE)
   ════════════════════════════════════════════════════════════════════════════ */
function connectSSE() {
  if (_sse) { _sse.close(); }

  _sse = new EventSource("/api/stream");

  _sse.addEventListener("open", () => {
    console.log("SSE connected");
  });

  _sse.addEventListener("log", (e) => {
    try {
      const { msg, tag } = JSON.parse(e.data);
      appendLog(msg, tag);
    } catch {
      appendLog(e.data, "info");
    }
  });

  _sse.addEventListener("crawl_done", (e) => {
    try {
      const payload = JSON.parse(e.data);
      onCrawlDone(payload.stats);
    } catch {
      onCrawlDone(null);
    }
  });

  _sse.addEventListener("stats", (e) => {
    document.getElementById("footer-adaptive").textContent = e.data;
  });

  _sse.addEventListener("heartbeat", () => {
    // Keep-alive, no action needed
  });

  _sse.onerror = () => {
    console.warn("SSE error — reconnecting in 3s…");
    setTimeout(connectSSE, 3000);
  };
}

/* ════════════════════════════════════════════════════════════════════════════
   CRAWL ACTIONS
   ════════════════════════════════════════════════════════════════════════════ */
async function startCrawl() {
  const seedUrl     = document.getElementById("seed-url").value.trim();
  const maxDepth    = parseInt(document.getElementById("max-depth").value) || 2;
  const maxPages    = parseInt(document.getElementById("max-pages").value) || 50;
  const numWorkers  = parseInt(document.getElementById("num-workers").value) || 5;
  const strictDomain      = document.getElementById("strict-domain").checked;
  const filterIrrelevant  = document.getElementById("filter-irrelevant").checked;

  if (!seedUrl) { showToast("Please enter a seed URL.", "error"); return; }

  clearLog();
  document.getElementById("search-results").innerHTML = "";
  document.getElementById("result-count").textContent = "No search yet.";

  try {
    const res = await apiFetch("/api/crawl/start", {
      method: "POST",
      body: JSON.stringify({ seed_url: seedUrl, max_depth: maxDepth, max_pages: maxPages,
                             num_workers: numWorkers, strict_domain: strictDomain,
                             filter_irrelevant: filterIrrelevant }),
    });
    if (!res.ok) { showToast(res.error || "Could not start crawl.", "error"); return; }

    setCrawling(true);
    setStatusBar(`Crawling… seed: ${seedUrl}`);
  } catch (err) {
    showToast("Network error: " + err.message, "error");
  }
}

async function stopCrawl() {
  // Immediately update UI so the user sees instant feedback
  appendLog("[UI] Stop requested — waiting for workers to finish…", "info");
  document.getElementById("btn-stop").disabled = true;
  setStatusBar("Stop requested — finishing current pages…");

  try {
    const res = await apiFetch("/api/crawl/stop", { method: "POST" });
    if (!res.ok) {
      showToast(res.error || "Stop failed.", "error");
      // Re-enable stop so user can retry
      document.getElementById("btn-stop").disabled = false;
    } else {
      showToast("Stop signal sent. Workers finishing current pages.", "info");
    }
  } catch (err) {
    showToast("Stop request failed: " + err.message, "error");
    document.getElementById("btn-stop").disabled = false;
  }
}

async function saveIndex() {
  try {
    const res = await apiFetch("/api/index/save", { method: "POST" });
    if (res.ok) showToast(res.message || "Index saved successfully.", "success");
    else showToast(res.error, "error");
  } catch (err) {
    showToast("Save failed: " + err.message, "error");
  }
}

async function resetData() {
  if (!confirm("Are you sure you want to clear all indexed data and logs?")) return;
  try {
    const res = await apiFetch("/api/data/reset", { method: "POST" });
    if (!res.ok) { showToast(res.error, "error"); return; }
    clearLog();
    document.getElementById("search-results").innerHTML = "";
    document.getElementById("result-count").textContent = "No search yet.";
    document.getElementById("url-detail").textContent = "";
    document.getElementById("footer-stats").textContent = "Pages crawled: 0 | Keywords indexed: 0";
    document.getElementById("footer-adaptive").textContent = "";
    setStatusBar("Ready — Data has been reset.");
    clearSkillmapCharts();
    refreshSkillmap();
    showToast("All data has been reset.", "info");
  } catch (err) {
    showToast("Reset failed: " + err.message, "error");
  }
}

function onCrawlDone(stats) {
  setCrawling(false);
  stopStatusPoll();
  if (stats) {
    const pages    = stats.pages_crawled || 0;
    const keywords = stats.keywords_indexed || 0;
    setStatusBar(`Crawl complete — ${pages} pages, ${keywords} keywords indexed.`);
    document.getElementById("footer-stats").textContent =
      `Pages crawled: ${pages} | Keywords indexed: ${keywords}`;
    document.getElementById("footer-adaptive").textContent = "";
  }
  appendLog("\n" + "─".repeat(60), "done");
  appendLog("✅  Crawl complete.", "done");
  appendLog("─".repeat(60) + "\n", "done");
  refreshSkillmap();
  setIndicator("done");
}

/* ════════════════════════════════════════════════════════════════════════════
   SEARCH
   ════════════════════════════════════════════════════════════════════════════ */
async function doSearch() {
  const query = document.getElementById("search-query").value.trim();
  if (!query) { showToast("Please enter a keyword.", "info"); return; }

  try {
    const res = await apiFetch("/api/search", {
      method: "POST",
      body: JSON.stringify({ query }),
    });
    if (!res.ok) { showToast(res.error, "error"); return; }

    _searchResults = res.results || [];
    renderResults(_searchResults, res.query);
  } catch (err) {
    showToast("Search failed: " + err.message, "error");
  }
}

function renderResults(results, query) {
  const container = document.getElementById("search-results");
  const countEl   = document.getElementById("result-count");
  container.innerHTML = "";

  if (!results.length) {
    countEl.textContent = `No results for "${query}".`;
    return;
  }

  countEl.textContent = `${results.length} result(s) for "${query}"`;

  results.forEach((item, i) => {
    const div = document.createElement("div");
    div.className = "result-item" + (i === 0 ? " selected" : "");
    div.role = "option";
    div.setAttribute("aria-selected", i === 0 ? "true" : "false");
    div.innerHTML = `<span class="result-score">[${String(item.score).padStart(3)}]</span><span class="result-url">${escapeHtml(item.url)}</span>`;
    div.onclick = () => selectResult(div, item.url);
    container.appendChild(div);
  });

  // Auto-select first
  if (results.length) {
    document.getElementById("url-detail").textContent = results[0].url;
  }
}

function selectResult(el, url) {
  document.querySelectorAll(".result-item").forEach(r => {
    r.classList.remove("selected");
    r.setAttribute("aria-selected", "false");
  });
  el.classList.add("selected");
  el.setAttribute("aria-selected", "true");
  document.getElementById("url-detail").textContent = url;
}

/* ════════════════════════════════════════════════════════════════════════════
   SKILLMAP
   ════════════════════════════════════════════════════════════════════════════ */
async function refreshSkillmap() {
  try {
    const [summary, rolesData] = await Promise.all([
      apiFetch("/api/skillmap/summary"),
      apiFetch("/api/skillmap/roles"),
    ]);

    document.getElementById("stat-jobs").textContent   = summary.total_jobs   ?? "—";
    document.getElementById("stat-roles").textContent  = summary.total_roles  ?? "—";
    document.getElementById("stat-skills").textContent = summary.total_skills ?? "—";
    document.getElementById("stat-top").textContent    = summary.top_skill    || "—";

    // Populate datalist
    const dl = document.getElementById("role-datalist");
    dl.innerHTML = "";
    (rolesData.roles || []).forEach(r => {
      const opt = document.createElement("option");
      opt.value = r;
      dl.appendChild(opt);
    });
  } catch (err) {
    console.warn("Could not refresh skillmap summary:", err);
  }
}

async function analyzeRole() {
  const role = document.getElementById("role-input").value.trim();
  if (!role) { document.getElementById("sm-status").textContent = "Enter a role name first."; return; }

  _currentRole = role;
  document.getElementById("sm-status").textContent = `Loading data for: ${role}…`;

  try {
    const data = await apiFetch(`/api/skillmap/analyze?role=${encodeURIComponent(role)}`);
    if (!data.ok) {
      document.getElementById("sm-status").textContent = data.error || "No data for this role.";
      return;
    }
    _currentSkillData = data.skills || [];
    renderBarChart(data);
    document.getElementById("chart-role-label").textContent = `Skills for: ${role}`;
    document.getElementById("chart-count-label").textContent =
      `(${data.count} job posting${data.count !== 1 ? "s" : ""} indexed)`;
    document.getElementById("sm-status").textContent = `Showing top skills for: ${role}`;
    switchChartTab("demand");
    refreshSkillmap();

    // Also load co-occurrence for the role (pre-warm)
    loadCooccurrence(role);
  } catch (err) {
    document.getElementById("sm-status").textContent = "Error: " + err.message;
  }
}

async function loadCooccurrence(role) {
  try {
    const data = await apiFetch(`/api/skillmap/cooccurrence?role=${encodeURIComponent(role || "")}`);
    if (data.ok) renderCooccurrenceGraph(data.pairs || []);
  } catch (err) {
    console.warn("Co-occurrence load failed:", err);
  }
}

/* ── Bar chart (vanilla Canvas) ── */
function renderBarChart(data) {
  const canvas  = document.getElementById("bar-canvas");
  const wrapper = document.querySelector(".bar-chart-wrapper");
  const skills  = data.skills || [];
  if (!skills.length) {
    const ctx = canvas.getContext("2d");
    canvas.width  = wrapper.clientWidth || 500;
    canvas.height = 80;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "14px Inter, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("No data yet. Crawl a job portal first.", canvas.width / 2, 44);
    return;
  }

  const DPR       = window.devicePixelRatio || 1;
  const W_CSS     = wrapper.clientWidth || 600;
  const labelW    = 170;
  const barMaxW   = W_CSS - labelW - 80;
  const barH      = 24;
  const gap       = 8;
  const padX      = 16;
  const padY      = 20;
  const totalH    = padY * 2 + skills.length * (barH + gap);

  canvas.style.width  = W_CSS + "px";
  canvas.style.height = totalH + "px";
  canvas.width        = W_CSS * DPR;
  canvas.height       = totalH * DPR;

  const ctx = canvas.getContext("2d");
  ctx.scale(DPR, DPR);
  ctx.clearRect(0, 0, W_CSS, totalH);

  const TIER_COLORS = {
    "Must Have":    "#22c55e",
    "Good to Have": "#f59e0b",
    "Nice to Have": "#94a3b8",
  };

  skills.forEach(({ skill, pct, tier }, i) => {
    const yTop = padY + i * (barH + gap);
    const yMid = yTop + barH / 2;

    // Skill label (right-aligned)
    ctx.fillStyle = "#e2e8f0";
    ctx.font = "12px Inter, sans-serif";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    ctx.fillText(skill, padX + labelW - 8, yMid);

    // Track
    ctx.fillStyle = "#1e2535";
    ctx.beginPath();
    ctx.roundRect(padX + labelW, yTop, barMaxW, barH, 4);
    ctx.fill();

    // Bar
    const color = TIER_COLORS[tier] || "#94a3b8";
    const barW  = Math.max(0, barMaxW * pct);
    if (barW > 0) {
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.roundRect(padX + labelW, yTop, barW, barH, 4);
      ctx.fill();
    }

    // Percentage label
    ctx.fillStyle = color;
    ctx.textAlign = "left";
    ctx.fillText((pct * 100).toFixed(0) + "%", padX + labelW + barMaxW + 8, yMid);

    // Tier badge inside bar (if wide enough)
    if (pct >= 0.5 && barW > 60) {
      ctx.fillStyle = "rgba(0,0,0,0.5)";
      ctx.textAlign = "right";
      ctx.font = "10px Inter, sans-serif";
      ctx.fillText(tier, padX + labelW + barW - 6, yMid);
    }
  });

  // Legend
  const legendY = totalH - padY + 8;
  Object.entries(TIER_COLORS).forEach(([label, color], idx) => {
    const lx = padX + idx * 150;
    ctx.fillStyle = color;
    ctx.fillRect(lx, legendY - 6, 12, 12);
    ctx.fillStyle = "#64748b";
    ctx.font = "11px Inter, sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(label, lx + 16, legendY + 0);
  });
}

/* ── Co-occurrence graph (D3 force) ── */
function renderCooccurrenceGraph(pairs) {
  const svgEl = document.getElementById("cooc-svg");
  svgEl.innerHTML = "";

  const W = svgEl.clientWidth  || 600;
  const H = svgEl.clientHeight || 400;

  if (!pairs.length) {
    const svg = d3.select(svgEl);
    svg.append("text")
      .attr("x", W / 2).attr("y", H / 2)
      .attr("text-anchor", "middle")
      .attr("fill", "#64748b")
      .attr("font-size", 14)
      .attr("font-family", "Inter, sans-serif")
      .text("No co-occurrence data yet. Crawl more job pages.");
    return;
  }

  // Build nodes & links
  const nodesMap = new Map();
  pairs.forEach(({ source, target, count }) => {
    nodesMap.set(source, (nodesMap.get(source) || 0) + count);
    nodesMap.set(target, (nodesMap.get(target) || 0) + count);
  });
  const nodes = [...nodesMap.entries()].map(([id, weight]) => ({ id, weight }));
  const links = pairs.map(({ source, target, count }) => ({ source, target, value: count }));
  const maxWeight = Math.max(...nodes.map(n => n.weight));
  const maxValue  = Math.max(...links.map(l => l.value));

  const svg = d3.select(svgEl)
    .attr("width", W)
    .attr("height", H);

  // Arrow defs
  svg.append("defs").append("marker")
    .attr("id", "arrow").attr("viewBox", "0 -5 10 10")
    .attr("refX", 20).attr("refY", 0)
    .attr("markerWidth", 6).attr("markerHeight", 6)
    .attr("orient", "auto")
    .append("path").attr("d", "M0,-5L10,0L0,5").attr("fill", "#4f46e5");

  const simulation = d3.forceSimulation(nodes)
    .force("link",   d3.forceLink(links).id(d => d.id).distance(100))
    .force("charge", d3.forceManyBody().strength(-200))
    .force("center", d3.forceCenter(W / 2, H / 2))
    .force("collision", d3.forceCollide().radius(30));

  const colorScale = d3.scaleSequential(d3.interpolateCool)
    .domain([0, maxWeight]);

  // Links
  const link = svg.append("g").selectAll("line")
    .data(links).join("line")
    .attr("stroke", d => `rgba(99,102,241,${0.2 + 0.6 * (d.value / maxValue)})`)
    .attr("stroke-width", d => 1 + 4 * (d.value / maxValue));

  // Link labels
  const linkLabel = svg.append("g").selectAll("text")
    .data(links).join("text")
    .attr("fill", "#64748b")
    .attr("font-size", 10)
    .attr("font-family", "Inter, sans-serif")
    .attr("text-anchor", "middle")
    .text(d => d.value);

  // Nodes
  const node = svg.append("g").selectAll("g")
    .data(nodes).join("g")
    .call(d3.drag()
      .on("start", dragStarted)
      .on("drag",  dragged)
      .on("end",   dragEnded));

  node.append("circle")
    .attr("r", d => 14 + 16 * (d.weight / maxWeight))
    .attr("fill", d => colorScale(d.weight))
    .attr("stroke", "#0f1117")
    .attr("stroke-width", 2);

  node.append("text")
    .attr("text-anchor", "middle")
    .attr("dominant-baseline", "middle")
    .attr("fill", "#0f1117")
    .attr("font-size", 11)
    .attr("font-family", "Inter, sans-serif")
    .attr("font-weight", 600)
    .text(d => d.id);

  node.append("title").text(d => `${d.id}: ${d.weight} co-occurrences`);

  simulation.on("tick", () => {
    link
      .attr("x1", d => d.source.x).attr("y1", d => d.source.y)
      .attr("x2", d => d.target.x).attr("y2", d => d.target.y);
    linkLabel
      .attr("x", d => (d.source.x + d.target.x) / 2)
      .attr("y", d => (d.source.y + d.target.y) / 2);
    node.attr("transform", d => `translate(${d.x},${d.y})`);
  });

  function dragStarted(event, d) {
    if (!event.active) simulation.alphaTarget(0.3).restart();
    d.fx = d.x; d.fy = d.y;
  }
  function dragged(event, d) { d.fx = event.x; d.fy = event.y; }
  function dragEnded(event, d) {
    if (!event.active) simulation.alphaTarget(0);
    d.fx = null; d.fy = null;
  }
}

function clearSkillmapCharts() {
  const canvas = document.getElementById("bar-canvas");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  document.getElementById("cooc-svg").innerHTML = "";
  document.getElementById("chart-role-label").textContent = "Select a role and click Analyze";
  document.getElementById("chart-count-label").textContent = "";
  document.getElementById("sm-status").textContent = "Data reset.";
}

/* ════════════════════════════════════════════════════════════════════════════
   LOG AREA
   ════════════════════════════════════════════════════════════════════════════ */
function appendLog(message, tag) {
  const log = document.getElementById("crawl-log");
  if (!log) return;

  const span = document.createElement("span");
  span.className = "log-line log-" + (tag || "info");
  span.textContent = message;
  log.appendChild(span);

  _logLineCount++;
  if (_logLineCount > MAX_LOG_LINES) {
    // Remove oldest lines
    while (log.children.length > MAX_LOG_LINES) {
      log.removeChild(log.firstChild);
    }
    _logLineCount = MAX_LOG_LINES;
  }

  log.scrollTop = log.scrollHeight;
}

function clearLog() {
  const log = document.getElementById("crawl-log");
  if (log) log.innerHTML = "";
  _logLineCount = 0;
}

async function updateLiveStats() {
  try {
    const data = await apiFetch("/api/crawl/status");
    if (data.stats) {
      document.getElementById("footer-stats").textContent =
        `Pages crawled: ${data.stats.pages_crawled} | Keywords indexed: ${data.stats.keywords_indexed}`;
    }
  } catch {}
}

/* ════════════════════════════════════════════════════════════════════════════
   UI HELPERS
   ════════════════════════════════════════════════════════════════════════════ */
function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === tabName));
  document.getElementById("tab-crawler").style.display  = tabName === "crawler"  ? "" : "none";
  document.getElementById("tab-skillmap").style.display = tabName === "skillmap" ? "" : "none";
  if (tabName === "skillmap") { refreshSkillmap(); adjustLayout(); }
}

function switchChartTab(tab) {
  _currentChartTab = tab;
  document.getElementById("chart-demand").style.display = tab === "demand" ? ""     : "none";
  document.getElementById("chart-cooc").style.display   = tab === "cooc"   ? ""     : "none";
  document.getElementById("chart-tab-demand").classList.toggle("active", tab === "demand");
  document.getElementById("chart-tab-cooc").classList.toggle("active",   tab === "cooc");

  if (tab === "cooc" && _currentRole) {
    loadCooccurrence(_currentRole);
  }
  if (tab === "demand" && _currentSkillData.length) {
    renderBarChart({ skills: _currentSkillData });
  }
}

function setCrawling(crawling) {
  _isCrawling = crawling;
  document.getElementById("btn-start").disabled = crawling;
  document.getElementById("btn-stop").disabled  = !crawling;
  setIndicator(crawling ? "running" : "done");
  if (crawling) startStatusPoll();
  else stopStatusPoll();
}

/* Polling fallback: syncs button state from server every 3s while crawling.
   This catches the case where the SSE crawl_done event is missed. */
function startStatusPoll() {
  stopStatusPoll();
  _statusPollTimer = setInterval(async () => {
    try {
      const data = await apiFetch("/api/crawl/status");
      // Update footer stats
      if (data.stats) {
        document.getElementById("footer-stats").textContent =
          `Pages crawled: ${data.stats.pages_crawled} | Keywords indexed: ${data.stats.keywords_indexed}`;
        if (data.stats.adaptive)
          document.getElementById("footer-adaptive").textContent = data.stats.adaptive;
      }
      // If server says crawl is done but we still think we're crawling — sync up
      if (!data.is_crawling && _isCrawling) {
        onCrawlDone(data.stats);
      }
    } catch {/* ignore — server may be busy */}
  }, 3000);
}

function stopStatusPoll() {
  if (_statusPollTimer) { clearInterval(_statusPollTimer); _statusPollTimer = null; }
}

function setIndicator(state) {
  const dot  = document.getElementById("status-indicator");
  const text = document.getElementById("status-text");
  dot.className = "status-dot " + state;
  const labels = { idle: "Ready", running: "Crawling…", done: "Complete", error: "Error" };
  text.textContent = labels[state] || state;
}

function setStatusBar(msg) {
  document.getElementById("footer-status").textContent = msg;
}

/* ════════════════════════════════════════════════════════════════════════════
   TOAST
   ════════════════════════════════════════════════════════════════════════════ */
function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 3500);
}

/* ════════════════════════════════════════════════════════════════════════════
   UTILITIES
   ════════════════════════════════════════════════════════════════════════════ */
async function apiFetch(url, options = {}) {
  const defaultHeaders = { "Content-Type": "application/json" };
  const res = await fetch(url, {
    ...options,
    headers: { ...defaultHeaders, ...(options.headers || {}) },
  });
  if (!res.ok && res.status !== 400 && res.status !== 409) {
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json();
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
