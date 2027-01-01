const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const esc = (v) =>
  String(v === null || v === undefined ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const money = (n) =>
  "$" + Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 2 });

const cap = (s) => String(s || "").replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

const dt = (v) => {
  if (!v) return "—";
  const d = new Date(v);
  if (isNaN(d)) return "—";
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
};

const dtt = (v) => {
  if (!v) return "—";
  const d = new Date(v);
  if (isNaN(d)) return "—";
  return d.toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" });
};

const relative = (v) => {
  if (!v) return "—";
  const diff = new Date(v).getTime() - Date.now();
  const abs = Math.abs(diff);
  const day = 86400000;
  if (abs < 3600000) return diff > 0 ? "in under an hour" : "less than an hour ago";
  if (abs < day) {
    const h = Math.round(abs / 3600000);
    return diff > 0 ? `in ${h} hour${h > 1 ? "s" : ""}` : `${h} hour${h > 1 ? "s" : ""} ago`;
  }
  const d = Math.round(abs / day);
  return diff > 0 ? `in ${d} day${d > 1 ? "s" : ""}` : `${d} day${d > 1 ? "s" : ""} ago`;
};

const toLocalInput = (v) => {
  if (!v) return "";
  const d = new Date(v);
  if (isNaN(d)) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

const fromLocalInput = (v) => (v ? new Date(v).toISOString() : "");
const localInputDefault = (daysFromNow) => toLocalInput(new Date(Date.now() + daysFromNow * 86400000));

const bd = (s) => {
  const t = cap(String(s === null || s === undefined || s === "" ? "—" : s));
  const ok = /^(approved|active|sent|logged|published|completed|won|enabled|connected|eligible|confirmed|paid|account assigned|delivered|winner|verified|yes|recorded|payment collection open|confirmed participant)/i.test(t);
  const bad = /^(rejected|failed|suspended|disabled|not eligible|disqualified|no$|inactive)/i.test(t);
  return `<span class="b ${ok ? "ok" : bad ? "bd" : "wt"}">${esc(t)}</span>`;
};

// ME is the Client Area identity; ADMIN_ME is the Admin Panel identity. They are
// separate accounts with separate cookies, so both can be signed in at once.
let ME = null;
let ADMIN_ME = null;
let ME_ERROR = null;
let ADMIN_ME_ERROR = null;
let ME_CHECKED = false;
let AUTH_NOTICE = "";
let SITE = null;
let SITE_AT = 0;

const ADMIN_ROLES = ["admin", "owner"];
const isAdminRole = (role) => ADMIN_ROLES.includes(role);
const isAdmin = () => !!ADMIN_ME && isAdminRole(ADMIN_ME.role);
const isOwner = () => !!ADMIN_ME && ADMIN_ME.role === "owner";
const areaOf = (path, opts) => (opts && opts.area) || (path.startsWith("/api/admin/") ? "admin" : "client");
const setIdentity = (area, user) => {
  if (area === "admin") ADMIN_ME = user;
  else ME = user;
};
const refreshing = { client: null, admin: null };
const refreshTimers = { client: null, admin: null };
const tokenExpiresAt = { client: 0, admin: 0 };

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const RETRY_STATUS = [500, 502, 503, 504];
const RETRY_DELAYS = [400, 900, 1800, 3200, 4500];

async function readJsonSafe(res) {
  try {
    return await res.json();
  } catch (e) {
    return null;
  }
}

function scheduleRefresh(area, seconds) {
  clearTimeout(refreshTimers[area]);
  refreshTimers[area] = null;
  if (!seconds || seconds <= 0) return;
  tokenExpiresAt[area] = Date.now() + seconds * 1000;
  const run = async () => {
    const r = await refreshSession(area);
    if (!r.ok && !r.terminal) {
      scheduleRefresh(area, 75);
    } else if (!r.ok) {
      tokenExpiresAt[area] = 0;
    }
  };
  refreshTimers[area] = setTimeout(run, Math.max(5000, Math.floor(seconds * 1000 * 0.8)));
}

function applySessionMeta(data, area) {
  const resolved = area || (data && (data.realm || data.area)) || "client";
  if (data && typeof data.expires_in === "number" && data.expires_in > 0) scheduleRefresh(resolved, data.expires_in);
}

function resetSessionState(area = "client") {
  setIdentity(area, null);
  if (area === "admin") ADMIN_ME_ERROR = null;
  else ME_ERROR = null;
  ME_CHECKED = true;
  clearTimeout(refreshTimers[area]);
  refreshTimers[area] = null;
  tokenExpiresAt[area] = 0;
}

async function performRefresh(area) {
  // Another tab may have refreshed while this one waited for the lock; reuse that session.
  let check;
  try {
    check = await fetch(`/api/auth/me?area=${area}`, { credentials: "same-origin" });
  } catch (e) {
    return { ok: false, terminal: false, message: "We couldn't reach the server to verify your session. Check your connection and try again." };
  }
  if (check.ok) {
    const d = await readJsonSafe(check);
    if (d && d.user) {
      setIdentity(area, d.user);
      if (area === "admin") ADMIN_ME_ERROR = null;
      else ME_ERROR = null;
      applySessionMeta(d, area);
    }
    return { ok: true };
  }
  if (check.status >= 500) {
    return { ok: false, terminal: false, message: "The server is temporarily unavailable, so your session couldn't be refreshed. Please try again in a moment." };
  }

  let res;
  try {
    res = await fetch(`/api/auth/refresh?area=${area}`, { method: "POST", credentials: "same-origin" });
  } catch (e) {
    return { ok: false, terminal: false, message: "We couldn't reach the server to refresh your session. Check your connection and try again." };
  }
  const data = await readJsonSafe(res);
  if (res.ok) {
    applySessionMeta(data, area);
    return { ok: true };
  }
  const detail = data && data.detail;
  const message = typeof detail === "string" ? detail : detail && detail.message;
  const code = (detail && detail.code) || "HTTP_" + res.status;
  if (res.status === 401) {
    return { ok: false, terminal: true, code, message: message || "Your session has expired. Please sign in again." };
  }
  if (res.status === 403) {
    return { ok: false, terminal: true, code, message: message || "This account is not available. Please contact support." };
  }
  return { ok: false, terminal: false, message: message || "Your session couldn't be refreshed right now. Please try again." };
}

function refreshSession(area = "client") {
  if (!refreshing[area]) {
    const run = async () => {
      try {
        return await performRefresh(area);
      } finally {
        refreshing[area] = null;
      }
    };
    refreshing[area] = navigator.locks && navigator.locks.request
      ? navigator.locks.request(`fx-auth-refresh-${area}`, run)
      : run();
  }
  return refreshing[area];
}

async function api(path, opts = {}) {
  const method = (opts.method || "GET").toUpperCase();
  const init = { method, credentials: "same-origin", headers: {} };
  if (opts.body instanceof FormData) {
    init.body = opts.body;
  } else if (opts.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(opts.body);
  }
  const area = areaOf(path, opts);
  const authEndpoint = path.startsWith("/api/auth/");
  const skipRefresh =
    path.startsWith("/api/auth/login") ||
    path.startsWith("/api/auth/refresh") ||
    path.startsWith("/api/auth/logout") ||
    path.startsWith("/api/auth/2fa/verify");
  const delays = method === "GET" && !skipRefresh ? RETRY_DELAYS : [];

  let res = null;
  for (let attempt = 0; ; attempt += 1) {
    try {
      res = await fetch(path, init);
    } catch (e) {
      if (attempt < delays.length) {
        await sleep(delays[attempt]);
        continue;
      }
      const err = new Error("Network error. Please check your connection and try again.");
      err.code = "NETWORK";
      err.transient = true;
      throw err;
    }
    if (attempt < delays.length && RETRY_STATUS.includes(res.status)) {
      // A structured 500 from the API is a real bug, not a booting upstream.
      if (res.status === 500 && (res.headers.get("content-type") || "").includes("application/json")) break;
      await sleep(delays[attempt]);
      continue;
    }
    break;
  }

  if (res.status === 401 && !opts._retried && !skipRefresh) {
    const hadSession = area === "admin" ? !!ADMIN_ME : !!ME;
    const r = await refreshSession(area);
    if (r.ok) return api(path, { ...opts, _retried: true, area });
    if (!r.terminal) {
      const err = new Error(r.message || "We couldn't verify your session right now. Please try again.");
      err.code = "AUTH_CHECK_FAILED";
      err.status = 0;
      err.transient = true;
      throw err;
    }
    if (!authEndpoint) setIdentity(area, null);
    const err = new Error(r.message || "Your session has expired. Please sign in again.");
    err.code = r.code || "SESSION_EXPIRED";
    err.status = 401;
    err.sessionExpired = true;
    if (hadSession) AUTH_NOTICE = err.message;
    throw err;
  }

  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    data = null;
  }
  if (!res.ok) {
    const d = data && data.detail ? data.detail : {};
    const err = new Error(typeof d === "string" ? d : d.message || "Something went wrong. Please try again.");
    err.code = (d && d.code) || "HTTP_" + res.status;
    err.fields = (d && d.fields) || {};
    err.status = res.status;
    if (RETRY_STATUS.includes(res.status)) err.transient = true;
    if (res.status === 401 && !authEndpoint) {
      setIdentity(area, null);
      err.sessionExpired = true;
    }
    throw err;
  }
  return data;
}

async function fetchIdentity(area) {
  try {
    const d = await api(`/api/auth/me?area=${area}`, { area });
    applySessionMeta(d, area);
    return { user: d.user || null, error: null };
  } catch (err) {
    if (err && (err.sessionExpired || err.status === 401)) return { user: null, error: null };
    return { user: null, error: err || new Error("We couldn't verify your session right now.") };
  }
}

async function loadMe() {
  ME_ERROR = null;
  ADMIN_ME_ERROR = null;
  const [client, admin] = await Promise.all([fetchIdentity("client"), fetchIdentity("admin")]);
  ME = client.user;
  ADMIN_ME = admin.user;
  ME_ERROR = client.error;
  ADMIN_ME_ERROR = admin.error;
  ME_CHECKED = true;
  return ME;
}

async function loadSite(force = false) {
  if (SITE && !force && Date.now() - SITE_AT < 15000) return SITE;
  const [site, packages, faqs, firms, accountTypes, paymentMethods] = await Promise.all([
    api("/api/public/site"),
    api("/api/packages"),
    api("/api/public/faqs"),
    api("/api/public/partner-firms"),
    api("/api/public/account-types"),
    api("/api/public/payment-methods"),
  ]);
  SITE = {
    settings: site.settings || {},
    stats: site.stats || {},
    packages: packages.items || [],
    faqs: faqs.items || [],
    firms: firms.items || [],
    accountTypes: accountTypes.items || [],
    paymentMethods: paymentMethods.items || [],
  };
  SITE_AT = Date.now();
  return SITE;
}

let _tsTimer = null;
function T(msg, type = "ok") {
  const el = $("#ts");
  if (!el) return;
  el.textContent = msg;
  el.style.display = "block";
  el.style.borderColor = type === "e" ? "#7a2540" : "var(--blue)";
  clearTimeout(_tsTimer);
  _tsTimer = setTimeout(() => {
    el.style.display = "none";
  }, 4200);
}

function M(html, size = "") {
  const md = $("#md");
  md.innerHTML = `<div class="card ${size}">${html}</div>`;
  md.classList.add("on");
  const first = md.querySelector("input,select,textarea,button");
  if (first) setTimeout(() => first.focus(), 30);
}

function X() {
  const md = $("#md");
  if (!md) return;
  md.classList.remove("on");
  md.innerHTML = "";
}

function copyText(text) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => T("Copied to clipboard.")).catch(() => T("Copy failed.", "e"));
  } else {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      T("Copied to clipboard.");
    } catch (e) {
      T("Copy failed.", "e");
    }
    ta.remove();
  }
}

function Tb(headers, rows, emptyText = "No records yet.") {
  if (!rows || !rows.length) {
    return `<div class="empty">${esc(emptyText)}</div>`;
  }
  return `<div class="sc"><table><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows
    .map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`)
    .join("")}</tbody></table></div>`;
}

function pgBar(page, pages, fn) {
  if (!pages || pages <= 1) return "";
  return `<div class="row" style="margin:10px 0;justify-content:flex-end">
    <button class="btn o s" ${page <= 1 ? "disabled" : ""} onclick="${fn}(${page - 1})">Prev</button>
    <span class="m">Page ${page} of ${pages}</span>
    <button class="btn o s" ${page >= pages ? "disabled" : ""} onclick="${fn}(${page + 1})">Next</button>
  </div>`;
}

function formMsg(form, text, type = "e") {
  const box = form.querySelector(".ms");
  if (!box) return;
  box.className = "ms " + (type === "s" ? "s" : type === "e" ? "e" : "");
  box.textContent = text || "";
}

function clearErrors(form) {
  form.querySelectorAll("em[data-f]").forEach((e) => (e.textContent = ""));
}

function applyFieldErrors(form, err) {
  if (err && err.fields) {
    Object.entries(err.fields).forEach(([k, v]) => {
      const em = form.querySelector(`em[data-f="${esc(k)}"]`);
      if (em) em.textContent = v;
    });
  }
  formMsg(form, (err && err.message) || "Something went wrong.", "e");
}

async function busy(btn, fn) {
  if (!btn) return fn();
  const old = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span>';
  try {
    return await fn();
  } finally {
    btn.disabled = false;
    btn.innerHTML = old;
  }
}

function passwordStrength(pw) {
  let score = 0;
  if (!pw) return 0;
  if (pw.length >= 10) score += 2;
  else if (pw.length >= 6) score += 1;
  if (/[A-Za-z]/.test(pw) && /\d/.test(pw)) score += 1;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score += 1;
  if (/[^A-Za-z0-9]/.test(pw) && pw.length >= 12) score += 1;
  return Math.min(4, score);
}

function setPwStrength(input, barSel) {
  const bar = $(barSel);
  if (!bar) return;
  const s = passwordStrength(input.value);
  const map = ["0%", "25%", "50%", "75%", "100%"];
  bar.style.width = map[s];
  bar.style.background = s >= 3 ? "var(--blue)" : s === 2 ? "#f0b429" : s === 1 ? "#ff9db0" : "var(--blue)";
}

function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

function render(html) {
  const app = $("#app");
  app.innerHTML = html;
  const first = app.firstElementChild;
  if (first && first.classList.contains("page-fade")) first.classList.add("in");
  if (typeof initSiteUI === "function") {
    try {
      initSiteUI();
    } catch (err) {
      console.error("[v0] initSiteUI failed", err);
    }
  }
}

function loadingView(label = "Loading…") {
  return `<div class="loading"><span class="spinner"></span><p>${esc(label)}</p></div>`;
}

function setTitle(title) {
  document.title = title ? `${title} | FundX Network` : "FundX Network";
}
