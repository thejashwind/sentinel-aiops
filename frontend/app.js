const CHAOS_DEFINITIONS = [
  {
    key: "app_unavailable",
    title: "Application Unavailable",
    description: "Forces ShopEase pages and /health to return HTTP 503 Service Unavailable.",
  },
  {
    key: "high_response_time",
    title: "High Response Time",
    description: "Injects a 2.5s artificial latency delay into ShopEase responses.",
  },
  {
    key: "db_failure",
    title: "Database Connection Failure",
    description: "Breaks ShopEase SQLite database connections on /products, /login, and /health.",
  },
  {
    key: "increased_error_rate",
    title: "Increased Error Rate",
    description: "Causes ~60% of ShopEase store requests to fail with HTTP 500 errors.",
  },
];

const state = {
  latestIncidentId: null,
  latestExecutionId: null,
  isBusy: false,
  busyLabel: "",
  authEnabled: null,
  lastAuthError: false,
  isRefreshing: false,
  refreshPromise: null,
  refreshSeq: 0,
};

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatTime(iso) {
  if (!iso) return "--";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function formatDuration(seconds) {
  if (seconds === null || seconds === undefined) return "In progress";
  if (seconds < 60) return `${Number(seconds).toFixed(2)}s`;
  const mins = Math.floor(seconds / 60);
  const rem = (seconds % 60).toFixed(1);
  return `${mins}m ${rem}s`;
}

function statusClass(status) {
  const s = String(status || "").toLowerCase();
  if (["healthy", "ok", "executed", "verified_recovered", "resolved", "recovered"].includes(s)) {
    return "status-ok";
  }
  if (["degraded", "pending_approval", "awaiting_approval", "skipped_healthy", "uncertain", "investigated", "recovering", "manual_review"].includes(s)) {
    return "status-warn";
  }
  if (["unhealthy", "unavailable", "failed", "escalated", "recovery_failed", "blocked_unauthorized", "blocked_cooldown", "blocked_max_retries", "rejected_by_human"].includes(s)) {
    return "status-danger";
  }
  return "status-neutral";
}

function showToast(message, kind = "info") {
  const el = document.getElementById("toast-banner");
  el.textContent = message;
  el.className = "toast";
  if (kind === "ok") el.classList.add("toast-ok");
  if (kind === "error") el.classList.add("toast-error");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => {
    el.classList.add("hidden");
  }, 5500);
}

function isStaticHosting() {
  return (
    window.location.hostname.endsWith("github.io") ||
    window.location.protocol === "file:"
  );
}

function normalizeBaseUrl(rawUrl) {
  const trimmed = String(rawUrl || "").trim().replace(/\/+$/, "");
  if (!trimmed || !/^https?:\/\//i.test(trimmed)) return "";
  try {
    const parsed = new URL(trimmed);
    if (!parsed.hostname) return "";
    let cleanPath = parsed.pathname.replace(/\/+$/, "");
    if (/\/api$/i.test(cleanPath)) {
      cleanPath = cleanPath.slice(0, -4).replace(/\/+$/, "");
    }
    return `${parsed.origin}${cleanPath}`;
  } catch {
    return "";
  }
}

function getApiBaseUrl() {
  return normalizeBaseUrl(localStorage.getItem("sentinel_api_base_url") || "");
}

function resolveApiUrl(path) {
  if (/^https?:\/\//i.test(path)) return path;
  const base = getApiBaseUrl();
  return `${base}${path}`;
}

function updateBackendUrlButton() {
  const btn = document.getElementById("btn-backend-url");
  if (!btn) return;
  const current = getApiBaseUrl();
  if (!isStaticHosting() && !current) {
    btn.classList.add("hidden");
    return;
  }
  btn.classList.remove("hidden");
  btn.textContent = current ? "Backend Connected" : "Set Backend URL";
  btn.className = current ? "btn btn-ghost btn-sm" : "btn btn-danger btn-sm";
}

function promptBackendUrl() {
  const entered = window.prompt(
    "Enter your deployed SENTINEL FastAPI HTTPS URL (for example https://sentinel.yourdomain.com). Leave empty to use same-origin:",
    getApiBaseUrl()
  );
  if (entered === null) return;
  const normalized = normalizeBaseUrl(entered);
  if (entered.trim() && !normalized) {
    showToast("Backend URL must start with http:// or https://", "error");
    return;
  }
  if (normalized) {
    localStorage.setItem("sentinel_api_base_url", normalized);
    showToast(`Backend URL set to ${normalized}`, "ok");
  } else {
    localStorage.removeItem("sentinel_api_base_url");
    showToast("Backend URL reset to same-origin.", "info");
  }
  loadDashboard({ force: true });
}

function getOperatorKey() {
  return sessionStorage.getItem("sentinel_operator_key") || "";
}

function renderChaosAuthStatus(authEnabled) {
  const bar = document.getElementById("chaos-auth-status");
  const badge = document.getElementById("chaos-auth-badge");
  const text = document.getElementById("chaos-auth-text");
  const actionBtn = document.getElementById("btn-chaos-operator-key");
  if (!bar || !badge || !text || !actionBtn) return;

  const hasKey = Boolean(getOperatorKey());
  let barClass = "chaos-auth-bar auth-neutral";
  let badgeClass = "status-badge status-neutral";
  let badgeText = "Auth: Offline";
  let msg = "Connect a live SENTINEL backend to verify operator authentication requirements.";
  let showBtn = false;
  let btnClass = "btn btn-danger btn-sm hidden";
  let btnText = "Set Operator Key";

  if (authEnabled === false) {
    barClass = "chaos-auth-bar auth-ok";
    badgeClass = "status-badge status-ok";
    badgeText = "Auth: Open";
    msg = "Server operator key authentication is disabled — Chaos Lab controls unlocked.";
  } else if (authEnabled === true && state.lastAuthError) {
    barClass = "chaos-auth-bar auth-danger";
    badgeClass = "status-badge status-danger";
    badgeText = "Auth Failed (401)";
    msg = "Invalid or missing Operator Key. Click Set Operator Key to authenticate for this tab session.";
    showBtn = true;
    btnClass = "btn btn-danger btn-sm";
    btnText = "Set Operator Key";
  } else if (authEnabled === true && !hasKey) {
    barClass = "chaos-auth-bar auth-warn";
    badgeClass = "status-badge status-warn";
    badgeText = "Operator Key Required";
    msg = "Operator authentication required — set SENTINEL_API_KEY for this tab session before toggling failures.";
    showBtn = true;
    btnClass = "btn btn-danger btn-sm";
    btnText = "Set Operator Key";
  } else if (authEnabled === true && hasKey) {
    barClass = "chaos-auth-bar auth-ok";
    badgeClass = "status-badge status-ok";
    badgeText = "Operator Key Set";
    msg = "Session key active (stored in sessionStorage for this tab only). Chaos Lab controls unlocked.";
    showBtn = true;
    btnClass = "btn btn-ghost btn-sm";
    btnText = "Update Key";
  }

  if (bar.className !== barClass) bar.className = barClass;
  if (badge.className !== badgeClass) badge.className = badgeClass;
  if (badge.textContent !== badgeText) badge.textContent = badgeText;
  if (text.textContent !== msg) text.textContent = msg;
  if (actionBtn.className !== btnClass) actionBtn.className = btnClass;
  if (actionBtn.textContent !== btnText) actionBtn.textContent = btnText;
  actionBtn.setAttribute("aria-hidden", showBtn ? "false" : "true");
}

function updateOperatorKeyButton(authEnabled) {
  if (authEnabled === false) {
    state.lastAuthError = false;
  }
  const btn = document.getElementById("btn-operator-key");
  if (btn) {
    if (!authEnabled) {
      btn.className = "btn btn-ghost hidden";
    } else {
      const hasKey = Boolean(getOperatorKey());
      btn.textContent = hasKey && !state.lastAuthError ? "Operator Key Set" : "Set Operator Key";
      btn.className = hasKey && !state.lastAuthError ? "btn btn-success btn-sm" : "btn btn-danger btn-sm";
    }
  }
  renderChaosAuthStatus(authEnabled);
}

function promptOperatorKey(reasonPrefix = "") {
  const basePrompt =
    "Enter the SENTINEL_API_KEY configured on the server (stored for this browser tab session only):";
  const promptText =
    typeof reasonPrefix === "string" && reasonPrefix.trim()
      ? `${reasonPrefix.trim()}\n\n${basePrompt}`
      : basePrompt;
  const entered = window.prompt(promptText, getOperatorKey());
  if (entered !== null) {
    const trimmed = entered.trim();
    state.lastAuthError = false;
    if (trimmed) {
      sessionStorage.setItem("sentinel_operator_key", trimmed);
      showToast("Operator key saved for this session.", "ok");
    } else {
      sessionStorage.removeItem("sentinel_operator_key");
      showToast("Operator key cleared.", "info");
    }
    updateOperatorKeyButton(state.authEnabled);
    return loadDashboard({ force: true });
  }
  updateOperatorKeyButton(state.authEnabled);
  return null;
}

async function apiJson(url, options = {}) {
  const key = getOperatorKey();
  const authHeader = key ? { "X-Sentinel-Key": key } : {};
  const resolvedUrl = resolveApiUrl(url);
  const response = await fetch(resolvedUrl, {
    headers: { "Content-Type": "application/json", ...authHeader, ...(options.headers || {}) },
    ...options,
  });
  const rawText = await response.text();
  let data = null;
  let parseError = null;
  if (rawText) {
    try {
      data = JSON.parse(rawText);
    } catch (err) {
      parseError = err;
    }
  }
  if (!response.ok) {
    const detail = data?.detail || data?.message || `HTTP ${response.status}`;
    const err = new Error(detail);
    err.data = data;
    err.status = response.status;
    throw err;
  }
  if (parseError || data === null) {
    const err = new Error(
      `Invalid JSON response from ${resolvedUrl} (HTTP ${response.status}): expected JSON payload.`
    );
    err.status = response.status;
    err.cause = parseError;
    throw err;
  }
  return data;
}

function updateShopEaseLink(rawUrl) {
  const link = document.getElementById("shopease-link");
  if (!link) return "";
  let publicUrl = normalizeBaseUrl(rawUrl);
  if (publicUrl) {
    try {
      const parsed = new URL(publicUrl);
      if (!parsed.hostname) publicUrl = "";
    } catch {
      publicUrl = "";
    }
  }
  if (publicUrl) {
    link.href = publicUrl;
    link.target = "_blank";
    link.rel = "noopener";
    link.classList.remove("is-disabled");
    link.setAttribute("aria-disabled", "false");
    link.removeAttribute("tabindex");
    link.title = `Open ShopEase (${publicUrl})`;
    return publicUrl;
  }
  link.href = "#";
  link.removeAttribute("target");
  link.removeAttribute("rel");
  link.classList.add("is-disabled");
  link.setAttribute("aria-disabled", "true");
  link.setAttribute("tabindex", "-1");
  link.title = "ShopEase public URL not configured";
  return "";
}

function renderOverview(overview, monitoring) {
  document.getElementById("kpi-total").textContent = overview.total_services ?? 0;
  document.getElementById("kpi-healthy").textContent = overview.healthy_services ?? 0;
  document.getElementById("kpi-unhealthy").textContent = overview.unhealthy_services ?? 0;
  document.getElementById("kpi-incidents").textContent = overview.active_incidents ?? 0;

  const publicUrl = updateShopEaseLink(monitoring?.public_url);
  const serviceName = monitoring?.service || "ShopEase";
  document.getElementById("overview-target").textContent = publicUrl
    ? `Target: ${serviceName} (${publicUrl})`
    : `Target: ${serviceName} — ShopEase public URL not configured`;

  const pill = document.getElementById("monitor-pill");
  if (monitoring.monitoring_running) {
    pill.textContent = `Monitoring Active • ${monitoring.interval_seconds}s`;
    pill.className = "pill status-ok";
  } else {
    pill.textContent = "Monitoring Stopped";
    pill.className = "pill status-danger";
  }
  document.getElementById("last-updated").textContent = `Updated: ${formatTime(new Date().toISOString())}`;
}

function renderLatencyChart(historyNewestFirst) {
  const container = document.getElementById("latency-chart");
  if (!historyNewestFirst || historyNewestFirst.length === 0) {
    container.innerHTML = '<p class="empty-state">Waiting for monitoring history...</p>';
    return;
  }

  const points = [...historyNewestFirst].reverse();
  const maxVal = Math.max(100, ...points.map((p) => Number(p.response_time_ms || 0)));
  const width = 560;
  const height = 140;
  const padX = 12;
  const padY = 14;
  const plotW = width - padX * 2;
  const plotH = height - padY * 2;

  const coords = points.map((pt, idx) => {
    const x = points.length === 1 ? width / 2 : padX + (idx / (points.length - 1)) * plotW;
    const val = Number(pt.response_time_ms || 0);
    const y = padY + plotH - (val / maxVal) * plotH;
    return { x, y, val, status: pt.status, time: formatTime(pt.timestamp) };
  });

  const polyline = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
  const thresholdY = padY + plotH - Math.min(1, 1000 / maxVal) * plotH;

  const dots = coords
    .map((c) => {
      const color = c.val > 1000 || c.status !== "healthy" ? "#fb7185" : "#38bdf8";
      return `<circle cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="3.6" fill="${color}"><title>${escapeHtml(c.time)}: ${c.val} ms (${escapeHtml(c.status)})</title></circle>`;
    })
    .join("");

  container.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" class="chart-svg" preserveAspectRatio="none" aria-label="Response time chart">
      <line x1="${padX}" y1="${thresholdY.toFixed(1)}" x2="${width - padX}" y2="${thresholdY.toFixed(1)}" stroke="rgba(251, 191, 36, 0.35)" stroke-dasharray="4 4" stroke-width="1" />
      <polyline fill="none" stroke="#38bdf8" stroke-width="2.2" points="${polyline}" />
      ${dots}
    </svg>
    <div class="chart-caption">
      <span>Oldest (${escapeHtml(coords[0].time)})</span>
      <span>Peak: ${Math.max(...points.map((p) => Number(p.response_time_ms || 0))).toFixed(1)} ms • Threshold: 1000 ms</span>
      <span>Latest (${escapeHtml(coords[coords.length - 1].time)})</span>
    </div>
  `;
}

function renderLiveMonitoring(monitoring) {
  document.getElementById("checks-counter").textContent = `Checks: ${monitoring.checks_completed ?? 0}`;
  document.getElementById("monitoring-interval").textContent = `Interval: ${monitoring.interval_seconds ?? "--"}s`;

  const latest = monitoring.latest_check;
  const statusEl = document.getElementById("live-status");

  if (!latest) {
    statusEl.textContent = "Waiting...";
    statusEl.className = "status-badge status-neutral";
    document.getElementById("live-db-status").textContent = "DB: -- • HTTP: --";
    document.getElementById("live-latency").textContent = "-- ms";
    document.getElementById("live-cpu").textContent = "-- %";
    document.getElementById("live-memory").textContent = "-- %";
    document.getElementById("live-error-rate").textContent = "-- %";
  } else {
    statusEl.textContent = String(latest.status).toUpperCase();
    statusEl.className = `status-badge ${statusClass(latest.status)}`;
    document.getElementById("live-db-status").textContent = `DB: ${latest.database_status} • HTTP: ${latest.http_status ?? "Unreachable"}`;

    const latency = Number(latest.response_time_ms || 0);
    document.getElementById("live-latency").textContent = `${latency.toFixed(1)} ms`;
    document.getElementById("live-latency-note").textContent = latency > 1000 ? "Exceeded 1000 ms threshold" : "Within 1000 ms threshold";

    const cpu = Math.min(100, Number(latest.cpu_percent || 0));
    const mem = Math.min(100, Number(latest.memory_percent || 0));
    const errRate = Math.min(100, Number(latest.error_rate_percent || 0));

    document.getElementById("live-cpu").textContent = `${cpu.toFixed(1)} %`;
    document.getElementById("bar-cpu").style.width = `${cpu}%`;
    document.getElementById("bar-cpu").className = `bar-fill ${cpu >= 90 ? "bar-danger" : cpu >= 75 ? "bar-warn" : ""}`;

    document.getElementById("live-memory").textContent = `${mem.toFixed(1)} %`;
    document.getElementById("bar-memory").style.width = `${mem}%`;
    document.getElementById("bar-memory").className = `bar-fill ${mem >= 90 ? "bar-danger" : mem >= 80 ? "bar-warn" : ""}`;
    document.getElementById("live-memory-mb").textContent = `${Number(latest.memory_used_mb || 0).toFixed(0)} MB used`;

    document.getElementById("live-error-rate").textContent = `${errRate.toFixed(1)} %`;
    document.getElementById("bar-error").style.width = `${errRate}%`;
  }

  renderLatencyChart(monitoring.history || []);

  const logs = monitoring.error_logs || [];
  document.getElementById("log-count").textContent = `${logs.length} error log(s)`;
  const logList = document.getElementById("error-logs-list");
  if (logs.length === 0) {
    logList.innerHTML = '<p class="empty-state">No application error logs collected yet.</p>';
  } else {
    logList.innerHTML = logs
      .map(
        (log) => `
        <div class="log-item">
          <div class="log-item-head">
            <strong>${escapeHtml(log.level)}</strong>
            <span>${escapeHtml(formatTime(log.log_timestamp))}</span>
          </div>
          <div>${escapeHtml(log.message)}</div>
        </div>
      `
      )
      .join("");
  }
}

function renderInvestigation(aiData) {
  const inv = aiData?.latest;
  const idBadge = document.getElementById("inv-id-badge");
  const sourceBadge = document.getElementById("inv-source-badge");
  const causeEl = document.getElementById("inv-root-cause");
  const evList = document.getElementById("inv-evidence");
  const impactEl = document.getElementById("inv-impact");
  const actionTitle = document.getElementById("inv-action-title");
  const actionIdEl = document.getElementById("inv-action-id");
  const actionReasonEl = document.getElementById("inv-action-reason");

  if (!inv) {
    state.latestIncidentId = null;
    idBadge.textContent = "No investigation yet";
    idBadge.className = "pill pill-neutral";
    sourceBadge.textContent = "Source: --";
    return;
  }

  state.latestIncidentId = inv.incident_id;
  idBadge.textContent = inv.is_uncertain
    ? `Incident #${inv.incident_id} • Uncertain`
    : `Incident #${inv.incident_id} • Diagnosed`;
  idBadge.className = `pill ${inv.is_uncertain ? "status-warn" : "pill-info"}`;
  sourceBadge.textContent = `Source: ${inv.analysis_source}`;

  causeEl.textContent = inv.likely_root_cause;
  causeEl.classList.remove("empty-state");

  const points = inv.evidence_collected?.summary_points || [];
  evList.innerHTML = points.length
    ? points.map((p) => `<li>${escapeHtml(p)}</li>`).join("")
    : '<li class="empty-state">No evidence summary points recorded.</li>';

  impactEl.textContent = inv.impact_on_application;
  impactEl.classList.remove("empty-state");

  const action = inv.recommended_recovery_action || {};
  actionTitle.textContent = action.title || "--";
  actionIdEl.textContent = action.action_id || "--";
  actionReasonEl.textContent = `Reason: ${inv.reason_for_selecting_action || "--"}`;
}

function renderRecovery(recData) {
  const select = document.getElementById("manual-action-select");
  if (select.options.length === 0 && Array.isArray(recData?.authorized_actions)) {
    select.innerHTML = recData.authorized_actions
      .map(
        (a) =>
          `<option value="${escapeHtml(a.action_id)}">${escapeHtml(a.title)} (${escapeHtml(a.action_id)})</option>`
      )
      .join("");
  }

  const latest = recData?.latest;
  const idBadge = document.getElementById("rec-id-badge");
  const timeBadge = document.getElementById("rec-time-badge");

  if (!latest) {
    state.latestExecutionId = null;
    idBadge.textContent = "No execution yet";
    idBadge.className = "pill pill-neutral";
    timeBadge.textContent = "Timestamp: --";
  } else {
    state.latestExecutionId = latest.id;
    idBadge.textContent = `Execution #${latest.id}`;
    idBadge.className = `pill ${statusClass(latest.status)}`;
    timeBadge.textContent = `Timestamp: ${formatTime(latest.timestamp)}`;

    document.getElementById("rec-action").textContent = latest.action_id;
    document.getElementById("rec-target").textContent = `Target: ${latest.target}`;

    const stEl = document.getElementById("rec-status");
    stEl.textContent = latest.status;
    stEl.className = `status-badge ${statusClass(latest.status)}`;
    document.getElementById("rec-triggered").textContent = `Trigger: ${latest.triggered_by}`;

    document.getElementById("rec-approval").textContent = latest.requires_approval ? "Required" : "Automatic";
    document.getElementById("rec-approved-by").textContent = `Reviewer: ${latest.approved_by || "--"}`;

    const resEl = document.getElementById("rec-result");
    resEl.textContent = latest.message;
    resEl.classList.remove("empty-state");
  }

  const pending = recData?.pending_approvals || [];
  const box = document.getElementById("pending-approvals-box");
  const list = document.getElementById("pending-approvals-list");
  if (pending.length === 0) {
    box.classList.add("hidden");
    list.innerHTML = "";
  } else {
    box.classList.remove("hidden");
    list.innerHTML = pending
      .map(
        (p) => `
        <div class="approval-row">
          <div>
            <strong>#${Number(p.id)} • ${escapeHtml(p.action_id)}</strong>
            <div class="muted-meta">${escapeHtml(p.message)}</div>
          </div>
          <div class="approval-actions">
            <button type="button" class="btn btn-success btn-sm" data-approve-id="${Number(p.id)}">Approve</button>
            <button type="button" class="btn btn-danger btn-sm" data-reject-id="${Number(p.id)}">Reject</button>
          </div>
        </div>
      `
      )
      .join("");
  }
}

function renderCompareSnapshot(statusElId, metaElId, snap) {
  const statusEl = document.getElementById(statusElId);
  const metaEl = document.getElementById(metaElId);
  if (!snap) {
    statusEl.textContent = "Not recorded";
    statusEl.className = "status-badge status-neutral";
    metaEl.textContent = "HTTP: -- • DB: -- • Latency: --";
    return;
  }
  const st = snap.status || "unknown";
  statusEl.textContent = String(st).toUpperCase();
  statusEl.className = `status-badge ${statusClass(st)}`;
  const httpStr = snap.http_status ?? "Unreachable";
  const dbStr = snap.database_status || "--";
  const latStr = snap.response_time_ms !== undefined && snap.response_time_ms !== null
    ? `${Number(snap.response_time_ms).toFixed(1)} ms`
    : "--";
  metaEl.textContent = `HTTP: ${httpStr} • DB: ${dbStr} • Latency: ${latStr}`;
}

function renderVerification(verData) {
  const ver = verData?.latest;
  const outcomeEl = document.getElementById("ver-outcome-badge");
  const retryEl = document.getElementById("ver-retry-badge");
  const msgEl = document.getElementById("ver-message");

  if (!ver) {
    renderCompareSnapshot("ver-before-status", "ver-before-meta", null);
    renderCompareSnapshot("ver-after-status", "ver-after-meta", null);
    outcomeEl.textContent = "Not verified yet";
    outcomeEl.className = "status-badge status-neutral";
    retryEl.textContent = "Retry: --";
    return;
  }

  renderCompareSnapshot("ver-before-status", "ver-before-meta", ver.before_recovery);
  renderCompareSnapshot("ver-after-status", "ver-after-meta", ver.after_recovery);

  const succeeded = Boolean(ver.app_working) && ver.outcome === "verified_recovered";
  outcomeEl.textContent = succeeded ? "RECOVERY SUCCEEDED" : "RECOVERY FAILED / ESCALATED";
  outcomeEl.className = `status-badge ${succeeded ? "status-ok" : "status-danger"}`;
  retryEl.textContent = ver.retry_performed
    ? `Retry ran: ${ver.retry_action_id}`
    : "Retry: None needed";

  msgEl.textContent = ver.message;
  msgEl.classList.remove("empty-state");
}

function renderChaosLab(chaosData) {
  const badge = document.getElementById("chaos-connection");
  const grid = document.getElementById("chaos-grid");
  const reachable = Boolean(chaosData?.reachable);
  const states = chaosData?.states || {};

  const connText = reachable ? "ShopEase Connected" : "ShopEase Unreachable";
  const connClass = reachable ? "pill status-ok" : "pill status-danger";
  if (badge.textContent !== connText) badge.textContent = connText;
  if (badge.className !== connClass) badge.className = connClass;

  const hasAllCards = CHAOS_DEFINITIONS.every((item) => {
    const card = grid.querySelector(`.chaos-card[data-chaos-card="${item.key}"]`);
    return (
      card &&
      card.querySelector("[data-chaos-badge]") &&
      card.querySelector(`button[data-chaos-key="${item.key}"][data-chaos-op="activate"]`) &&
      card.querySelector(`button[data-chaos-key="${item.key}"][data-chaos-op="deactivate"]`)
    );
  });

  if (!hasAllCards) {
    grid.innerHTML = CHAOS_DEFINITIONS.map((item) => {
      const active = Boolean(states[item.key]);
      return `
        <article class="chaos-card ${active ? "chaos-active" : ""}" data-chaos-card="${escapeHtml(item.key)}">
          <div class="chaos-top">
            <h4>${escapeHtml(item.title)}</h4>
            <span class="status-badge ${active ? "status-danger" : "status-ok"}" data-chaos-badge>
              ${active ? "ACTIVE" : "INACTIVE"}
            </span>
          </div>
          <p class="chaos-desc">${escapeHtml(item.description)}</p>
          <div class="chaos-buttons">
            <button type="button" class="btn btn-danger btn-sm" data-chaos-key="${escapeHtml(item.key)}" data-chaos-op="activate" ${!reachable || active ? "disabled" : ""}>
              Activate
            </button>
            <button type="button" class="btn btn-success btn-sm" data-chaos-key="${escapeHtml(item.key)}" data-chaos-op="deactivate" ${!reachable || !active ? "disabled" : ""}>
              Deactivate
            </button>
          </div>
        </article>
      `;
    }).join("");
    return;
  }

  for (const item of CHAOS_DEFINITIONS) {
    const active = Boolean(states[item.key]);
    const card = grid.querySelector(`.chaos-card[data-chaos-card="${item.key}"]`);
    const statusBadge = card.querySelector("[data-chaos-badge]");
    const activateBtn = card.querySelector(`button[data-chaos-key="${item.key}"][data-chaos-op="activate"]`);
    const deactivateBtn = card.querySelector(`button[data-chaos-key="${item.key}"][data-chaos-op="deactivate"]`);

    const targetCardClass = active ? "chaos-card chaos-active" : "chaos-card";
    if (card.className !== targetCardClass) card.className = targetCardClass;

    const badgeText = active ? "ACTIVE" : "INACTIVE";
    const badgeClass = `status-badge ${active ? "status-danger" : "status-ok"}`;
    if (statusBadge.textContent.trim() !== badgeText) statusBadge.textContent = badgeText;
    if (statusBadge.className !== badgeClass) statusBadge.className = badgeClass;

    const disableActivate = !reachable || active;
    const disableDeactivate = !reachable || !active;
    if (activateBtn.disabled !== disableActivate) activateBtn.disabled = disableActivate;
    if (deactivateBtn.disabled !== disableDeactivate) deactivateBtn.disabled = disableDeactivate;
  }
}

function renderIncidentHistory(historyData) {
  const incidents = historyData?.incidents || [];
  document.getElementById("history-count").textContent = `${historyData?.count ?? incidents.length} incident(s) recorded`;
  const tbody = document.getElementById("history-tbody");

  if (incidents.length === 0) {
    tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No incidents recorded in SQLite yet.</td></tr>';
    return;
  }

  tbody.innerHTML = incidents
    .map((inc) => {
      const actions = inc.actions_performed || [];
      const actionsHtml = actions.length
        ? `<div class="action-chip-list">${actions
            .map(
              (a) =>
                `<span class="action-chip">${escapeHtml(a.action_id)} (${escapeHtml(a.status)})</span>`
            )
            .join("")}</div>`
        : `<span class="muted-meta">Recommended: ${escapeHtml(inc.recommended_action_id || "--")}</span>`;

      const recoveryLabel =
        inc.recovery_time_seconds !== null && inc.recovery_time_seconds !== undefined
          ? formatDuration(inc.recovery_time_seconds)
          : inc.status === "escalated"
          ? "Escalated"
          : "Pending";

      return `
        <tr>
          <td>
            <strong>#${Number(inc.id)}</strong>
            <div class="muted-meta">${escapeHtml(formatTime(inc.created_at))}</div>
            <div class="muted-meta">${escapeHtml(inc.symptom_category)}</div>
          </td>
          <td>${escapeHtml(inc.root_cause || inc.description)}</td>
          <td>${actionsHtml}</td>
          <td>
            <span class="status-badge ${statusClass(inc.status)}">${escapeHtml(inc.status)}</span>
            <div class="muted-meta">Outcome: ${escapeHtml(inc.recovery_outcome)}</div>
          </td>
          <td class="mono-text">${escapeHtml(recoveryLabel)}</td>
          <td>
            <button type="button" class="btn btn-ghost btn-sm" data-timeline-id="${Number(inc.id)}">
              View Timeline
            </button>
          </td>
        </tr>
      `;
    })
    .join("");
}

async function loadDashboard({ force = false } = {}) {
  updateBackendUrlButton();

  if (isStaticHosting() && !getApiBaseUrl()) {
    state.authEnabled = null;
    updateOperatorKeyButton(null);
    updateShopEaseLink("");
    const pill = document.getElementById("monitor-pill");
    pill.textContent = "Connect Backend";
    pill.className = "pill status-warn";
    document.getElementById("overview-target").textContent =
      "Static GitHub Pages mode — click 'Set Backend URL' to connect your FastAPI server";
    renderChaosLab({ reachable: false, states: {} });
    return;
  }

  if (state.refreshPromise && !force) {
    return state.refreshPromise;
  }

  const seq = ++state.refreshSeq;
  state.isRefreshing = true;

  const refreshTask = (async () => {
    const summaryPromise = apiJson("/api/dashboard/summary");
    const chaosPromise = apiJson("/api/chaos/failures").catch((err) => {
      console.error("SENTINEL chaos status sync error:", err);
      return { reachable: false, states: {}, error: err.message };
    });

    try {
      const summary = await summaryPromise;
      if (seq !== state.refreshSeq) return;
      state.authEnabled = Boolean(summary.auth_enabled);
      updateOperatorKeyButton(state.authEnabled);
      renderOverview(summary.overview, summary.monitoring);
      renderLiveMonitoring(summary.monitoring);
      renderInvestigation(summary.ai_investigation);
      renderRecovery(summary.autonomous_recovery);
      renderVerification(summary.verification);
      renderIncidentHistory(summary.incident_history);
    } catch (err) {
      if (seq !== state.refreshSeq) return;
      console.error("SENTINEL dashboard sync error:", err);
      state.authEnabled = null;
      updateOperatorKeyButton(null);
      updateShopEaseLink("");
      const pill = document.getElementById("monitor-pill");
      pill.textContent = "Backend Offline";
      pill.className = "pill status-danger";
      showToast(`Failed to sync dashboard: ${err.message}`, "error");
    }

    const chaos = await chaosPromise;
    if (seq !== state.refreshSeq) return;
    renderChaosLab(chaos);
  })().finally(() => {
    if (state.refreshSeq === seq) {
      state.isRefreshing = false;
      state.refreshPromise = null;
    }
  });

  state.refreshPromise = refreshTask;
  return refreshTask;
}

async function runWithBusy(fn, actionLabel = "Another operation") {
  if (state.isBusy) {
    showToast(
      `${state.busyLabel || "Another operation"} is currently running. Please wait until it completes.`,
      "info"
    );
    return false;
  }
  state.isBusy = true;
  state.busyLabel = actionLabel;
  document.body.classList.add("is-action-busy");
  try {
    await fn();
    return true;
  } finally {
    state.isBusy = false;
    state.busyLabel = "";
    document.body.classList.remove("is-action-busy");
  }
}

async function handleInvestigate() {
  const report = await apiJson("/api/recovery/investigate", { method: "POST" });
  showToast(
    report.is_uncertain
      ? `Incident #${report.incident_id}: Cause uncertain (manual investigation selected).`
      : `Incident #${report.incident_id} diagnosed -> ${report.recommended_recovery_action.action_id}`,
    report.is_uncertain ? "info" : "ok"
  );
  await loadDashboard({ force: true });
  return report;
}

async function handleExecuteRecommended() {
  if (!state.latestIncidentId) {
    showToast("Run AI Investigation first so SENTINEL knows which incident to recover.", "error");
    return null;
  }
  const res = await apiJson(`/api/executor/execute-from-investigation/${state.latestIncidentId}`, {
    method: "POST",
  });
  showToast(
    `Execution #${res.id} (${res.action_id}): ${res.status}`,
    res.status === "executed" ? "ok" : "info"
  );
  await loadDashboard({ force: true });
  return res;
}

async function handleVerify() {
  const payload = {
    incident_id: state.latestIncidentId,
    execution_id: state.latestExecutionId,
    allow_retry: true,
  };
  const ver = await apiJson("/api/verification/verify", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  showToast(
    ver.message,
    ver.outcome === "verified_recovered" ? "ok" : "error"
  );
  await loadDashboard({ force: true });
  return ver;
}

async function handleAutonomousCycle() {
  showToast("Step 1/3: Running AI Investigation...", "info");
  const inv = await apiJson("/api/recovery/investigate", { method: "POST" });
  await loadDashboard({ force: true });

  if (inv.is_uncertain) {
    showToast(
      `Cycle stopped safely: Incident #${inv.incident_id} root cause is uncertain.`,
      "info"
    );
    return;
  }

  showToast(`Step 2/3: Executing ${inv.recommended_recovery_action.action_id}...`, "info");
  const exec = await apiJson(`/api/executor/execute-from-investigation/${inv.incident_id}`, {
    method: "POST",
  });
  await loadDashboard({ force: true });

  if (exec.status === "pending_approval") {
    showToast("Sensitive action queued for human approval in Section 04.", "info");
    return;
  }

  showToast("Step 3/3: Verifying ShopEase recovery...", "info");
  const ver = await apiJson("/api/verification/verify", {
    method: "POST",
    body: JSON.stringify({
      incident_id: inv.incident_id,
      execution_id: exec.id,
      allow_retry: true,
    }),
  });
  await loadDashboard({ force: true });

  showToast(
    ver.outcome === "verified_recovered"
      ? `Autonomous cycle complete: Incident #${inv.incident_id} resolved!`
      : `Autonomous cycle escalated Incident #${inv.incident_id}: recovery verification failed.`,
    ver.outcome === "verified_recovered" ? "ok" : "error"
  );
}

async function openTimelineModal(incidentId) {
  const data = await apiJson(`/api/incidents/${incidentId}/timeline`);
  const inc = data.incident;
  const timeline = data.timeline || [];

  document.getElementById("modal-title").textContent = `Incident #${inc.id} Timeline`;
  document.getElementById("modal-subtitle").textContent =
    `${inc.symptom_category} • Status: ${inc.status} • Outcome: ${inc.recovery_outcome}`;

  const body = document.getElementById("modal-body");
  const timelineHtml = timeline.length
    ? `<div class="timeline-list">${timeline
        .map(
          (item) => `
          <div class="timeline-item stage-${escapeHtml(item.stage)}">
            <div class="timeline-head">
              <span class="status-badge ${statusClass(item.stage === "resolved" ? "resolved" : item.stage === "escalated" ? "escalated" : "investigated")}">
                ${escapeHtml(item.stage)}
              </span>
              <span class="muted-meta">${escapeHtml(item.actor)} • ${escapeHtml(formatTime(item.timestamp))}</span>
            </div>
            <div>${escapeHtml(item.summary)}</div>
          </div>
        `
        )
        .join("")}</div>`
    : '<p class="empty-state">No timeline steps recorded for this incident.</p>';

  body.innerHTML = `
    <div class="detail-block">
      <h4>Root Cause Investigation</h4>
      <p>${escapeHtml(inc.root_cause || inc.description)}</p>
    </div>
    <div class="detail-block">
      <h4>Chronological Event Timeline</h4>
      ${timelineHtml}
    </div>
  `;

  document.getElementById("timeline-modal").classList.remove("hidden");
}

function closeTimelineModal() {
  document.getElementById("timeline-modal").classList.add("hidden");
}

function wireEvents() {
  document.getElementById("btn-backend-url").addEventListener("click", promptBackendUrl);
  document.getElementById("btn-operator-key").addEventListener("click", () => promptOperatorKey());
  const chaosKeyBtn = document.getElementById("btn-chaos-operator-key");
  if (chaosKeyBtn) {
    chaosKeyBtn.addEventListener("click", () => promptOperatorKey());
  }
  document.getElementById("shopease-link").addEventListener("click", (e) => {
    const link = e.currentTarget;
    if (link.getAttribute("aria-disabled") === "true" || !normalizeBaseUrl(link.getAttribute("href"))) {
      e.preventDefault();
      showToast("ShopEase public URL not configured.", "info");
    }
  });
  document.getElementById("btn-refresh").addEventListener("click", () => loadDashboard());
  document.getElementById("btn-investigate").addEventListener("click", () =>
    runWithBusy(async () => {
      try {
        await handleInvestigate();
      } catch (err) {
        showToast(`Investigation failed: ${err.message}`, "error");
      }
    }, "AI Investigation")
  );
  document.getElementById("btn-execute-recommended").addEventListener("click", () =>
    runWithBusy(async () => {
      try {
        await handleExecuteRecommended();
      } catch (err) {
        showToast(`Execution failed: ${err.message}`, "error");
        await loadDashboard({ force: true });
      }
    }, "Recovery execution")
  );
  document.getElementById("btn-execute-selected").addEventListener("click", () =>
    runWithBusy(async () => {
      const actionId = document.getElementById("manual-action-select").value;
      if (!actionId) return;
      try {
        const res = await apiJson("/api/executor/execute", {
          method: "POST",
          body: JSON.stringify({
            action_id: actionId,
            incident_id: state.latestIncidentId,
          }),
        });
        showToast(`Action '${actionId}': ${res.status}`, res.status === "executed" ? "ok" : "info");
      } catch (err) {
        showToast(`Action blocked/failed: ${err.message}`, "error");
      }
      await loadDashboard({ force: true });
    }, "Manual recovery action")
  );
  document.getElementById("btn-verify").addEventListener("click", () =>
    runWithBusy(async () => {
      try {
        await handleVerify();
      } catch (err) {
        showToast(`Verification failed: ${err.message}`, "error");
      }
    }, "Recovery verification")
  );
  document.getElementById("btn-auto-cycle").addEventListener("click", () =>
    runWithBusy(async () => {
      try {
        await handleAutonomousCycle();
      } catch (err) {
        showToast(`Autonomous cycle error: ${err.message}`, "error");
        await loadDashboard({ force: true });
      }
    }, "Autonomous recovery cycle")
  );

  // Delegated Chaos Lab buttons
  document.getElementById("chaos-grid").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-chaos-key][data-chaos-op]");
    if (!btn) return;
    const key = btn.getAttribute("data-chaos-key");
    const op = btn.getAttribute("data-chaos-op");
    let authRequired = false;
    runWithBusy(async () => {
      try {
        await apiJson(`/api/chaos/failures/${key}/${op}`, { method: "POST" });
        state.lastAuthError = false;
        updateOperatorKeyButton(state.authEnabled);
        showToast(`Chaos Lab: ${key} ${op}d.`, op === "activate" ? "info" : "ok");
      } catch (err) {
        console.error("SENTINEL Chaos Lab error:", err.status || err.message);
        if (err.status === 401) {
          authRequired = true;
          state.lastAuthError = true;
          if (state.authEnabled === null) {
            state.authEnabled = true;
          }
          updateOperatorKeyButton(state.authEnabled);
          showToast(
            "Operator authentication required (HTTP 401). Configure your SENTINEL Operator Key.",
            "error"
          );
        } else {
          showToast(`Chaos Lab error: ${err.message}`, "error");
        }
      }
      await loadDashboard({ force: true });
    }, "Chaos Lab action").then((ran) => {
      if (ran && authRequired) {
        promptOperatorKey("Chaos Lab request failed (HTTP 401): Invalid or missing X-Sentinel-Key.");
      }
    });
  });

  // Delegated Human Approvals buttons
  document.getElementById("pending-approvals-list").addEventListener("click", (e) => {
    const appBtn = e.target.closest("[data-approve-id]");
    const rejBtn = e.target.closest("[data-reject-id]");
    if (!appBtn && !rejBtn) return;

    const id = appBtn ? appBtn.getAttribute("data-approve-id") : rejBtn.getAttribute("data-reject-id");
    const op = appBtn ? "approve" : "reject";
    runWithBusy(async () => {
      try {
        const res = await apiJson(`/api/executor/approvals/${id}/${op}`, {
          method: "POST",
          body: JSON.stringify({ reviewer: "human_operator" }),
        });
        showToast(`Execution #${id} ${op}d (${res.status}).`, op === "approve" ? "ok" : "info");
      } catch (err) {
        showToast(`Approval error: ${err.message}`, "error");
      }
      await loadDashboard({ force: true });
    }, "Approval decision");
  });

  // Delegated Timeline modal trigger
  document.getElementById("history-tbody").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-timeline-id]");
    if (!btn) return;
    const id = Number(btn.getAttribute("data-timeline-id"));
    openTimelineModal(id).catch((err) => showToast(`Timeline error: ${err.message}`, "error"));
  });

  document.getElementById("modal-close").addEventListener("click", closeTimelineModal);
  document.getElementById("modal-backdrop").addEventListener("click", closeTimelineModal);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeTimelineModal();
  });
}

document.addEventListener("DOMContentLoaded", () => {
  const params = new URLSearchParams(window.location.search);
  const queryApi = normalizeBaseUrl(params.get("api") || "");
  if (queryApi) {
    localStorage.setItem("sentinel_api_base_url", queryApi);
  }
  wireEvents();
  loadDashboard();
  setInterval(() => {
    if (!state.isBusy && !state.isRefreshing) {
      loadDashboard();
    }
  }, 3000);
});
