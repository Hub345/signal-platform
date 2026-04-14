/* assets/js/app.js */

// ── Config ────────────────────────────────────────────────────────────────────
const API_URL = window.API_URL || "http://localhost:8000";

// ── State ─────────────────────────────────────────────────────────────────────
const state = {
  token: localStorage.getItem("sp_token"),
  tier:  localStorage.getItem("sp_tier") || "free",
  email: localStorage.getItem("sp_email") || "",
  currentAsset:   "BTCUSDT",
  currentInterval: "1m",
  signalHistory:  [],
  chart: null,
  chartSeries: null,
};

// ── API Client ────────────────────────────────────────────────────────────────
async function api(method, path, body = null, auth = true) {
  const headers = { "Content-Type": "application/json" };
  if (auth && state.token) headers["Authorization"] = `Bearer ${state.token}`;
  const res = await fetch(API_URL + path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

// ── Auth ──────────────────────────────────────────────────────────────────────
function saveAuth(data) {
  state.token = data.token;
  state.tier  = data.tier;
  state.email = data.email || data.user_id;
  localStorage.setItem("sp_token", data.token);
  localStorage.setItem("sp_tier",  data.tier);
  if (data.email) localStorage.setItem("sp_email", data.email);
}

function clearAuth() {
  state.token = null; state.tier = "free"; state.email = "";
  localStorage.removeItem("sp_token");
  localStorage.removeItem("sp_tier");
  localStorage.removeItem("sp_email");
}

function isLoggedIn() { return !!state.token; }

function redirectIfNotLoggedIn() {
  if (!isLoggedIn()) {
    window.location.href = "login.html";
    return true;
  }
  return false;
}

function redirectIfLoggedIn() {
  if (isLoggedIn()) {
    window.location.href = "dashboard.html";
    return true;
  }
  return false;
}

// ── Toast ─────────────────────────────────────────────────────────────────────
function toast(msg, type = "info") {
  let container = document.getElementById("toast");
  if (!container) {
    container = document.createElement("div");
    container.id = "toast";
    document.body.appendChild(container);
  }
  const el = document.createElement("div");
  el.className = `toast-item toast-${type}`;
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

// ── Signal card HTML ──────────────────────────────────────────────────────────
function signalCardHTML(s) {
  const isBuy    = s.signal === "BUY";
  const confPct  = Math.round((s.confidence || 0) * 100);
  const barColor = isBuy ? "var(--green)" : "var(--red)";
  const ind      = s.indicators || {};
  const riskBadge = s.risk_level ? `<span class="badge badge-${s.risk_level.toLowerCase()}">${s.risk_level}</span>` : "";
  const timeStr  = s.generated_at ? s.generated_at.slice(11, 19) + " UTC" : "";

  return `
  <div class="signal-card fade-up">
    <div class="signal-card-header">
      <span class="signal-asset">${s.asset || "—"}</span>
      <span class="signal-time">${timeStr}</span>
    </div>
    <div class="signal-direction">
      <div class="dir-arrow ${isBuy ? "up" : "down"}">${isBuy ? "▲" : "▼"}</div>
      <span class="dir-label ${isBuy ? "up" : "down"}">${s.signal} ${s.direction}</span>
      ${riskBadge}
    </div>
    <div class="conf-row">
      <span style="font-size:11px;color:var(--muted);min-width:60px">Confidence</span>
      <div class="conf-bar-bg">
        <div class="conf-bar" style="width:${confPct}%;background:${barColor}"></div>
      </div>
      <span class="conf-val" style="color:${barColor}">${confPct}%</span>
    </div>
    <div class="signal-meta">
      <span class="meta-tag">₿ ${s.price || "—"}</span>
      <span class="meta-tag">${s.timeframe || "—"}</span>
      <span class="meta-tag">${s.expiry || "—"}</span>
      ${s.pattern ? `<span class="meta-tag">${s.pattern}</span>` : ""}
    </div>
    <div class="signal-inds">
      <div class="ind-cell"><div class="ind-label">RSI</div><div class="ind-val">${ind.RSI ?? "—"}</div></div>
      <div class="ind-cell"><div class="ind-label">MACD</div><div class="ind-val">${typeof ind.MACD === "number" ? ind.MACD.toFixed(4) : "—"}</div></div>
      <div class="ind-cell"><div class="ind-label">ATR</div><div class="ind-val">${typeof ind.ATR === "number" ? ind.ATR.toFixed(4) : "—"}</div></div>
    </div>
  </div>`;
}

// ── Render signals grid ───────────────────────────────────────────────────────
function renderSignalsGrid(signals, containerId = "signalsGrid") {
  const el = document.getElementById(containerId);
  if (!el) return;
  if (!signals || !signals.length) {
    el.innerHTML = `<div class="empty"><div class="empty-icon">📊</div>No signals yet. Select an asset above.</div>`;
    return;
  }
  el.innerHTML = signals.map(signalCardHTML).join("");
}

// ── Fetch signal for single asset ─────────────────────────────────────────────
async function fetchSignal(asset, interval = "1m") {
  const loadEl = document.getElementById("signalLoading");
  if (loadEl) loadEl.style.display = "flex";
  try {
    const sig = await api("GET", `/signals/${asset}?interval=${interval}`);
    state.signalHistory.unshift(sig);
    renderSignalsGrid([sig]);
    updateHistoryTable();
    return sig;
  } catch (e) {
    toast(e.message, "error");
    return null;
  } finally {
    if (loadEl) loadEl.style.display = "none";
  }
}

// ── History table ─────────────────────────────────────────────────────────────
function updateHistoryTable() {
  const tbody = document.getElementById("historyBody");
  if (!tbody) return;
  if (!state.signalHistory.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty">No history yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = state.signalHistory.map(s => {
    const isBuy = s.signal === "BUY";
    const conf  = Math.round((s.confidence || 0) * 100);
    const risk  = s.risk_level || "";
    return `<tr>
      <td style="font-weight:600;font-family:var(--mono)">${s.asset}</td>
      <td><span class="badge badge-${isBuy ? "buy" : "sell"}">${s.signal}</span></td>
      <td style="font-family:var(--mono)">${conf}%</td>
      <td style="color:var(--muted2);font-size:12px">${s.pattern || "—"}</td>
      <td><span class="badge badge-${risk.toLowerCase()}">${risk}</span></td>
      <td style="color:var(--muted);font-size:11px">${(s.generated_at||"").slice(11,19)}</td>
      <td style="color:var(--muted);font-size:11px">${s.timeframe || "—"}</td>
    </tr>`;
  }).join("");
}

// ── Dashboard data ────────────────────────────────────────────────────────────
async function loadDashboard() {
  try {
    const data = await api("GET", "/dashboard");
    const s = data.stats;
    setText("statTotal",   s.total);
    setText("statWins",    s.wins);
    setText("statLosses",  s.losses);
    setText("statWinRate", s.win_rate + "%");
    if (data.user) {
      state.tier  = data.user.tier;
      state.email = data.user.email;
      localStorage.setItem("sp_tier", data.user.tier);
      updateTierUI();
    }
    if (data.recent_signals && data.recent_signals.length) {
      const grid = document.getElementById("recentSignals");
      if (grid) grid.innerHTML = data.recent_signals.slice(0, 3).map(signalCardHTML).join("");
    }
  } catch (e) {
    console.warn("Dashboard load failed:", e.message);
  }
}

// ── Strategies ────────────────────────────────────────────────────────────────
async function loadStrategies() {
  const grid = document.getElementById("stratGrid");
  if (!grid) return;
  try {
    const strategies = await api("GET", "/strategies");
    grid.innerHTML = strategies.map(s => `
    <div class="strat-card ${s.tier === "premium" ? "featured" : ""}">
      <div style="display:flex;justify-content:space-between;align-items:flex-start">
        <div class="strat-name">${s.name}</div>
        <span class="badge badge-${s.tier}">${s.tier}</span>
      </div>
      <div class="strat-desc">${s.description}</div>
      <div style="display:flex;gap:16px;font-size:12px;color:var(--muted2)">
        <span>Win rate <b style="color:var(--text)">${s.win_rate ? s.win_rate.toFixed(1) + "%" : "n/a"}</b></span>
        <span>Signals <b style="color:var(--text)">${s.total_signals}</b></span>
      </div>
      <div class="strat-footer">
        ${s.accessible
          ? `<span style="font-size:12px;color:var(--green)">✓ Active</span>`
          : `<button class="btn btn-outline btn-sm" onclick="doUpgrade()">Upgrade to unlock</button>`}
      </div>
    </div>`).join("");
  } catch (e) {
    grid.innerHTML = `<div class="empty">Could not load strategies.</div>`;
  }
}

// ── Asset row ────────────────────────────────────────────────────────────────
const FREE_ASSETS    = ["BTCUSDT", "ETHUSDT"];
const PREMIUM_ASSETS = ["BNBUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT", "MATICUSDT"];

function buildAssetRow(containerId = "assetRow") {
  const row = document.getElementById(containerId);
  if (!row) return;
  const all = [...FREE_ASSETS, ...PREMIUM_ASSETS];
  row.innerHTML = all.map(a => {
    const locked = PREMIUM_ASSETS.includes(a) && state.tier !== "premium";
    return `<button
      class="asset-btn${locked ? " locked" : ""}${a === state.currentAsset ? " active" : ""}"
      onclick="${locked ? "doUpgrade()" : `selectAsset('${a}')`}"
      title="${locked ? "Premium required" : a}"
    >${a}${locked ? " ★" : ""}</button>`;
  }).join("");
}

function selectAsset(asset) {
  state.currentAsset = asset;
  document.querySelectorAll(".asset-btn").forEach(b => {
    b.classList.toggle("active", b.textContent.trim() === asset);
  });
  fetchSignal(asset, state.currentInterval);
  loadChartData(asset, state.currentInterval);
}

// ── Lightweight Charts integration ───────────────────────────────────────────
function initChart(containerId = "priceChart") {
  const el = document.getElementById(containerId);
  if (!el || !window.LightweightCharts) return;

  state.chart = LightweightCharts.createChart(el, {
    layout: { background: { color: "transparent" }, textColor: "#6b7a99" },
    grid:   { vertLines: { color: "rgba(255,255,255,0.04)" }, horzLines: { color: "rgba(255,255,255,0.04)" } },
    crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
    rightPriceScale: { borderColor: "rgba(255,255,255,0.07)" },
    timeScale: { borderColor: "rgba(255,255,255,0.07)", timeVisible: true, secondsVisible: false },
    width:  el.clientWidth,
    height: 340,
  });

  state.chartSeries = state.chart.addCandlestickSeries({
    upColor: "#10b981", downColor: "#ef4444",
    borderUpColor: "#10b981", borderDownColor: "#ef4444",
    wickUpColor: "#10b981", wickDownColor: "#ef4444",
  });

  window.addEventListener("resize", () => {
    if (state.chart) state.chart.applyOptions({ width: el.clientWidth });
  });
}

async function loadChartData(asset = state.currentAsset, interval = state.currentInterval) {
  if (!state.chartSeries) return;
  try {
    const res = await fetch(`https://api.binance.com/api/v3/klines?symbol=${asset}&interval=${interval}&limit=200`);
    const raw = await res.json();
    const candles = raw.map(k => ({
      time:  Math.floor(k[0] / 1000),
      open:  parseFloat(k[1]),
      high:  parseFloat(k[2]),
      low:   parseFloat(k[3]),
      close: parseFloat(k[4]),
    }));
    state.chartSeries.setData(candles);
    state.chart.timeScale().fitContent();
    updateLiveTicker(asset, candles[candles.length - 1]);
  } catch (e) {
    console.warn("Chart data failed:", e.message);
  }
}

function updateLiveTicker(asset, lastCandle) {
  const el = document.getElementById("livePrice");
  if (!el || !lastCandle) return;
  el.textContent = "$" + lastCandle.close.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

// ── Interval selector ─────────────────────────────────────────────────────────
function setInterval_(interval) {
  state.currentInterval = interval;
  document.querySelectorAll(".interval-btn").forEach(b => {
    b.classList.toggle("active", b.dataset.interval === interval);
  });
  loadChartData(state.currentAsset, interval);
}

// ── Upgrade ───────────────────────────────────────────────────────────────────
async function doUpgrade() {
  if (!isLoggedIn()) { window.location.href = "login.html"; return; }
  try {
    await api("POST", "/subscribe", { tier: "premium" });
    state.tier = "premium";
    localStorage.setItem("sp_tier", "premium");
    updateTierUI();
    buildAssetRow();
    loadStrategies();
    toast("Upgraded to Premium!", "success");
    const banner = document.getElementById("upgradeBanner");
    if (banner) banner.style.display = "none";
  } catch (e) {
    toast("Upgrade failed: " + e.message, "error");
  }
}

// ── Logout ────────────────────────────────────────────────────────────────────
function doLogout() {
  clearAuth();
  window.location.href = "home.html";
}

// ── UI helpers ────────────────────────────────────────────────────────────────
function setText(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val ?? "—";
}

function updateTierUI() {
  const nameEl = document.getElementById("tierName");
  if (nameEl) {
    nameEl.textContent = state.tier === "premium" ? "Premium ★" : "Free";
    nameEl.style.color = state.tier === "premium" ? "var(--amber)" : "var(--muted2)";
  }
  const emailEl = document.getElementById("userEmail");
  if (emailEl) emailEl.textContent = state.email;
  const banner = document.getElementById("upgradeBanner");
  if (banner) banner.style.display = state.tier === "premium" ? "none" : "flex";
}

// ── Sidebar nav ───────────────────────────────────────────────────────────────
function showSection(name) {
  document.querySelectorAll(".section").forEach(s => s.style.display = "none");
  const target = document.getElementById("section-" + name);
  if (target) target.style.display = "block";
  document.querySelectorAll(".sidebar-item").forEach(item => {
    item.classList.toggle("active", item.dataset.section === name);
  });
  if (name === "signals") { buildAssetRow(); }
  if (name === "strategies") { loadStrategies(); }
  if (name === "history") { updateHistoryTable(); }
}

// ── Sidebar mobile toggle ─────────────────────────────────────────────────────
function toggleSidebar() {
  const sidebar = document.querySelector(".sidebar");
  if (sidebar) sidebar.classList.toggle("open");
}

// ── Login form handler ────────────────────────────────────────────────────────
async function handleLogin(e) {
  e.preventDefault();
  const email = document.getElementById("loginEmail").value.trim();
  const pass  = document.getElementById("loginPass").value;
  const errEl = document.getElementById("loginError");
  const btn   = document.getElementById("loginBtn");
  errEl.textContent = "";
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Logging in…`;
  try {
    const data = await api("POST", "/users/login", { email, password: pass }, false);
    saveAuth({ ...data, email });
    window.location.href = "dashboard.html";
  } catch (e) {
    errEl.textContent = e.message;
    btn.disabled = false;
    btn.textContent = "Log in";
  }
}

// ── Register form handler ─────────────────────────────────────────────────────
async function handleRegister(e) {
  e.preventDefault();
  const email = document.getElementById("regEmail").value.trim();
  const pass  = document.getElementById("regPass").value;
  const errEl = document.getElementById("regError");
  const btn   = document.getElementById("regBtn");
  if (pass.length < 6) { errEl.textContent = "Password must be at least 6 characters"; return; }
  errEl.textContent = "";
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Creating account…`;
  try {
    const data = await api("POST", "/users/register", { email, password: pass }, false);
    saveAuth({ ...data, email });
    window.location.href = "dashboard.html";
  } catch (e) {
    errEl.textContent = e.message;
    btn.disabled = false;
    btn.textContent = "Create account";
  }
}

// ── Ticker tape data ──────────────────────────────────────────────────────────
async function loadTickerData() {
  const symbols = ["BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT","XRPUSDT"];
  const el = document.getElementById("tickerInner");
  if (!el) return;
  try {
    const res = await fetch("https://api.binance.com/api/v3/ticker/24hr?" +
      symbols.map(s => `symbols=${encodeURIComponent(JSON.stringify(s))}`).join("&"));
    const data = await res.json();
    const items = (Array.isArray(data) ? data : []).map(t => {
      const chg = parseFloat(t.priceChangePercent);
      return `<div class="ticker-item">
        <span class="ticker-sym">${t.symbol.replace("USDT","")}/USDT</span>
        <span class="ticker-price">$${parseFloat(t.lastPrice).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2})}</span>
        <span class="ticker-chg ${chg >= 0 ? "pos":"neg"}">${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%</span>
      </div>`;
    });
    // double for seamless loop
    el.innerHTML = items.join("") + items.join("");
  } catch(e) { /* ticker is non-critical */ }
}

// ── Auto-init per page ────────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  const page = document.body.dataset.page;

  if (page === "home") {
    loadTickerData();
  }

  if (page === "login" || page === "register") {
    redirectIfLoggedIn();
    const loginForm = document.getElementById("loginForm");
    const regForm   = document.getElementById("registerForm");
    if (loginForm)  loginForm.addEventListener("submit", handleLogin);
    if (regForm)    regForm.addEventListener("submit", handleRegister);
  }

  if (page === "dashboard") {
    if (redirectIfNotLoggedIn()) return;
    updateTierUI();
    loadDashboard();
    loadTickerData();
    showSection("overview");
    // Init chart after a tick so element is sized
    setTimeout(() => {
      initChart("priceChart");
      loadChartData(state.currentAsset, state.currentInterval);
    }, 100);
  }
});
