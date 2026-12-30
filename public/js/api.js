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

let ME = null;
let SITE = null;
let SITE_AT = 0;
let refreshing = null;

const ADMIN_ROLES = ["admin", "owner"];
const isAdminRole = (role) => ADMIN_ROLES.includes(role);
const isAdmin = () => !!ME && isAdminRole(ME.role);
const isOwner = () => !!ME && ME.role === "owner";

function tryRefresh() {
  if (!refreshing) {
    refreshing = fetch("/api/auth/refresh", { method: "POST", credentials: "same-origin" })
      .then((r) => r.ok)
      .catch(() => false)
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

async function api(path, opts = {}) {
  const init = { method: opts.method || "GET", credentials: "same-origin", headers: {} };
  if (opts.body instanceof FormData) {
    init.body = opts.body;
  } else if (opts.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(opts.body);
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch (e) {
    const err = new Error("Network error. Please check your connection and try again.");
    err.code = "NETWORK";
    throw err;
  }
  if (res.status === 401 && !opts._retried && !path.startsWith("/api/auth/login") && !path.startsWith("/api/auth/refresh")) {
    const ok = await tryRefresh();
    if (ok) return api(path, { ...opts, _retried: true });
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
    if (res.status === 401 && !path.startsWith("/api/auth/")) ME = null;
    throw err;
  }
  return data;
}

async function loadMe() {
  try {
    const d = await api("/api/auth/me");
    ME = d.user;
  } catch (e) {
    ME = null;
  }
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
}

function loadingView(label = "Loading…") {
  return `<div class="loading"><span class="spinner"></span><p>${esc(label)}</p></div>`;
}

function setTitle(title) {
  document.title = title ? `${title} | FundX Network` : "FundX Network";
}
