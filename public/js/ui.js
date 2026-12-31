/* Shared icons and interaction helpers for the public site (banner, menu, reveal, counters, tabs). */

const FX_ICONS = {
  bolt: '<path d="M13 2 4.5 13.5H11l-1 8.5 8.5-11.5H12l1-8.5Z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  headset: '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><path d="M4 14h2a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-4Z"/><path d="M20 14h-2a1 1 0 0 0-1 1v3a1 1 0 0 0 1 1h1a1 1 0 0 0 1-1v-4Z"/><path d="M17 19a3 3 0 0 1-3 3h-2"/>',
  shield: '<path d="M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6l-7-3Z"/><path d="m9 12 2.2 2.2L15 10.5"/>',
  lock: '<rect x="5" y="10" width="14" height="10" rx="2.5"/><path d="M8.5 10V7.5a3.5 3.5 0 0 1 7 0V10"/>',
  check: '<path d="m5 12.5 4.2 4.2L19 6.8"/>',
  arrow: '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
  external: '<path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M19 14v4.5A1.5 1.5 0 0 1 17.5 20h-11A1.5 1.5 0 0 1 5 18.5v-11A1.5 1.5 0 0 1 6.5 6H11"/>',
  cart: '<path d="M3 4h2.2l2.3 11.2a1.5 1.5 0 0 0 1.5 1.2h8.6a1.5 1.5 0 0 0 1.5-1.2L21 8H6"/><circle cx="9.5" cy="20" r="1.2"/><circle cx="17.5" cy="20" r="1.2"/>',
  users: '<path d="M16 19v-1.5a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4V19"/><circle cx="9" cy="7" r="3.2"/><path d="M22 19v-1.5a4 4 0 0 0-3-3.8"/><path d="M16 4.2a3.2 3.2 0 0 1 0 6"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3c2.6 2.5 4 5.6 4 9s-1.4 6.5-4 9c-2.6-2.5-4-5.6-4-9s1.4-6.5 4-9Z"/>',
  trophy: '<path d="M8 4h8v5a4 4 0 0 1-8 0V4Z"/><path d="M8 6H5v1.5A2.5 2.5 0 0 0 7.5 10"/><path d="M16 6h3v1.5A2.5 2.5 0 0 1 16.5 10"/><path d="M12 13v4"/><path d="M8.5 20h7"/><path d="M10 17h4l.6 3H9.4l.6-3Z"/>',
  star: '<path d="m12 3.6 2.6 5.3 5.9.8-4.3 4.1 1 5.8-5.2-2.8-5.2 2.8 1-5.8-4.3-4.1 5.9-.8L12 3.6Z"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2"/>',
  wallet: '<path d="M4 7a2 2 0 0 1 2-2h11a2 2 0 0 1 2 2v1.5"/><rect x="4" y="7" width="17" height="13" rx="2.5"/><path d="M16 13.5h2.5"/>',
  fileCheck: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z"/><path d="M14 3v5h5"/><path d="m9 14 2 2 4-4"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.3-3.7L4 9"/><path d="M4 4v5h5"/><path d="M4 13a8 8 0 0 0 14.3 3.7L20 15"/><path d="M20 20v-5h-5"/>',
  discord: '<path d="M8.2 6.6A15 15 0 0 1 12 6a15 15 0 0 1 3.8.6"/><path d="M15.8 6.6C17.9 7 20 7.8 20.4 8.6c1 2.6 1.3 5.4.6 8.2-1.4 1.2-2.8 1.9-4.4 2.3l-1.1-2.2"/><path d="M8.2 6.6C6.1 7 4 7.8 3.6 8.6c-1 2.6-1.3 5.4-.6 8.2 1.4 1.2 2.8 1.9 4.4 2.3l1.1-2.2"/><circle cx="9" cy="12.5" r="1.2"/><circle cx="15" cy="12.5" r="1.2"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="m4 7 8 6 8-6"/>',
  balance: '<path d="M12 4v16"/><path d="M6 8h12"/><path d="M4 17h4l-2-5-2 5Z"/><path d="M16 17h4l-2-5-2 5Z"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
  gift: '<rect x="4" y="9" width="16" height="11" rx="2"/><path d="M3 9h18"/><path d="M12 9v11"/><path d="M12 9c-1-3-3-4-4.5-2.5S9 9 12 9Zm0 0c1-3 3-4 4.5-2.5S15 9 12 9Z"/>',
  quote: '<path d="M9 7c-3 1.2-4.5 3.5-4.5 6.8V17h5v-5H6.2"/><path d="M19 7c-3 1.2-4.5 3.5-4.5 6.8V17h5v-5h-3.3"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><circle cx="12" cy="8" r=".8" fill="currentColor"/>',
  copy: '<rect x="8" y="8" width="11" height="11" rx="2"/><path d="M6 15.5A2.5 2.5 0 0 1 3.5 13V6.5A3 3 0 0 1 6.5 3.5H13A2.5 2.5 0 0 1 15.5 6"/>',
  building: '<path d="M5 20V6l7-3 7 3v14"/><path d="M3 20h18"/><path d="M9 9h2M13 9h2M9 13h2M13 13h2M10 20v-3h4v3"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  calendar: '<rect x="4" y="5" width="16" height="15" rx="2.5"/><path d="M8 3v4M16 3v4M4 10h16"/>',
  pulse: '<path d="M3 12h4l2-6 4 12 2-6h6"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trophySmall: '<path d="M8 4h8v5a4 4 0 0 1-8 0V4Z"/><path d="M12 13v4M8.5 20h7"/>',
};

function fxIcon(name, cls = "") {
  return `<svg${cls ? ` class="${cls}"` : ""} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${FX_ICONS[name] || ""}</svg>`;
}

function fxStar() {
  return '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="m12 3.4 2.7 5.5 6 .9-4.35 4.2 1.05 6-5.4-2.9-5.4 2.9 1.05-6L3.3 9.8l6-.9L12 3.4Z"/></svg>';
}

function fxPrefersReduced() {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/* ------------------------------------------------------------------ banner rotator */
let fxTickerTimer = null;

function initTicker() {
  clearInterval(fxTickerTimer);
  const root = $("[data-fx-ticker]");
  if (!root) return;
  const items = $$(".fx-ticker-item", root);
  const dots = $$(".fx-ticker-dots button", root);
  const progress = $(".fx-ticker-progress", root);
  if (items.length < 2) return;
  let idx = 0;
  let paused = false;

  const show = (n) => {
    idx = ((n % items.length) + items.length) % items.length;
    items.forEach((el, i) => el.classList.toggle("is-active", i === idx));
    dots.forEach((d, i) => {
      d.classList.toggle("is-active", i === idx);
      d.setAttribute("aria-current", i === idx ? "true" : "false");
    });
    if (progress && !fxPrefersReduced()) {
      progress.classList.remove("is-running");
      void progress.offsetWidth;
      progress.classList.add("is-running");
      progress.style.animationPlayState = paused ? "paused" : "running";
    }
  };

  const setPaused = (state) => {
    paused = state;
    if (progress) progress.style.animationPlayState = paused ? "paused" : "running";
  };

  show(0);
  if (!fxPrefersReduced()) {
    fxTickerTimer = setInterval(() => {
      if (!document.body.contains(root)) {
        clearInterval(fxTickerTimer);
        return;
      }
      if (!paused) show(idx + 1);
    }, 5500);
  }
  root.addEventListener("mouseenter", () => setPaused(true));
  root.addEventListener("mouseleave", () => setPaused(false));
  root.addEventListener("focusin", () => setPaused(true));
  root.addEventListener("focusout", () => setPaused(false));
  dots.forEach((d, i) => d.addEventListener("click", () => show(i)));
}

/* ------------------------------------------------------------------ reveal on scroll */
let fxRevealObs = null;

function initReveal() {
  if (fxRevealObs) {
    fxRevealObs.disconnect();
    fxRevealObs = null;
  }
  const els = $$(".fx-reveal");
  if (!els.length) return;
  if (!("IntersectionObserver" in window) || fxPrefersReduced()) {
    els.forEach((el) => el.classList.add("is-in"));
    return;
  }
  fxRevealObs = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-in");
          fxRevealObs.unobserve(entry.target);
        }
      });
    },
    { rootMargin: "0px 0px -6% 0px", threshold: 0.06 },
  );
  els.forEach((el) => fxRevealObs.observe(el));
}

/* ------------------------------------------------------------------ animated counters */
function fxFormatCount(el, value) {
  const prefix = el.dataset.prefix || "";
  const suffix = el.dataset.suffix || "";
  el.textContent = `${prefix}${Math.max(0, Math.round(value)).toLocaleString("en-US")}${suffix}`;
}

function fxCountTo(el, to, instant) {
  if (instant || !isFinite(to) || to <= 0) {
    fxFormatCount(el, to);
    return;
  }
  const duration = 1800;
  const start = performance.now();
  const step = (now) => {
    const p = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - p, 3);
    fxFormatCount(el, to * eased);
    if (p < 1) requestAnimationFrame(step);
    else fxFormatCount(el, to);
  };
  requestAnimationFrame(step);
}

function initCounters() {
  const els = $$("[data-count]");
  if (!els.length) return;
  els.forEach((el) => fxFormatCount(el, 0));
  if (!("IntersectionObserver" in window)) {
    els.forEach((el) => fxCountTo(el, Number(el.dataset.count || 0), true));
    return;
  }
  const obs = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          fxCountTo(entry.target, Number(entry.target.dataset.count || 0), fxPrefersReduced());
          obs.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.35 },
  );
  els.forEach((el) => obs.observe(el));
}

/* ------------------------------------------------------------------ hero parallax */
function initTilt() {
  const stack = $(".fx-stack");
  if (!stack || fxPrefersReduced()) return;
  if (typeof window.matchMedia === "function" && window.matchMedia("(pointer: coarse)").matches) return;
  if (stack.dataset.tiltBound === "1") return;
  stack.dataset.tiltBound = "1";
  stack.addEventListener("pointermove", (ev) => {
    const r = stack.getBoundingClientRect();
    const x = ((ev.clientX - r.left) / r.width) * 100;
    const y = ((ev.clientY - r.top) / r.height) * 100;
    stack.style.perspectiveOrigin = `${Math.max(10, Math.min(90, x))}% ${Math.max(10, Math.min(90, y))}%`;
  });
  stack.addEventListener("pointerleave", () => {
    stack.style.perspectiveOrigin = "";
  });
}

/* ------------------------------------------------------------------ tabs */
function fxTab(btn) {
  const root = btn.closest("[data-fx-tabs]");
  if (!root) return;
  const name = btn.dataset.tab;
  $$('[role="tab"]', root).forEach((b) => {
    const on = b === btn;
    b.setAttribute("aria-selected", on ? "true" : "false");
    b.setAttribute("tabindex", on ? "0" : "-1");
  });
  $$("[data-tab-panel]", root).forEach((panel) => {
    panel.hidden = panel.dataset.tabPanel !== name;
  });
}

function initTabsKeyboard() {
  if (document.body.dataset.fxTabsBound === "1") return;
  document.body.dataset.fxTabsBound = "1";
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
    const tab = document.activeElement;
    if (!tab || tab.getAttribute("role") !== "tab") return;
    const root = tab.closest("[data-fx-tabs]");
    if (!root) return;
    const tabs = $$('[role="tab"]', root);
    const i = tabs.indexOf(tab);
    const next = tabs[(i + (ev.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
    if (next) {
      ev.preventDefault();
      next.focus();
      fxTab(next);
    }
  });
}

/* ------------------------------------------------------------------ menu drawer */
function toggleMenu(btn) {
  const drawer = $("#fxDrawer");
  if (!drawer) return;
  if (drawer.classList.contains("is-open")) closeMenu();
  else openMenu(btn);
}

function openMenu(trigger) {
  const drawer = $("#fxDrawer");
  const scrim = $("#fxScrim");
  if (!drawer) return;
  const triggerBtn = trigger || $(".fx-menu-btn");
  if (triggerBtn) triggerBtn.setAttribute("aria-expanded", "true");
  drawer.classList.add("is-open");
  drawer.setAttribute("aria-hidden", "false");
  if (scrim) scrim.classList.add("is-open");
  document.documentElement.style.overflow = "hidden";
  const closeBtn = $(".fx-drawer-close", drawer);
  if (closeBtn) setTimeout(() => closeBtn.focus(), 60);
}

function closeMenu() {
  const drawer = $("#fxDrawer");
  const scrim = $("#fxScrim");
  const triggerBtn = $(".fx-menu-btn");
  if (triggerBtn && drawer && drawer.classList.contains("is-open")) triggerBtn.focus();
  if (drawer) {
    drawer.classList.remove("is-open");
    drawer.setAttribute("aria-hidden", "true");
  }
  if (scrim) scrim.classList.remove("is-open");
  if (triggerBtn) triggerBtn.setAttribute("aria-expanded", "false");
  document.documentElement.style.overflow = "";
  const dr = $("#dr");
  if (dr) dr.classList.remove("on");
}

/* ------------------------------------------------------------------ misc */
function fxScroll(id) {
  const el = document.getElementById(id);
  if (!el) return;
  const nav = $(".fx-nav");
  const offset = (nav ? nav.getBoundingClientRect().height : 0) + 18;
  const top = el.getBoundingClientRect().top + window.scrollY - offset;
  window.scrollTo({ top: Math.max(0, top), behavior: fxPrefersReduced() ? "auto" : "smooth" });
}

function fxRail(id, dir) {
  const rail = document.getElementById(id);
  if (!rail) return;
  const card = rail.firstElementChild;
  const step = card ? card.getBoundingClientRect().width + 16 : 320;
  rail.scrollBy({ left: dir * step, behavior: fxPrefersReduced() ? "auto" : "smooth" });
}

function initSiteUI() {
  const site = $(".fx-site");
  if (!site) return;
  initTicker();
  initReveal();
  initCounters();
  initTilt();
  initTabsKeyboard();
  if (typeof syncCartUI === "function") syncCartUI();
}
