/* Buy Challenge page: package configurator, plans/compare, cart and checkout. */

// Published participation rules allow one entry per user per package per cycle
// (see #rules and the FAQ). The cart still sums price x quantity so the maths
// stays correct if that rule ever changes.
const MAX_QTY_PER_PACKAGE = 1;
const CART_KEY = "fx_cart_v1";

let FX_BUY = { slug: null, type: null, qty: 1, tab: "plans" };

function loadCart() {
  try {
    const raw = sessionStorage.getItem(CART_KEY);
    const arr = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(arr)) return [];
    return arr
      .filter((l) => l && l.slug && Number(l.price) > 0)
      .map((l) => ({ ...l, qty: Math.min(MAX_QTY_PER_PACKAGE, Math.max(1, Number(l.qty) || 1)) }));
  } catch (e) {
    return [];
  }
}

let CART = loadCart();

function saveCart() {
  try {
    sessionStorage.setItem(CART_KEY, JSON.stringify(CART));
  } catch (e) {
    /* storage unavailable — cart stays in memory for this session */
  }
}

function cartCount() {
  return CART.reduce((n, l) => n + Number(l.qty || 1), 0);
}

function cartTotal() {
  return CART.reduce((sum, l) => sum + Number(l.price || 0) * Number(l.qty || 1), 0);
}

function syncCartUI() {
  const count = cartCount();
  $$("[data-fx-cart-count]").forEach((el) => {
    el.textContent = String(count);
    el.dataset.empty = count === 0 ? "true" : "false";
  });
  const md = $("#md");
  if (md && md.classList.contains("on") && $(".fx-cart", md)) renderCartModal();
}

/* ------------------------------------------------------------------ cart */

function openCart() {
  renderCartModal();
}

function renderCartModal() {
  M(cartModalHtml(), "fx-modal");
}

function cartModalHtml() {
  const maxEntries = (SITE && SITE.packages ? SITE.packages.length : 3) || 3;
  if (!CART.length) {
    return `<div class="fx-cart">
      <div class="fx-cart-head"><h3>Your cart</h3><button class="fx-cart-close" type="button" aria-label="Close cart" onclick="X()">${fxIcon("close")}</button></div>
      <div class="fx-empty" style="padding:28px 18px">
        <div class="fx-empty-icon">${fxIcon("cart")}</div>
        <h3>Your cart is empty</h3>
        <p>Pick a challenge package on the Buy Challenge page and add it to your cart.</p>
        <div class="fx-steps-cta" style="margin-top:6px"><a class="fx-btn fx-btn--primary" href="#buy" onclick="X()">Browse packages</a></div>
      </div>
    </div>`;
  }
  const lines = CART.map(
    (l) => `<div class="fx-cart-line" data-slug="${esc(l.slug)}">
      <div>
        <b>${esc(l.name)} package</b>
        <small>${esc(l.type || "Challenge entry")} &middot; $${Number(l.price).toLocaleString("en-US")} each</small>
      </div>
      <div class="fx-cart-line-price">$${(Number(l.price) * Number(l.qty)).toLocaleString("en-US")}</div>
      <div class="fx-cart-line-actions">
        <span class="fx-qty">
          <span class="fx-qty-max">${fxIcon("bolt")} Max ${MAX_QTY_PER_PACKAGE}</span>
          <span class="fx-stepper">
            <button type="button" aria-label="Decrease ${esc(l.name)} quantity" ${l.qty <= 1 ? "disabled" : ""} data-slug="${esc(l.slug)}" data-qty="${l.qty - 1}" onclick="setCartQty(this.dataset.slug, Number(this.dataset.qty))">&minus;</button>
            <output aria-live="polite">${l.qty}</output>
            <button type="button" aria-label="Increase ${esc(l.name)} quantity" ${l.qty >= MAX_QTY_PER_PACKAGE ? "disabled" : ""} data-slug="${esc(l.slug)}" data-qty="${l.qty + 1}" onclick="setCartQty(this.dataset.slug, Number(this.dataset.qty))">+</button>
          </span>
        </span>
        <button class="fx-cart-remove" type="button" data-slug="${esc(l.slug)}" onclick="removeFromCart(this.dataset.slug)">Remove</button>
      </div>
    </div>`,
  ).join("");
  return `<div class="fx-cart">
    <div class="fx-cart-head">
      <h3>Your cart <small style="font-family:var(--fx-font-body);font-weight:400;font-size:12.5px;color:var(--fx-dim)"> &middot; ${cartCount()} ${cartCount() === 1 ? "entry" : "entries"}</small></h3>
      <button class="fx-cart-close" type="button" aria-label="Close cart" onclick="X()">${fxIcon("close")}</button>
    </div>
    <div class="fx-cart-list">${lines}</div>
    <div class="fx-cart-total"><span>Total today</span><b>$${cartTotal().toLocaleString("en-US")}</b></div>
    <p class="fx-cart-note">${fxIcon("info")} Published rule: one entry per package per cycle — you can enter up to ${maxEntries} packages in the same cycle.</p>
    <div class="fx-summary-actions">
      <button class="fx-btn fx-btn--primary fx-btn--block" type="button" onclick="checkoutCart(this)">${ME ? "Proceed to checkout" : "Sign in to checkout"} ${fxIcon("arrow")}</button>
      <a class="fx-btn fx-btn--ghost fx-btn--block" href="#buy" onclick="X()">Keep browsing packages</a>
    </div>
  </div>`;
}

function setCartQty(slug, qty) {
  const line = CART.find((l) => l.slug === slug);
  if (!line) return;
  line.qty = Math.min(MAX_QTY_PER_PACKAGE, Math.max(1, Number(qty) || 1));
  saveCart();
  syncCartUI();
  if (FX_BUY.slug === slug) {
    FX_BUY.qty = line.qty;
    const sum = $("#buySummary");
    if (sum && SITE) sum.outerHTML = buySummaryHtml(SITE);
  }
}

function removeFromCart(slug) {
  CART = CART.filter((l) => l.slug !== slug);
  saveCart();
  syncCartUI();
  T("Removed from cart.");
}

async function checkoutCart(btn) {
  if (!CART.length) {
    T("Your cart is empty.", "e");
    return;
  }
  if (!ME) {
    X();
    T("Sign in or create an account to complete your challenge purchase.");
    go("login");
    return;
  }
  await busy(btn, async () => {
    const site = SITE || (await loadSite());
    const pkgs = site.packages || [];
    const doneSlugs = [];
    const doneNames = [];
    const errors = [];
    let payReady = null;
    for (const line of CART.slice()) {
      const entry = pkgs.find((p) => p.package.slug === line.slug);
      if (!entry) {
        errors.push(`${line.name}: no longer available`);
        continue;
      }
      try {
        await api(`/api/packages/${entry.package.id}/interest`, { method: "POST" });
        doneSlugs.push(line.slug);
        doneNames.push(line.name);
      } catch (err) {
        if (err.code === "ALREADY_INTERESTED") {
          doneSlugs.push(line.slug);
          doneNames.push(line.name);
        } else {
          errors.push(`${line.name}: ${err.message}`);
          continue;
        }
      }
      if (entry.payment_collection_open && !payReady) payReady = entry.package.id;
    }
    CART = CART.filter((l) => !doneSlugs.includes(l.slug));
    saveCart();
    clientDashCache = null;
    SITE = null;
    X();
    syncCartUI();
    if (errors.length && !doneNames.length) {
      T(errors[0], "e");
      return;
    }
    if (errors.length) T(`${doneNames.join(", ")} recorded. ${errors[0]}`, "e");
    else T(`Interest recorded for ${doneNames.join(", ")}.`);
    if (payReady) {
      preselectPackage(payReady);
      go("client-payment-history");
    } else {
      go("client-packages");
    }
  });
}

/* ------------------------------------------------------------------ buy page helpers */

function fxShortSize(pkg) {
  const label = String(pkg.opportunity_label || "").replace(/,/g, "");
  const value = Number(label);
  if (value >= 1000 && value % 1000 === 0) return `$${value / 1000}K`;
  return `$${pkg.opportunity_label}`;
}

function currentBuy(site) {
  const packages = (site && site.packages) || [];
  if (!packages.length) return null;
  return packages.find((p) => p.package.slug === FX_BUY.slug) || packages[0];
}

function buyBarHtml(site) {
  const cur = currentBuy(site);
  const pkg = cur ? cur.package : null;
  return `<div class="fx-buy-bar">
    <a class="fx-logo" href="#home" aria-label="FundX Network home"><img src="${LOGO}" alt="FundX Network" width="40" height="40"></a>
    <span class="fx-buy-bar-sep" aria-hidden="true"></span>
    <div class="fx-buy-bar-info">
      <b id="buyBarTitle">${pkg ? `${esc(pkg.name)} &middot; ${esc(FX_BUY.type)}` : "Choose a package"}</b>
      <small id="buyBarSub">${pkg ? `FundX Network &middot; $${pkg.price} entry &middot; $${esc(pkg.opportunity_label)} opportunity` : "FundX Network"}</small>
    </div>
    <div class="fx-buy-bar-total"><span id="buyBarTotal">$${pkg ? Number(pkg.price).toLocaleString("en-US") : "0"}</span><small>Total</small></div>
    <button class="fx-icon-btn" type="button" aria-label="Open cart" onclick="openCart()">${fxIcon("cart")}<span class="fx-cart-count" data-fx-cart-count data-empty="true">0</span></button>
  </div>`;
}

function buyRailBtn(p) {
  const pkg = p.package;
  const on = pkg.slug === FX_BUY.slug;
  const status = p.cycle ? (p.payment_collection_open ? "Payments open" : "Cycle live") : "Next cycle soon";
  return `<button class="fx-rail-btn" type="button" data-slug="${esc(pkg.slug)}" data-rail="${esc(pkg.slug)}" aria-pressed="${on ? "true" : "false"}" onclick="selectBuyPackage(this.dataset.rail)">
    <span class="fx-rail-name">${esc(pkg.name)}<span class="fx-rail-check" aria-hidden="true">${fxIcon("check")}</span></span>
    <span class="fx-rail-price">$${pkg.price}</span>
    <span class="fx-rail-opp">Chance to win <b>$${esc(pkg.opportunity_label)}</b> funded account</span>
    <span class="fx-rail-opp" style="color:var(--fx-dim)">${esc(status)}</span>
  </button>`;
}

function planCardHtml(p) {
  const pkg = p.package;
  const type = FX_BUY.type || "Challenge entry";
  return `<div class="fx-plan-card">
    <span class="fx-plan-badge">${esc(pkg.name)} &middot; $${pkg.price}</span>
    <h2 class="fx-plan-title">Chance to win a $${esc(pkg.opportunity_label)} funded account</h2>
    <p class="fx-plan-sub">${esc(pkg.description || "")}</p>
    <dl class="fx-plan-rows">
      <div class="fx-plan-row"><dt>Account opportunity</dt><dd>$${esc(pkg.opportunity_label)}<small>funded account through an approved partner firm</small></dd></div>
      <div class="fx-plan-row"><dt>Entry fee</dt><dd>$${pkg.price}<small>one-time entry, manually verified</small></dd></div>
      <div class="fx-plan-row"><dt>Minimum participants</dt><dd>${Number(p.min_required || 0)}<small>interested members open payment collection</small></dd></div>
      <div class="fx-plan-row"><dt>Winners per cycle</dt><dd>${Number(pkg.winners_per_cycle || 3)}<small>selected per package, per cycle</small></dd></div>
      <div class="fx-plan-row"><dt>Current cycle</dt><dd>${p.cycle ? `${esc(p.cycle.name)}<small>ends ${dt(p.cycle.ends_at)}</small>` : `No active cycle<small>entries reopen with the next cycle</small>`}</dd></div>
    </dl>
    <div style="display:flex;justify-content:center;margin-top:14px">${stageBadge(p)}</div>
    <p class="fx-plan-note">Challenge Type preference: <b style="color:#dcebff">${esc(type)}</b>. Account type availability depends on the chosen supported prop firm.</p>
  </div>`;
}

function buyPanelHtml(site) {
  const cur = currentBuy(site);
  if (!cur) return "";
  if (FX_BUY.tab === "compare") return compareTable(site.packages || []);
  return planCardHtml(cur);
}

function buySummaryHtml(site) {
  const cur = currentBuy(site);
  if (!cur) return "";
  const pkg = cur.package;
  const qty = FX_BUY.qty;
  const total = Number(pkg.price) * qty;
  const available = !!cur.cycle;
  const currentType = FX_BUY.type || "Challenge entry";
  return `<div class="fx-summary" id="buySummary">
    <p class="fx-summary-label">Total</p>
    <p class="fx-summary-total">$${total.toLocaleString("en-US")}</p>
    <p class="fx-summary-sub">${esc(pkg.name)} &middot; ${esc(currentType)} &middot; ${qty} &times; $${pkg.price}</p>
    <div class="fx-summary-row"><span>Selected package</span><b>${esc(pkg.name)}</b></div>
    <div class="fx-summary-row"><span>Account opportunity</span><b>$${esc(pkg.opportunity_label)}</b></div>
    <div class="fx-summary-row"><span>Challenge type</span><b>${esc(currentType)}</b></div>
    <div class="fx-summary-row"><span>Quantity</span>
      <span class="fx-qty">
        <span class="fx-qty-max">${fxIcon("bolt")} Max ${MAX_QTY_PER_PACKAGE}</span>
        <span class="fx-stepper">
          <button type="button" aria-label="Decrease quantity" ${qty <= 1 ? "disabled" : ""} onclick="setBuyQty(-1)">&minus;</button>
          <output aria-live="polite">${qty}</output>
          <button type="button" aria-label="Increase quantity" ${qty >= MAX_QTY_PER_PACKAGE ? "disabled" : ""} onclick="setBuyQty(1)">+</button>
        </span>
      </span>
    </div>
    <div class="fx-summary-row"><span>Total today</span><b>$${total.toLocaleString("en-US")}</b></div>
    <div class="fx-summary-actions">
      <button class="fx-btn fx-btn--primary fx-btn--block" type="button" onclick="addCurrentToCart()" ${available ? "" : "disabled"}>Add to Cart</button>
      <button class="fx-btn fx-btn--ghost fx-btn--block" type="button" onclick="buyNow(this)" ${available ? "" : "disabled"}>Buy now</button>
    </div>
    <p class="fx-summary-rule">${fxIcon("info")} ${available ? "Published rule: one entry per package per cycle. You can enter Starter, Growth and Elite in the same cycle." : `${esc(pkg.name)} has no open cycle right now — entries reopen when the next cycle starts.`}</p>
  </div>`;
}

function buyBenefitsHtml() {
  const items = [
    ["bolt", "Instant Access", "Get your account and start trading as soon as your purchase is complete."],
    ["clock", "Rewards Paid in Seconds", "Get your rewards fast, with 90% of rewards processed in seconds."],
    ["headset", "24/7 Human Support", "Get help from real people whenever you need it, across 195+ countries."],
  ];
  return `<div class="fx-benefits" aria-label="FundX Network purchase benefits">
    ${items
      .map(
        ([icon, title, text]) => `<div class="fx-benefit">
      <div class="fx-benefit-icon">${fxIcon(icon)}</div>
      <div><h3>${esc(title)}</h3><p>${esc(text)}</p></div>
    </div>`,
      )
      .join("")}
  </div>`;
}

function buyConfigHtml(site) {
  const types = (site.accountTypes || []).map((a) => a.name).filter(Boolean);
  const typeList = types.length ? types : ["Standard entry"];
  const typeIcons = ["bolt", "target", "layers", "compass"];
  const packages = site.packages || [];
  return `<div class="fx-config" id="buyConfig">
    <div>
      <p class="fx-config-label">Challenge Type <small>Your preferred account type — final availability depends on the partner firm.</small></p>
      <div class="fx-seg" role="group" aria-label="Challenge type">
        ${typeList
          .map(
            (t, i) => `<button type="button" data-buy-type="${esc(t)}" aria-pressed="${t === FX_BUY.type ? "true" : "false"}" onclick="setBuyType(this.dataset.buyType)">${fxIcon(typeIcons[i % typeIcons.length])} ${esc(t)}</button>`,
          )
          .join("")}
      </div>
    </div>
    <div>
      <p class="fx-config-label">Account size <small>Every package maps to one funded account opportunity.</small></p>
      <div class="fx-seg" role="group" aria-label="Account size">
        ${packages
          .map(
            (p) => `<button type="button" data-buy-size="${esc(p.package.slug)}" aria-pressed="${p.package.slug === FX_BUY.slug ? "true" : "false"}" onclick="selectBuyPackage(this.dataset.buySize)">${esc(fxShortSize(p.package))}</button>`,
          )
          .join("")}
      </div>
    </div>
    <div class="fx-config-toggle">
      <div class="fx-tabs" role="tablist" aria-label="Package details view">
        <button type="button" role="tab" data-tab="plans" aria-selected="${FX_BUY.tab === "plans" ? "true" : "false"}" tabindex="${FX_BUY.tab === "plans" ? "0" : "-1"}" onclick="setBuyTab('plans', this)">${fxIcon("layers")} Plans</button>
        <button type="button" role="tab" data-tab="compare" aria-selected="${FX_BUY.tab === "compare" ? "true" : "false"}" tabindex="${FX_BUY.tab === "compare" ? "0" : "-1"}" onclick="setBuyTab('compare', this)">${fxIcon("balance")} Compare Plans</button>
      </div>
    </div>
    <div id="buyPanel" role="tabpanel">${buyPanelHtml(site)}</div>
  </div>`;
}

/* ------------------------------------------------------------------ buy page interactions */

function selectBuyPackage(slug) {
  if (!SITE) return;
  FX_BUY.slug = slug;
  FX_BUY.qty = 1;
  refreshBuy();
}

function setBuyType(type) {
  FX_BUY.type = type;
  refreshBuy();
}

function setBuyTab(tab, btn) {
  FX_BUY.tab = tab;
  const tabs = btn.closest('[role="tablist"]');
  if (tabs) {
    $$('[role="tab"]', tabs).forEach((b) => {
      const on = b === btn;
      b.setAttribute("aria-selected", on ? "true" : "false");
      b.setAttribute("tabindex", on ? "0" : "-1");
    });
  }
  updateBuyPanel();
}

function setBuyQty(delta) {
  const prev = FX_BUY.qty;
  FX_BUY.qty = Math.min(MAX_QTY_PER_PACKAGE, Math.max(1, prev + delta));
  if (FX_BUY.qty === prev) return;
  refreshBuy();
  const stepper = $("#buySummary .fx-stepper");
  if (stepper) {
    const btns = $$("button", stepper);
    const target = delta > 0 ? btns[1] : btns[0];
    if (target && !target.disabled) target.focus();
  }
}

function updateBuyPanel() {
  const panel = $("#buyPanel");
  if (!panel || !SITE) return;
  panel.innerHTML = buyPanelHtml(SITE);
  panel.setAttribute("aria-label", FX_BUY.tab === "compare" ? "Compare plans" : "Selected plan");
  initReveal();
}

function refreshBuy() {
  if (!SITE) return;
  const cur = currentBuy(SITE);
  if (!cur) return;
  const pkg = cur.package;
  const total = Number(pkg.price) * FX_BUY.qty;
  const title = $("#buyBarTitle");
  const sub = $("#buyBarSub");
  const tot = $("#buyBarTotal");
  if (title) title.innerHTML = `${esc(pkg.name)} &middot; ${esc(FX_BUY.type)}`;
  if (sub) sub.innerHTML = `FundX Network &middot; $${pkg.price} entry &middot; $${esc(pkg.opportunity_label)} opportunity`;
  if (tot) tot.textContent = `$${total.toLocaleString("en-US")}`;
  $$("[data-buy-type]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.buyType === FX_BUY.type ? "true" : "false"));
  $$("[data-buy-size]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.buySize === pkg.slug ? "true" : "false"));
  $$("[data-rail]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.rail === pkg.slug ? "true" : "false"));
  updateBuyPanel();
  const sum = $("#buySummary");
  if (sum) sum.outerHTML = buySummaryHtml(SITE);
  syncCartUI();
}

function addCurrentToCart() {
  if (!SITE) return;
  const cur = currentBuy(SITE);
  if (!cur) return;
  if (!cur.cycle) {
    T("No open cycle for this package right now.", "e");
    return;
  }
  const pkg = cur.package;
  const existing = CART.find((l) => l.slug === pkg.slug);
  if (existing) {
    existing.type = FX_BUY.type;
    existing.qty = FX_BUY.qty;
  } else {
    CART.push({
      slug: pkg.slug,
      name: pkg.name,
      price: Number(pkg.price),
      type: FX_BUY.type,
      qty: FX_BUY.qty,
      opportunity: pkg.opportunity_label,
    });
  }
  saveCart();
  syncCartUI();
  T(`${pkg.name} added to your cart.`);
}

function buyNow(btn) {
  if (!SITE) return;
  const cur = currentBuy(SITE);
  if (!cur) return;
  if (!cur.cycle) {
    T("No open cycle for this package right now.", "e");
    return;
  }
  addCurrentToCart();
  return checkoutCart(btn);
}

/* ------------------------------------------------------------------ page */

async function pageBuyChallenge() {
  const site = await loadSite(true);
  setTitle("Buy Challenge");
  const params = parseHash().params;
  const packages = site.packages || [];
  const types = (site.accountTypes || []).map((a) => a.name).filter(Boolean);
  const wanted = params.get("pkg");

  if (wanted && packages.some((p) => p.package.slug === wanted)) FX_BUY.slug = wanted;
  if (!packages.some((p) => p.package.slug === FX_BUY.slug)) FX_BUY.slug = packages[0] ? packages[0].package.slug : null;
  if (!types.includes(FX_BUY.type)) FX_BUY.type = types[0] || "Standard entry";
  FX_BUY.tab = "plans";
  FX_BUY.qty = Math.min(MAX_QTY_PER_PACKAGE, Math.max(1, Number(FX_BUY.qty) || 1));

  const body = packages.length
    ? `<div class="fx-rail" role="group" aria-label="Choose a package">${packages.map(buyRailBtn).join("")}</div>
      ${buyConfigHtml(site)}
      <div class="fx-checkout">
        ${buySummaryHtml(site)}
        ${buyBenefitsHtml()}
      </div>`
    : `<div class="fx-empty">
        <div class="fx-empty-icon">${fxIcon("layers")}</div>
        <h3>No packages are open right now</h3>
        <p>Entry packages will appear here as soon as they are published. Check back soon or join our Discord for updates.</p>
        <div class="fx-steps-cta" style="margin-top:6px"><a class="fx-btn fx-btn--primary" href="#packages">View packages page</a></div>
      </div>`;

  render(`${navBar(site)}<main class="fx-buy" id="buyMain"><div class="fx-wrap">
    ${buyBarHtml(site)}
    <div class="fx-buy-title">
      <div><span class="fx-eyebrow">Buy challenge</span><h1>Choose your experience</h1></div>
      <span class="fx-currency">${fxIcon("bolt")} USD &middot; one-time entry</span>
    </div>
    ${body}
  </div></main>${footBar(site)}`);
  syncCartUI();
}
