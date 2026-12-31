const PUBLIC_ROUTES = {
  home: pageHome,
  buy: pageBuyChallenge,
  "buy-challenge": pageBuyChallenge,
  about: pageAbout,
  packages: pagePackages,
  "how-it-works": pageHow,
  "payment-instructions": pagePaymentInstructions,
  "partner-firms": pagePartnerFirms,
  "account-types": pageAccountTypes,
  results: pageResults,
  reviews: pageReviews,
  faqs: pageFaqs,
  contact: pageContact,
  terms: pageTerms,
  privacy: pagePrivacy,
  rules: pageRules,
};

const AUTH_ROUTES = {
  login: pageLogin,
  register: pageRegister,
  "forgot-password": pageForgot,
  "admin-login": pageAdminLogin,
  "admin-forgot-password": pageAdminForgot,
};

function parseHash() {
  const raw = location.hash.replace(/^#/, "") || "home";
  const idx = raw.indexOf("?");
  const path = (idx === -1 ? raw : raw.slice(0, idx)) || "home";
  const params = new URLSearchParams(idx === -1 ? "" : raw.slice(idx + 1));
  return { path, params };
}

function go(hash) {
  if (location.hash === "#" + hash) {
    route();
  } else {
    location.hash = hash;
  }
}

async function route() {
  const { path, params } = parseHash();
  closeMenu();
  X();
  try {
    if (path === "home") return await pageHome();
    if (PUBLIC_ROUTES[path]) return await PUBLIC_ROUTES[path]();
    if (AUTH_ROUTES[path]) return await AUTH_ROUTES[path]();
    if (path === "reset-password") return await pageReset(params);
    if (path === "verify-email") return await pageVerifyEmail(params);
    if (path.startsWith("client-")) return await renderClient(path);
    if (path.startsWith("admin-")) return await renderAdmin(path);
    setTitle("Not found");
    const site = await loadSite();
    render(pubShell(site, "Page not found", "The page you were looking for doesn't exist or has moved.", `<a class="btn" href="#home">Return home</a>`));
  } catch (err) {
    console.error("[v0] route error", err);
    render(
      `<div class="aw"><div class="card au"><h3>Something went wrong</h3><p class="m">${esc((err && err.message) || "Please try again.")}</p><div class="ch"><a class="btn" href="#home" onclick="location.reload()">Reload</a><button class="btn o" onclick="route()">Try again</button></div></div></div>`,
    );
  }
}

async function signOut(area = "client") {
  const target = area === "admin" ? "admin" : "client";
  try {
    await api(`/api/auth/logout?area=${target}`, { method: "POST", area: target });
  } catch (e) {
    /* ignore */
  }
  resetSessionState(target);
  AUTH_NOTICE = "";
  clientDashCache = null;
  SITE = null;
  T(target === "admin" ? "Signed out of the Admin Panel." : "Signed out.");
  go(target === "admin" ? "admin-login" : "home");
}

function refreshIfStale() {
  if (document.visibilityState !== "visible") return;
  ["client", "admin"].forEach((area) => {
    const expires = tokenExpiresAt[area];
    if (!expires) return;
    if (Date.now() > expires - 120000) refreshSession(area);
  });
}

async function init() {
  await loadMe();
  await route();
  window.addEventListener("hashchange", () => {
    route();
    window.scrollTo(0, 0);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      X();
      closeMenu();
    }
  });
  document.addEventListener("visibilitychange", refreshIfStale);
  window.addEventListener("focus", refreshIfStale);
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
