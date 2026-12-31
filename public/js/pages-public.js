const PUB = [
  ["home", "Home"],
  ["about", "About"],
  ["packages", "Packages"],
  ["how-it-works", "How It Works"],
  ["payment-instructions", "Payment Instructions"],
  ["partner-firms", "Partner Firms"],
  ["account-types", "Account Types"],
  ["results", "Results"],
  ["reviews", "Reviews"],
  ["faqs", "FAQs"],
  ["contact", "Contact"],
];

// Primary header links; the remaining pages stay reachable from the menu,
// footer and in-page links.
const NAV_MAIN = ["about", "packages", "how-it-works", "partner-firms", "results", "faqs"];

const STEPS = [
  ["Create your account", "Register with your email, verify your address, and sign in to your client dashboard."],
  ["Choose your package", "Select a $10, $25 or $50 entry package and show your interest for the current cycle."],
  ["Submit your payment request", "When payment collection opens, submit your transaction ID and payment proof."],
  ["Manual verification", "Our team verifies your payment before your entry becomes confirmed."],
  ["Confirmed entry", "Approved payments activate your entry in the current giveaway cycle."],
  ["Follow your cycle", "Track rounds, results, giveaways and your five-round progress from the dashboard."],
];

const HOW_ICONS = ["users", "layers", "wallet", "shield", "fileCheck", "pulse"];

function siteSetting(key, fallback = "") {
  return (SITE && SITE.settings && SITE.settings[key]) || fallback;
}

function safeUrl(value) {
  const s = String(value || "").trim();
  return /^https?:\/\//i.test(s) ? s : "";
}

function initials(name) {
  return String(name || "")
    .replace(/[^A-Za-z0-9 ]/g, " ")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join("");
}

function stageLabel(p) {
  switch (p.stage) {
    case "payment_open":
      return "Payment Collection Open";
    case "threshold_reached":
      return "Minimum Reached — Awaiting Admin";
    case "collecting":
      return "Collecting Interest";
    case "upcoming":
      return "Upcoming Cycle";
    default:
      return "No Open Cycle";
  }
}

function stageBadge(p, compact) {
  if (p.payment_collection_open) {
    return `<span class="fx-badge fx-badge--open">${fxIcon("bolt")} ${compact ? "Payments open" : "Payment collection open"}</span>`;
  }
  if (p.stage === "threshold_reached") return `<span class="fx-badge fx-badge--open">${fxIcon("check")} Minimum reached</span>`;
  if (p.stage === "collecting") {
    return `<span class="fx-badge fx-badge--live">${fxIcon("pulse")} ${compact ? "Collecting" : "Collecting interest"}</span>`;
  }
  if (p.stage === "upcoming") return `<span class="fx-badge fx-badge--muted">Upcoming cycle</span>`;
  return `<span class="fx-badge fx-badge--muted">No open cycle</span>`;
}

/* ------------------------------------------------------------------ ticker + navigation */

function tickerSlides(site) {
  const s = (site && site.settings) || {};
  const slides = [];
  if (s.announcement) {
    slides.push({ label: "News", text: esc(s.announcement), href: "#buy", cta: "Buy Challenge" });
  }
  (site.packages || []).forEach((p) => {
    slides.push({
      label: "Offer",
      text: `<strong>${esc(p.package.name)}</strong> — $${p.package.price} entry for a chance to win a $${esc(p.package.opportunity_label)} funded account opportunity`,
      href: `#buy?pkg=${encodeURIComponent(p.package.slug)}`,
      cta: "View package",
    });
  });
  const discord = safeUrl(s.discord_url);
  if (discord) {
    slides.push({ label: "Community", text: "Cycle updates, participation guidance and support tickets live on our official Discord.", href: discord, cta: "Join Discord", external: true });
  }
  return slides;
}

function navBar(site) {
  const s = (site && site.settings) || {};
  const labelOf = (id) => (PUB.find(([pid]) => pid === id) || [id, cap(id)])[1];
  const active = parseHash().path;
  const links = NAV_MAIN.map((id) => `<a href="#${id}"${active === id ? ' aria-current="page"' : ""}>${labelOf(id)}</a>`).join("");
  const slides = tickerSlides(site);
  const dots = slides
    .map((_, i) => `<button type="button" aria-label="Show announcement ${i + 1}"${i === 0 ? ' class="is-active" aria-current="true"' : ""}></button>`)
    .join("");
  const items = slides
    .map(
      (sl, i) =>
        `<div class="fx-ticker-item${i === 0 ? " is-active" : ""}" role="group" aria-label="Announcement ${i + 1} of ${slides.length}"><span class="fx-ticker-label">${esc(sl.label)}</span><span>${sl.text}</span><a href="${esc(sl.href)}"${sl.external ? ' target="_blank" rel="noopener"' : ""}>${esc(sl.cta)}</a></div>`,
    )
    .join("");
  const authBtn = ME
    ? `<a class="fx-btn fx-btn--ghost fx-btn--sm fx-nav-login" href="#client-dashboard">Dashboard</a>`
    : isAdmin()
      ? `<a class="fx-btn fx-btn--ghost fx-btn--sm fx-nav-login" href="#admin-dashboard">Admin Panel</a>`
      : `<a class="fx-btn fx-btn--ghost fx-btn--sm fx-nav-login" href="#login">Log in</a>`;
  const drawerAuth = ME
    ? `<a class="fx-btn fx-btn--soft" href="#client-dashboard" onclick="closeMenu()">Your dashboard</a>${isAdmin() ? `<a class="fx-btn fx-btn--soft" href="#admin-dashboard" onclick="closeMenu()">Admin Panel</a>` : ""}<button class="fx-btn fx-btn--ghost" type="button" onclick="closeMenu();signOut('client')">Sign out of Client Area</button>`
    : isAdmin()
      ? `<a class="fx-btn fx-btn--soft" href="#admin-dashboard" onclick="closeMenu()">Open Admin Panel</a><button class="fx-btn fx-btn--ghost" type="button" onclick="closeMenu();signOut('admin')">Sign out of Admin Panel</button>`
      : `<a class="fx-btn fx-btn--primary" href="#register" onclick="closeMenu()">Get started</a><a class="fx-btn fx-btn--ghost" href="#login" onclick="closeMenu()">Log in</a>`;
  const drawerLinks = PUB.map(
    ([id, label]) => `<a href="#${id}"${active === id ? ' aria-current="page"' : ""} onclick="closeMenu()">${label}</a>`,
  ).join("");
  const support = s.support_email || "support.fundxnetwork@gmail.com";
  const discord = safeUrl(s.discord_url) || "https://discord.gg/TEY3AAfa";

  return `<div class="fx-site">
  <div class="fx-ticker" data-fx-ticker role="region" aria-label="FundX Network announcements">
    <div class="fx-ticker-in">
      <div class="fx-ticker-view">
        <div class="fx-ticker-track">${items}<i class="fx-ticker-progress" aria-hidden="true"></i></div>
      </div>
      <div class="fx-ticker-dots" aria-label="Announcement controls">${dots}</div>
    </div>
  </div>
  <header class="fx-nav">
    <div class="fx-nav-in">
      <a class="fx-logo" href="#home" aria-label="FundX Network home"><img src="${LOGO}" alt="FundX Network" width="48" height="48"></a>
      <nav class="fx-nav-links" aria-label="Main navigation">${links}</nav>
      <div class="fx-nav-actions">
        ${authBtn}
        <a class="fx-btn fx-btn--primary fx-btn--sm" href="#buy">Buy Challenge</a>
        <button class="fx-icon-btn fx-menu-btn" type="button" aria-label="Open menu" aria-expanded="false" aria-controls="fxDrawer" onclick="toggleMenu(this)"><span class="fx-menu-icon" aria-hidden="true"><span></span><span></span><span></span></span></button>
        <button class="fx-icon-btn" type="button" aria-label="Open cart" onclick="openCart()">${fxIcon("cart")}<span class="fx-cart-count" data-fx-cart-count data-empty="true">0</span></button>
      </div>
    </div>
  </header>
  <div class="fx-scrim" id="fxScrim" onclick="closeMenu()"></div>
  <aside class="fx-drawer" id="fxDrawer" aria-label="Site menu" aria-hidden="true">
    <div class="fx-drawer-head">
      <a class="fx-logo" href="#home" onclick="closeMenu()" aria-label="FundX Network home"><img src="${LOGO}" alt="FundX Network" width="40" height="40"></a>
      <button class="fx-icon-btn fx-drawer-close" type="button" aria-label="Close menu" onclick="closeMenu()">${fxIcon("close")}</button>
    </div>
    <div class="fx-drawer-body">
      <div class="fx-drawer-cta">
        <a class="fx-btn fx-btn--primary fx-btn--block" href="#buy" onclick="closeMenu()">Buy Challenge ${fxIcon("arrow")}</a>
      </div>
      <div>
        <p class="fx-drawer-title">Explore FundX Network</p>
        <nav class="fx-drawer-links" aria-label="All pages">${drawerLinks}</nav>
      </div>
      <div>
        <p class="fx-drawer-title">Your account</p>
        <div class="fx-drawer-cta">${drawerAuth}</div>
      </div>
      <div>
        <p class="fx-drawer-title">Community &amp; support</p>
        <div class="fx-drawer-cta">
          <a class="fx-btn fx-btn--soft" href="${esc(discord)}" target="_blank" rel="noopener">${fxIcon("discord")} Join the Discord community</a>
          <a class="fx-btn fx-btn--ghost" href="mailto:${esc(support)}">${fxIcon("mail")} ${esc(support)}</a>
        </div>
      </div>
    </div>
  </aside>`;
}

function footBar(site) {
  const s = (site && site.settings) || {};
  const support = s.support_email || "support.fundxnetwork@gmail.com";
  const discord = safeUrl(s.discord_url) || "https://discord.gg/TEY3AAfa";
  const firms = site.firms || [];
  const year = new Date().getFullYear();
  const firmLinks = firms.length
    ? firms.map((f) => `<a href="#partner-firms">${esc(f.name)}</a>`).join("")
    : `<a href="#partner-firms">Partner firms</a>`;
  return `<footer class="fx-footer">
    <div class="fx-wrap">
      <div class="fx-footer-top">
        <div class="fx-footer-brand">
          <img src="${LOGO}" alt="FundX Network" width="64" height="64">
          <p>Bigger opportunities. Smaller budgets. FundX Network makes funded account opportunities accessible through affordable participation packages and transparent giveaway cycles.</p>
          <div class="fx-social">
            <a href="${esc(discord)}" target="_blank" rel="noopener">${fxIcon("discord")} Discord</a>
            <a href="mailto:${esc(support)}">${fxIcon("mail")} Email support</a>
          </div>
        </div>
        <div class="fx-foot-col">
          <h4>Explore</h4>
          <a href="#home">Home</a>
          <a href="#about">About</a>
          <a href="#packages">Packages</a>
          <a href="#how-it-works">How It Works</a>
          <a href="#buy">Buy Challenge</a>
          <a href="#account-types">Account Types</a>
        </div>
        <div class="fx-foot-col">
          <h4>Resources</h4>
          <a href="#results">Results</a>
          <a href="#reviews">Traders Reviews</a>
          <a href="#faqs">FAQs</a>
          <a href="#payment-instructions">Payment Instructions</a>
          <a href="#contact">Contact</a>
          <a href="#${ME ? "client-dashboard" : "login"}">${ME ? "Your Dashboard" : "Client Area"}</a>
        </div>
        <div class="fx-foot-col">
          <h4>Partner Firms</h4>
          ${firmLinks}
          <a href="#partner-firms">All partner firms &rarr;</a>
        </div>
        <div class="fx-foot-col">
          <h4>Legal &amp; Support</h4>
          <a href="#terms">Terms &amp; Conditions</a>
          <a href="#privacy">Privacy Policy</a>
          <a href="#rules">Participation Rules</a>
          <a href="#contact">Support</a>
          <a href="mailto:${esc(support)}">${esc(support)}</a>
          <a href="#${isAdmin() ? "admin-dashboard" : "admin-login"}">Admin Panel</a>
        </div>
      </div>
      <div class="fx-footer-bottom">
        <p>&copy; ${year} FundX Network. All rights reserved.</p>
        <p><a href="#terms">Terms &amp; Conditions</a> &middot; <a href="#privacy">Privacy Policy</a> &middot; <a href="#rules">Participation Rules</a></p>
        <p class="fx-footer-note">${esc(s.footer_note || "Participation involves risk; nothing here guarantees winnings or trading results.")}</p>
      </div>
    </div>
  </footer>
  </div>`;
}

function pubShell(site, title, intro, body) {
  const path = parseHash().path;
  const label = (PUB.find(([id]) => id === path) || [path, title])[1];
  return `${navBar(site)}<main class="fx-wrap"><section class="fx-section fx-section--tight">
    <span class="fx-eyebrow">${esc(label)}</span>
    <h1 class="fx-page-title">${title}</h1>
    ${intro ? `<p class="fx-lead">${intro}</p>` : ""}
    <div style="margin-top:28px">${body}</div>
  </section></main>${footBar(site)}`;
}

/* ------------------------------------------------------------------ shared cards */

function pricingCard(p, i = 0) {
  const pkg = p.package;
  const c = p.cycle;
  const pct = Math.min(100, Math.round((p.interest_count / Math.max(1, p.min_required)) * 100));
  const tag = p.payment_collection_open ? "Payments open" : c ? "Cycle live" : "Next cycle soon";
  return `<article class="fx-price fx-reveal" data-slug="${esc(pkg.slug)}" style="--fx-delay:${i * 80}ms">
    <div class="fx-price-head">
      <span class="fx-price-name"><i aria-hidden="true"></i>${esc(pkg.name)}</span>
      <span class="fx-price-tag">${esc(tag)}</span>
    </div>
    <div class="fx-price-amount"><b>$${pkg.price}</b><span>one-time entry</span></div>
    <p class="fx-price-opp">${fxIcon("target")} Chance to win a <b>$${esc(pkg.opportunity_label)}</b> funded account</p>
    <p class="fx-price-desc">${esc(pkg.description || "")}</p>
    <ul class="fx-price-list">
      <li>${fxIcon("check")}Choose Instant Funding, 1-Step or 2-Step — firm dependent</li>
      <li>${fxIcon("check")}${Number(pkg.winners_per_cycle || 3)} winners per package each cycle</li>
      <li>${fxIcon("check")}Cycle opens at ${Number(p.min_required || 0)} confirmed participants</li>
      <li>${fxIcon("check")}One entry per package per cycle</li>
    </ul>
    <div class="fx-price-live">
      <div class="sp">${stageBadge(p)}<small>${c ? `${esc(c.name)} &middot; ends ${dt(c.ends_at)}` : "No active cycle"}</small></div>
      <div class="fx-progress" role="img" aria-label="${p.interest_count} of ${p.min_required} members interested"><i style="width:${pct}%"></i></div>
      <small>${p.interest_count}/${p.min_required} members interested &middot; ${p.remaining} places until minimum</small>
    </div>
    <div class="fx-price-actions">
      <a class="fx-btn fx-btn--primary fx-btn--block" href="#buy?pkg=${encodeURIComponent(pkg.slug)}">Buy ${esc(pkg.name)} &mdash; $${pkg.price}</a>
      <a class="fx-btn fx-btn--ghost fx-btn--block" href="#packages">Package details</a>
    </div>
  </article>`;
}

function pkgCard(p) {
  return pricingCard(p, 0);
}

function compareTable(packages) {
  if (!packages.length) return `<div class="fx-empty"><div class="fx-empty-icon">${fxIcon("layers")}</div><h3>Packages are being prepared</h3><p>Entry packages will appear here as soon as they are published.</p></div>`;
  const head = packages
    .map((p) => `<th scope="col">${esc(p.package.name)}<small style="display:block;font-family:var(--fx-font-body);font-weight:400;letter-spacing:0;color:var(--fx-dim);text-transform:none">$${p.package.price} entry</small></th>`)
    .join("");
  const row = (label, render) => `<tr>${label ? `<th scope="row">${label}</th>` : "<td></td>"}${packages.map((p) => `<td>${render(p)}</td>`).join("")}</tr>`;
  return `<div class="fx-compare fx-reveal"><div class="fx-compare-scroll"><table>
    <thead><tr><th scope="col">Compare</th>${head}</tr></thead>
    <tbody>
      ${row("Account opportunity", (p) => `<b>$${esc(p.package.opportunity_label)}</b>`)}
      ${row("Entry fee", (p) => `<b>$${p.package.price}</b> one-time`)}
      ${row("Minimum participants", (p) => `${p.min_required} interested members`)}
      ${row("Winners per cycle", (p) => `${Number(p.package.winners_per_cycle || 3)} per package`)}
      ${row("Entry limit", () => "1 entry per package per cycle")}
      ${row("Current cycle", (p) => (p.cycle ? `${esc(p.cycle.name)}<small style="display:block;color:var(--fx-dim)">ends ${dt(p.cycle.ends_at)}</small>` : `<span class="fx-badge fx-badge--muted">No active cycle</span>`))}
      ${row("Payment collection", (p) => (p.payment_collection_open ? `<span class="fx-badge fx-badge--open">Open</span>` : `<span class="fx-badge fx-badge--muted">Opens at ${p.min_required}</span>`))}
      ${row("", (p) => `<a class="fx-btn fx-btn--primary fx-btn--sm" href="#buy?pkg=${encodeURIComponent(p.package.slug)}">Choose ${esc(p.package.name)}</a>`)}
    </tbody>
  </table></div></div>`;
}

function faqList(faqs, limit) {
  const items = faqs.slice(0, limit || faqs.length);
  if (!items.length) {
    return `<div class="fx-empty"><div class="fx-empty-icon">${fxIcon("info")}</div><h3>FAQs are on the way</h3><p>Our team has not published any FAQs yet. Reach out on Discord or by email and we will answer directly.</p></div>`;
  }
  return items
    .map(
      (f) =>
        `<details data-q="${esc((f.question + " " + f.answer + " " + f.category).toLowerCase())}"><summary><span class="fx-faq-q">${esc(f.question)}</span><span class="fx-faq-icon" aria-hidden="true">${fxIcon("plus")}</span></summary><div class="fx-faq-a"><p>${esc(f.answer)}</p>${f.category ? `<span class="fx-faq-cat">${esc(f.category)}</span>` : ""}</div></details>`,
    )
    .join("");
}

function firmCode(f) {
  if (!f.code) return `<div class="fx-firm-code"><span>Affiliate code</span><span style="font-size:12px;color:var(--fx-dim);letter-spacing:0;text-transform:none">Coming soon</span></div>`;
  return `<div class="fx-firm-code"><span>Affiliate code</span><code>${esc(f.code)}</code><button type="button" data-code="${esc(f.code)}" onclick="copyText(this.dataset.code)" aria-label="Copy ${esc(f.name)} discount code">Copy</button></div>`;
}

function firmCard(f) {
  const logo = safeUrl(f.logo_url);
  const website = safeUrl(f.website_url);
  const offers = String(f.offers || "").trim();
  const types = (f.account_types || []).map((a) => `<span class="fx-chip">${esc(a)}</span>`).join("");
  return `<article class="fx-firm fx-reveal">
    <div class="fx-firm-head">
      <div class="fx-firm-logo">${logo ? `<img src="${esc(logo)}" alt="${esc(f.name)} logo" loading="lazy">` : esc(initials(f.name) || "FX")}</div>
      <div>
        <h3 class="fx-firm-name">${esc(f.name)}</h3>
        <p class="fx-firm-sub">${esc(f.sizes || "Approved partner firm")}</p>
      </div>
    </div>
    <p class="fx-firm-offer">${offers ? esc(offers) : "Current offers for this partner are published by the FundX team in Discord."}</p>
    ${firmCode(f)}
    ${types ? `<div class="fx-firm-types">${types}</div>` : ""}
    <div class="fx-firm-foot">
      ${website ? `<a class="fx-firm-link" href="${esc(website)}" target="_blank" rel="noopener noreferrer nofollow">Visit website ${fxIcon("external")}</a>` : `<span>Approved partner firm</span>`}
      <a class="fx-firm-link" href="#partner-firms">Partner details</a>
    </div>
  </article>`;
}

function firmsGrid(firms) {
  if (!firms.length) {
    return `<div class="fx-empty"><div class="fx-empty-icon">${fxIcon("building")}</div><h3>Partner firms will be announced here</h3><p>Approved prop firms, their offers and FundX affiliate codes are published as soon as they are confirmed.</p></div>`;
  }
  return `<div class="fx-firms">${firms.map(firmCard).join("")}</div>`;
}

function accountTypesGrid(types) {
  if (!types.length) {
    return `<div class="fx-empty"><div class="fx-empty-icon">${fxIcon("layers")}</div><h3>Account types will be announced here</h3><p>Account type concepts are published once partner firms confirm availability.</p></div>`;
  }
  const icons = ["bolt", "target", "layers", "compass"];
  return `<div class="fx-trust">${types
    .map(
      (a, i) =>
        `<article class="fx-trust-card fx-reveal" style="--fx-delay:${i * 70}ms"><div class="fx-step-icon">${fxIcon(icons[i % icons.length])}</div><h3>${esc(a.name)}</h3><p>${esc(a.description)} Firm-specific rules are set by each partner firm.</p></article>`,
    )
    .join("")}</div>`;
}

function resultRows(items) {
  return items.map((r) => [
    esc(r.type === "giveaway" ? "Giveaway" : "Cycle"),
    `<b>${esc(r.winner_name)}</b>`,
    esc(r.source),
    esc(r.firm),
    esc(r.value),
    dt(r.date),
    bd(r.status),
  ]);
}

function winnerCard(w, i) {
  return `<article class="fx-winner fx-reveal" style="--fx-delay:${i * 70}ms">
    <div class="fx-winner-top">
      <span class="fx-winner-type">${esc(w.type === "giveaway" ? "Giveaway winner" : "Cycle winner")}</span>
      ${bd(w.status)}
    </div>
    <h3 class="fx-winner-name">${esc(w.winner_name || "Winner")}</h3>
    <p class="fx-winner-value">${esc(w.value || "Funded account opportunity")}</p>
    <dl class="fx-winner-meta">
      <div><dt>Package</dt><dd>${esc(w.package_name || "—")}</dd></div>
      <div><dt>Source</dt><dd>${esc(w.source || "—")}</dd></div>
      <div><dt>Firm / prize</dt><dd>${esc(w.firm || "Pending assignment")}</dd></div>
      <div><dt>Announced</dt><dd>${dt(w.date)}</dd></div>
    </dl>
  </article>`;
}

function reviewsBlock(reviews) {
  if (!reviews.length) {
    return `<div class="fx-empty fx-reveal">
      <div class="fx-empty-icon">${fxIcon("quote")}</div>
      <h3>Verified trader reviews only</h3>
      <p>We publish reviews only after they are verified and approved by the FundX team. Nothing is written on a trader&apos;s behalf — and no reviews have been published yet.</p>
      <div class="fx-steps-cta" style="margin-top:6px">
        <a class="fx-btn fx-btn--primary" href="#contact">Share your experience</a>
        <a class="fx-btn fx-btn--ghost" href="#faqs">Read the FAQs</a>
      </div>
    </div>`;
  }
  const cards = reviews
    .map((r) => {
      const name = r.name || "Verified trader";
      const stars = r.rating ? `<div class="fx-stars" role="img" aria-label="${r.rating} out of 5 stars">${Array.from({ length: 5 }, (_, i) => (i < r.rating ? fxStar() : `<span style="opacity:.22">${fxStar()}</span>`)).join("")}</div>` : "";
      return `<article class="fx-review">${stars}${r.title ? `<h3 style="font-size:16px;margin:0">${esc(r.title)}</h3>` : ""}<p class="fx-review-body">&ldquo;${esc(r.body)}&rdquo;</p><div class="fx-review-person"><span class="fx-avatar" aria-hidden="true">${esc(initials(name) || "FX")}</span><div><b>${esc(name)}</b><small>${esc([r.country, r.package].filter(Boolean).join(" · ") || "Verified trader")}${r.created_at ? ` · ${dt(r.created_at)}` : ""}</small></div></div></article>`;
    })
    .join("");
  return `<div class="fx-review-rail" id="reviewsRail" tabindex="0" aria-label="Published trader reviews">${cards}</div>
    <div class="fx-rail-nav" style="margin-top:16px">
      <button class="fx-icon-btn" type="button" aria-label="Previous reviews" onclick="fxRail('reviewsRail', -1)"><span style="transform:rotate(180deg);display:grid">${fxIcon("arrow")}</span></button>
      <button class="fx-icon-btn" type="button" aria-label="Next reviews" onclick="fxRail('reviewsRail', 1)">${fxIcon("arrow")}</button>
    </div>`;
}

/* ------------------------------------------------------------------ homepage */

function heroTitleHtml(raw) {
  const value = String(raw || "BIGGER OPPORTUNITIES. SMALLER BUDGETS.").trim();
  const parts = value.split(/\.\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${esc(parts[0])}.<br><span class="fx-grad">${esc(parts.slice(1).join(". "))}.</span>`;
  }
  return esc(value);
}

function heroPackageCards(site) {
  const list = (site.packages || []).slice(0, 3);
  if (!list.length) return `<div class="fx-empty"><div class="fx-empty-icon">${fxIcon("layers")}</div><h3>Packages are being prepared</h3><p>Entry packages will appear here as soon as they are published.</p></div>`;
  return `<div class="fx-stack" aria-label="FundX Network entry packages">
    <div class="fx-stack-glow" aria-hidden="true"></div>
    ${list
      .map(
        (p) => `<a class="fx-card3d" data-slug="${esc(p.package.slug)}" href="#buy?pkg=${encodeURIComponent(p.package.slug)}" aria-label="Buy the ${esc(p.package.name)} package: $${p.package.price} entry for a $${esc(p.package.opportunity_label)} funded account opportunity">
      <div class="fx-card3d-top">
        <span class="fx-card3d-name">${esc(p.package.name)}</span>
        <span class="fx-card3d-entry">$${p.package.price} entry</span>
      </div>
      <p class="fx-card3d-value">$${esc(p.package.opportunity_label)}</p>
      <p class="fx-card3d-cap">funded account opportunity</p>
      <div class="fx-card3d-foot">
        ${stageBadge(p, true)}
        <span class="fx-card3d-cta">Buy challenge ${fxIcon("arrow")}</span>
      </div>
    </a>`,
      )
      .join("")}
  </div>`;
}

function statsSection(site) {
  const st = site.stats || {};
  const cells = [
    { value: Number(st.countries || 0), label: "Countries", sub: "with verified FundX members" },
    { value: Number(st.traders !== undefined ? st.traders : st.members || 0), label: "Traders", sub: "verified community members" },
    { value: Number(st.opportunity_pool || 0), label: "Total Rewards", sub: "in funded account opportunities", prefix: "$" },
  ];
  return `<section class="fx-section fx-section--tight fx-stats" id="stats" aria-label="Live FundX Network statistics">
    <div class="fx-wrap">
      <div class="fx-stats-panel fx-reveal">
        ${cells
          .map(
            (c) => `<div class="fx-stat">
          <p class="fx-stat-value" data-count="${c.value}" data-prefix="${c.prefix || ""}" aria-label="${c.prefix || ""}${c.value.toLocaleString("en-US")} ${c.label}">${c.prefix || ""}0</p>
          <p class="fx-stat-label">${esc(c.label)}</p>
          <p class="fx-stat-sub">${esc(c.sub)}</p>
        </div>`,
          )
          .join("")}
      </div>
      <div class="fx-stats-meta fx-reveal" style="--fx-delay:120ms">
        <span class="fx-chip fx-chip--dot"><b>${Number(st.cycles_completed || 0)}</b> completed cycles</span>
        <span class="fx-chip fx-chip--dot"><b>${(site.firms || []).length}</b> partner firms</span>
        <span class="fx-chip fx-chip--dot"><b>${(site.packages || []).length}</b> active packages</span>
        <span class="fx-chip fx-chip--dot"><b>${Number(st.winners || 0)}</b> winners announced</span>
        <span class="fx-chip fx-chip--dot">Updated live from platform records</span>
      </div>
    </div>
  </section>`;
}

function aboutSection(site) {
  return `<section class="fx-section" id="about">
    <div class="fx-wrap">
      <div class="fx-about-grid">
        <div class="fx-reveal">
          <span class="fx-eyebrow">About us</span>
          <h2 class="fx-h2">What is FundX Network?</h2>
          <p class="fx-lead">FundX Network is a funded account sponsorship platform created to make funded trading opportunities accessible to everyone.</p>
          <div class="fx-about-tags">
            <span class="fx-chip fx-chip--dot">Transparency</span>
            <span class="fx-chip fx-chip--dot">Fairness</span>
            <span class="fx-chip fx-chip--dot">Accessibility</span>
            <span class="fx-chip fx-chip--dot">Worldwide community</span>
          </div>
          <div class="fx-about-cards">
            <div class="fx-mini">
              <h4>What we are</h4>
              <p>A community-based sponsorship platform where participants choose an entry package, complete payment verification and join funded account selection cycles.</p>
            </div>
            <div class="fx-mini">
              <h4>What we are not</h4>
              <p>We are not a prop firm and we do not sell trading accounts directly. Winners receive sponsorship support to obtain accounts through approved prop firms.</p>
            </div>
          </div>
        </div>
        <div class="fx-about-panel fx-reveal" style="--fx-delay:120ms">
          <p>We allow participants to enter structured giveaway cycles for a chance to receive funded trading accounts through partnered prop firms. Our system is community-based and operates through Discord, where participants can choose an entry package, complete payment verification, and participate in upcoming funded account selection cycles.</p>
          <p>We are <strong>NOT</strong> a prop firm and we do <strong>NOT</strong> sell trading accounts directly. Instead, winners receive sponsored funding support to obtain accounts through approved prop firms.</p>
          <p>FundX Network focuses on transparency, fairness, accessibility, and providing affordable opportunities for traders worldwide.</p>
          <div class="fx-steps-cta" style="margin-bottom:0">
            <a class="fx-btn fx-btn--primary" href="#buy">Buy a challenge</a>
            <a class="fx-btn fx-btn--ghost" href="#partner-firms">Meet our partner firms</a>
          </div>
        </div>
      </div>
    </div>
  </section>`;
}

function howSection(site) {
  return `<section class="fx-section" id="how">
    <div class="fx-wrap">
      <div class="fx-sec-head fx-reveal">
        <div>
          <span class="fx-eyebrow">How it works</span>
          <h2 class="fx-h2">From sign-up to confirmed entry in six clear steps</h2>
          <p class="fx-lead">Every stage is recorded in your dashboard. No entry is confirmed until your payment has been manually verified by our team.</p>
        </div>
        <a class="fx-btn fx-btn--ghost fx-btn--sm" href="#how-it-works">Full guide ${fxIcon("arrow")}</a>
      </div>
      <div class="fx-steps">
        ${STEPS.map(
          (st, i) =>
            `<article class="fx-step fx-reveal" style="--fx-delay:${i * 70}ms">
          <div class="fx-step-num">Step ${String(i + 1).padStart(2, "0")}</div>
          <div class="fx-step-icon">${fxIcon(HOW_ICONS[i] || "check")}</div>
          <h3>${esc(st[0])}</h3>
          <p>${esc(st[1])}</p>
        </article>`,
        ).join("")}
      </div>
      <div class="fx-steps-cta fx-reveal">
        <a class="fx-btn fx-btn--primary" href="${ME ? "#client-packages" : "#register"}">${ME ? "Open your dashboard" : "Create your account"}</a>
        <a class="fx-btn fx-btn--ghost" href="#buy">Buy a challenge</a>
      </div>
    </div>
  </section>`;
}

function pricingSection(site) {
  const packages = site.packages || [];
  return `<section class="fx-section" id="pricing">
    <div class="fx-wrap" data-fx-tabs="pricing">
      <div class="fx-sec-head fx-reveal">
        <div>
          <span class="fx-eyebrow">Pricing &amp; packages</span>
          <h2 class="fx-h2">Small entry fees. Serious account opportunities.</h2>
          <p class="fx-lead">Choose the package that fits your budget. Every package gives you a chance to win a funded account opportunity through an approved partner firm.</p>
        </div>
        <div class="fx-tabs" role="tablist" aria-label="Package view">
          <button type="button" role="tab" aria-selected="true" tabindex="0" data-tab="plans" onclick="fxTab(this)">${fxIcon("layers")} Plans</button>
          <button type="button" role="tab" aria-selected="false" tabindex="-1" data-tab="compare" onclick="fxTab(this)">${fxIcon("balance")} Compare Plans</button>
        </div>
      </div>
      <div class="fx-tab-panel" data-tab-panel="plans" role="tabpanel" aria-label="Plans">
        ${packages.length ? `<div class="fx-price-grid">${packages.map((p, i) => pricingCard(p, i)).join("")}</div>` : `<div class="fx-empty"><div class="fx-empty-icon">${fxIcon("layers")}</div><h3>Packages are being prepared</h3><p>Entry packages will appear here as soon as they are published.</p></div>`}
      </div>
      <div class="fx-tab-panel" data-tab-panel="compare" role="tabpanel" aria-label="Compare plans" hidden>
        ${compareTable(packages)}
      </div>
    </div>
  </section>`;
}

function fiveRoundSection() {
  const nodes = [1, 2, 3, 4, 5]
    .map((n, i) => {
      const cls = n <= 3 ? " is-done" : n === 5 ? " is-target" : "";
      return `${i ? '<span class="fx-round-link" aria-hidden="true"></span>' : ""}<span class="fx-round-node${cls}">${n}</span>`;
    })
    .join("");
  return `<section class="fx-section" id="five-round">
    <div class="fx-wrap">
      <div class="fx-rounds fx-reveal">
        <div>
          <span class="fx-eyebrow">Five-round opportunity</span>
          <h2 class="fx-h2">Five eligible rounds unlock your account opportunity</h2>
          <p class="fx-lead">If you complete five eligible unsuccessful participation rounds without winning, your account opportunity confirmation benefit becomes applicable under the published participation rules. Winning ends the sequence, and eligible round progress is never reset automatically.</p>
          <div class="fx-steps-cta">
            <a class="fx-btn fx-btn--primary" href="#rules">Read participation rules</a>
            <a class="fx-btn fx-btn--ghost" href="#${ME ? "client-five-round-progress" : "how-it-works"}">${ME ? "Track your rounds" : "How rounds work"}</a>
          </div>
        </div>
        <div class="fx-rounds-track">
          <div class="fx-rounds-bar" aria-hidden="true">${nodes}</div>
          <span class="fx-chip"><b>01</b> A confirmed, non-winning entry in an eligible round counts toward your progress.</span>
          <span class="fx-chip"><b>02</b> Eligible rounds are counted per package and never reset automatically.</span>
          <span class="fx-chip"><b>03</b> Winning ends your five-round sequence for that account opportunity.</span>
          <span class="fx-chip"><b>05</b> After five eligible unsuccessful rounds, the account opportunity confirmation benefit applies as published.</span>
        </div>
      </div>
    </div>
  </section>`;
}

function reviewsSection(reviews) {
  return `<section class="fx-section" id="reviews-home">
    <div class="fx-wrap">
      <div class="fx-sec-head fx-reveal">
        <div>
          <span class="fx-eyebrow">Traders reviews</span>
          <h2 class="fx-h2">What traders say after taking part</h2>
          <p class="fx-lead">Only genuine, verified reviews from FundX Network participants are published here. Fake testimonials never make the cut.</p>
        </div>
        <a class="fx-btn fx-btn--ghost fx-btn--sm" href="#reviews">All reviews ${fxIcon("arrow")}</a>
      </div>
      ${reviewsBlock(reviews)}
    </div>
  </section>`;
}

function firmsSection(site) {
  const firms = site.firms || [];
  return `<section class="fx-section" id="firms-home">
    <div class="fx-wrap">
      <div class="fx-sec-head fx-reveal">
        <div>
          <span class="fx-eyebrow">Partner firms</span>
          <h2 class="fx-h2">Approved prop firms behind every account opportunity</h2>
          <p class="fx-lead">Winners choose a firm approved by FundX administrators. Use the FundX affiliate code shown for each partner when you register on their website.</p>
        </div>
        <a class="fx-btn fx-btn--ghost fx-btn--sm" href="#partner-firms">All partner firms ${fxIcon("arrow")}</a>
      </div>
      ${firmsGrid(firms)}
    </div>
  </section>`;
}

function winnersSection(results) {
  const recent = results.slice(0, 6);
  return `<section class="fx-section" id="winners">
    <div class="fx-wrap">
      <div class="fx-sec-head fx-reveal">
        <div>
          <span class="fx-eyebrow">Latest winners</span>
          <h2 class="fx-h2">Recent cycle and giveaway winners</h2>
          <p class="fx-lead">Winner records are managed by FundX administrators and published only after a cycle or giveaway is finalised.</p>
        </div>
        <a class="fx-btn fx-btn--ghost fx-btn--sm" href="#results">All results ${fxIcon("arrow")}</a>
      </div>
      ${
        recent.length
          ? `<div class="fx-winners">${recent.map(winnerCard).join("")}</div>`
          : `<div class="fx-empty fx-reveal">
        <div class="fx-empty-icon">${fxIcon("trophy")}</div>
        <h3>No winners published yet</h3>
        <p>Winners appear here as soon as an administrator finalises a cycle or giveaway. Nothing is generated automatically and no placeholders are shown.</p>
        <div class="fx-steps-cta" style="margin-top:6px"><a class="fx-btn fx-btn--ghost" href="#results">Open the results page</a></div>
      </div>`
      }
    </div>
  </section>`;
}

function trustSection(site) {
  const cards = [
    ["shield", "Transparent participation records", "Every interest, payment and confirmed entry is recorded in your dashboard and never reset automatically."],
    ["layers", "Clear package information", `Each package lists its entry price, account opportunity, minimum participants and winners per cycle before you join${site.packages.length ? ` — from $${site.packages[0].package.price}` : ""}.`],
    ["fileCheck", "Manual payment verification", "Our team verifies every payment before an entry becomes confirmed. Submitting proof alone does not activate an entry."],
    ["building", "Account opportunities", "Winners choose an account type across approved partner firms. Account rules, sizes and payouts are set by that partner firm."],
    ["pulse", "Track your participation", "Follow rounds, results and five-round progress in your dashboard. Published outcomes stay on the Results page."],
  ];
  return `<section class="fx-section" id="trust">
    <div class="fx-wrap">
      <div class="fx-sec-head fx-reveal">
        <div>
          <span class="fx-eyebrow">Trust &amp; transparency</span>
          <h2 class="fx-h2">How eligibility, payments and account opportunities really work</h2>
          <p class="fx-lead">No hidden steps. Here is exactly what happens from your first payment to a published result.</p>
        </div>
        <a class="fx-btn fx-btn--ghost fx-btn--sm" href="#rules">Participation rules ${fxIcon("arrow")}</a>
      </div>
      <div class="fx-trust">
        ${cards
          .map(
            ([icon, title, text], i) =>
              `<article class="fx-trust-card fx-reveal" style="--fx-delay:${i * 70}ms"><div class="fx-step-icon">${fxIcon(icon)}</div><h3>${esc(title)}</h3><p>${esc(text)}</p></article>`,
          )
          .join("")}
      </div>
    </div>
  </section>`;
}

function faqSection(site) {
  return `<section class="fx-section" id="faq">
    <div class="fx-wrap">
      <div class="fx-sec-head fx-reveal">
        <div>
          <span class="fx-eyebrow">FAQ</span>
          <h2 class="fx-h2">Questions, answered clearly</h2>
          <p class="fx-lead">Everything about packages, payments, cycles and eligibility. Expand a question to read the answer.</p>
        </div>
        <a class="fx-btn fx-btn--ghost fx-btn--sm" href="#faqs">All FAQs ${fxIcon("arrow")}</a>
      </div>
      <div class="fx-faq fx-reveal">${faqList(site.faqs || [])}</div>
    </div>
  </section>`;
}

function discordSection(site) {
  const s = site.settings || {};
  const discord = safeUrl(s.discord_url) || "https://discord.gg/TEY3AAfa";
  return `<section class="fx-section" id="community">
    <div class="fx-wrap">
      <div class="fx-discord fx-reveal">
        <div class="fx-discord-bg" aria-hidden="true"></div>
        <div class="fx-discord-bg2" aria-hidden="true"></div>
        <div class="fx-discord-copy">
          <span class="fx-eyebrow">Discord community</span>
          <h2 class="fx-h2">Trade alongside a community that keeps you informed</h2>
          <p class="fx-lead">Join our official Discord server for updates, support, participation guidance, and announcements. When payment collection opens or a cycle is finalised, the community hears it first.</p>
          <div class="fx-discord-points">
            <span class="fx-chip fx-chip--dot">Cycle announcements</span>
            <span class="fx-chip fx-chip--dot">Participation guidance</span>
            <span class="fx-chip fx-chip--dot">Human support tickets</span>
            <span class="fx-chip fx-chip--dot">Winner announcements</span>
          </div>
          <div class="fx-discord-cta">
            <a class="fx-btn fx-btn--primary fx-btn--lg" href="${esc(discord)}" target="_blank" rel="noopener">${fxIcon("discord")} Join Discord</a>
            <a class="fx-btn fx-btn--ghost fx-btn--lg" href="#contact">Contact support</a>
          </div>
        </div>
        <div class="fx-discord-visual" aria-hidden="true">
          <div class="fx-discord-window-bar"><i></i><i></i><i></i><span>FundX Network &middot; Community</span></div>
          <div class="fx-discord-window">
            <div class="fx-discord-rail">
              <strong><i></i>FundX Network</strong>
              <span class="is-active">announcements</span>
              <span>participation</span>
              <span>support</span>
              <span>results</span>
              <span>lounge</span>
            </div>
            <div class="fx-discord-main">
              <div class="fx-discord-msg"><i>${fxIcon("pulse")}</i><div><b>Cycle updates</b><span>Payment collection openings and cycle deadlines are posted as they happen.</span></div></div>
              <div class="fx-discord-msg"><i>${fxIcon("headset")}</i><div><b>Human support</b><span>Open a ticket and a team member replies with real answers.</span></div></div>
              <div class="fx-discord-msg"><i>${fxIcon("trophy")}</i><div><b>Winner announcements</b><span>Finalised winners are announced in the community and on the Results page.</span></div></div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>`;
}

async function pageHome() {
  const site = await loadSite();
  setTitle("Home");
  const s = site.settings || {};
  const prices = (site.packages || []).map((p) => Number(p.package.price || 0)).filter(Boolean);
  const minPrice = prices.length ? Math.min(...prices) : 0;
  const [resultsRes, reviewsRes] = await Promise.all([
    api("/api/public/results").catch(() => ({ items: [] })),
    api("/api/public/reviews").catch(() => ({ items: [] })),
  ]);
  const results = resultsRes.items || [];
  const reviews = reviewsRes.items || [];

  const hero = `<section class="fx-hero" id="top">
    <div class="fx-hero-grid" aria-hidden="true"></div>
    <div class="fx-hero-glow" aria-hidden="true"></div>
    <div class="fx-wrap fx-hero-in">
      <div>
        <span class="fx-hero-badge"><i aria-hidden="true"></i> Funded account opportunity platform</span>
        <h1>${heroTitleHtml(s.homepage_hero_title)}</h1>
        <p class="fx-hero-lead">Access bigger trading account opportunities through affordable participation packages and structured giveaway cycles.</p>
        <div class="fx-hero-cta">
          <a class="fx-btn fx-btn--primary fx-btn--lg" href="#buy">Buy Challenge ${fxIcon("arrow")}</a>
          <button class="fx-btn fx-btn--ghost fx-btn--lg" type="button" onclick="fxScroll('how')">See how it works</button>
        </div>
        <ul class="fx-hero-facts">
          <li>${fxIcon("building")} ${(site.firms || []).length} partner prop firms</li>
          <li>${fxIcon("layers")} ${(site.packages || []).length} entry packages${minPrice ? ` from $${minPrice}` : ""}</li>
          <li>${fxIcon("shield")} Manual payment verification</li>
          <li>${fxIcon("fileCheck")} Published cycle results</li>
        </ul>
      </div>
      ${heroPackageCards(site)}
    </div>
  </section>`;

  const main = `<main>
    ${hero}
    ${statsSection(site)}
    ${aboutSection(site)}
    ${howSection(site)}
    ${pricingSection(site)}
    ${fiveRoundSection()}
    ${reviewsSection(reviews)}
    ${firmsSection(site)}
    ${winnersSection(results)}
    ${trustSection(site)}
    ${faqSection(site)}
    ${discordSection(site)}
  </main>`;

  if (parseHash().path !== "home") return;
  render(`${navBar(site)}${main}${footBar(site)}`);
}

/* ------------------------------------------------------------------ secondary public pages */

async function pageAbout() {
  const site = await loadSite();
  setTitle("About");
  render(
    pubShell(
      site,
      "About FundX Network",
      "FundX Network is an affordable trading account opportunity platform with participation packages and giveaway cycles.",
      `<div class="fx-trust">
        <article class="fx-trust-card"><div class="fx-step-icon">${fxIcon("target")}</div><h3>Our mission</h3><p>We make participation in funded account opportunities accessible through low-cost entry packages, transparent cycles and manually verified payments.</p></article>
        <article class="fx-trust-card"><div class="fx-step-icon">${fxIcon("info")}</div><h3>Not a prop firm</h3><p>FundX Network is not a prop firm and does not provide trading capital itself. Winners receive account opportunities through supported partner firms.</p></article>
        <article class="fx-trust-card"><div class="fx-step-icon">${fxIcon("shield")}</div><h3>Transparent rules</h3><p>Every package lists its entry price, opportunity value, minimum participant threshold and winner count. Results are published after each cycle.</p></article>
        <article class="fx-trust-card"><div class="fx-step-icon">${fxIcon("headset")}</div><h3>Community support</h3><p>Our team supports members through Discord tickets and email at ${esc(site.settings.support_email || "support.fundxnetwork@gmail.com")}.</p></article>
      </div>`,
    ),
  );
}

async function pagePackages() {
  const site = await loadSite(true);
  setTitle("Packages");
  render(
    pubShell(
      site,
      "Participation Packages",
      "Every package maps a small entry fee to a funded account opportunity. Interest counts update live for the current cycle.",
      `<div class="fx-price-grid">${site.packages.map((p, i) => pricingCard(p, i)).join("")}</div>
      <div class="card" style="margin-top:18px"><h3 style="margin-top:0">How entries work</h3>
        <p class="m">1. Show your interest in a package for the current cycle. 2. When the admin opens payment collection you submit your transaction ID and proof. 3. Payments are verified manually. 4. Confirmed participants enter the cycle where winners are selected manually by our team.</p>
        <p class="m">Each package requires at least ${site.packages.length ? site.packages[0].min_required : 25} interested members before payment collection opens, and ${site.packages.length ? site.packages[0].package.winners_per_cycle : 3} winners are selected per package per cycle. One entry per user per package per cycle.</p>
        <div class="ch"><a class="btn" href="#buy">Buy Challenge</a><a class="btn o" href="${ME ? "#client-packages" : "#register"}">${ME ? "Go to Packages & Interest" : "Create an account"}</a></div>
      </div>`,
    ),
  );
}

async function pageHow() {
  const site = await loadSite();
  setTitle("How It Works");
  render(
    pubShell(
      site,
      "How It Works",
      "From registration to confirmed entry and published results.",
      `<div class="fx-steps">${STEPS.map(
        (st, i) =>
          `<article class="fx-step"><div class="fx-step-num">Step ${String(i + 1).padStart(2, "0")}</div><div class="fx-step-icon">${fxIcon(HOW_ICONS[i] || "check")}</div><h3>${esc(st[0])}</h3><p>${esc(st[1])}</p></article>`,
      ).join("")}</div>
      <div class="card" style="margin-top:18px"><h3>Giveaway cycles</h3>
        <p class="m">A cycle is the collection period for a package. Interest is tracked per package and cycle. Once the minimum number of interested members is reached, payment collection can be opened by an administrator. After payments are manually verified, confirmed participants wait for the cycle to be finalized.</p>
        <p class="m">Each cycle selects ${site.packages.length ? site.packages[0].package.winners_per_cycle : 3} winners per package. Results and winner records remain visible in the results page.</p>
      </div>
      <div class="card"><h3>Five-round benefit</h3>
        <div class="fx-rounds-bar" aria-hidden="true" style="margin:14px 0 18px">${[1, 2, 3, 4, 5]
          .map((n, i) => `${i ? '<span class="fx-round-link"></span>' : ""}<span class="fx-round-node${n <= 3 ? " is-done" : n === 5 ? " is-target" : ""}">${n}</span>`)
          .join("")}</div>
        <p class="m">If you complete five eligible unsuccessful rounds without winning, you qualify for the five-round confirmation benefit. Winning ends the sequence. Eligible rounds are never reset automatically and your full history is kept in your dashboard.</p>
      </div>`,
    ),
  );
}

async function pagePaymentInstructions() {
  const site = await loadSite(true);
  setTitle("Payment Instructions");
  const methods = site.paymentMethods;
  render(
    pubShell(
      site,
      "Payment Instructions",
      "Payments are verified manually. Your entry is confirmed only after an administrator approves your payment.",
      `<div class="fx-trust">${methods
        .map(
          (m) => `<article class="fx-trust-card"><div class="fx-step-icon">${fxIcon("wallet")}</div><h3>${esc(m.name)}</h3>${m.network ? `<p class="m">Network: ${esc(m.network)}</p>` : ""}<p>${esc(m.instructions)}</p>
          ${m.wallet_address ? `<code class="ad">${esc(m.wallet_address)}</code><div class="ch"><button class="btn o s" onclick="copyText('${esc(m.wallet_address)}')">Copy address</button></div>` : ""}</article>`,
        )
        .join("") || `<div class="empty">Payment methods will be published here once they are confirmed.</div>`}</div>
      <div class="card" style="margin-top:18px"><h3>What to do after paying</h3>
        <ul class="m"><li>Sign in and open your dashboard.</li><li>Show interest in your chosen package if you haven't already.</li><li>Wait until payment collection is open for that cycle.</li><li>Submit the transaction ID and upload your payment screenshot or receipt.</li><li>Track the status from Payment History: Pending, Under Review, Approved or Rejected.</li></ul>
        <p class="m">Payments are only accepted during an active cycle with payment collection open. Never send payments to addresses shared outside this page or the official Discord.</p>
        <div class="ch"><a class="btn" href="#${ME ? "client-payment-history" : "login"}">${ME ? "Submit Payment" : "Sign in to submit payment"}</a></div>
      </div>`,
    ),
  );
}

async function pagePartnerFirms() {
  const site = await loadSite(true);
  setTitle("Partner Firms");
  const firms = site.firms || [];
  render(
    pubShell(
      site,
      "Partner Firms",
      "Winners may select any firm approved by FundX administrators. Use the affiliate / discount code shown for each firm when you register with that partner.",
      `${firms.length ? `<p class="m">${firms.length} approved partner firm${firms.length === 1 ? "" : "s"}</p>` : ""}
      ${firmsGrid(firms)}
      <div class="card" style="margin-top:18px">
        <h3 style="margin-top:0">How to use your affiliate / discount code</h3>
        <ul class="m">
          <li>Choose the partner firm you want to join from the list above.</li>
          <li>Copy the affiliate / discount code shown next to that firm and enter it when you sign up or check out on the firm's website.</li>
          <li>Each firm has its own code, and account types, sizes and rules are set by that partner firm.</li>
          <li>Codes are managed by FundX administrators. If a code is missing, check back soon or contact support.</li>
        </ul>
        <div class="ch">
          <a class="btn o" href="#contact">Contact support</a>
          <a class="btn" href="${isAdmin() ? "#admin-partner-firms" : ME ? "#client-dashboard" : "#register"}">${isAdmin() ? "Manage partner firms" : ME ? "Go to your dashboard" : "Join FundX Network"}</a>
        </div>
      </div>`,
    ),
  );
}

async function pageAccountTypes() {
  const site = await loadSite(true);
  setTitle("Account Types");
  render(pubShell(site, "Available Account Types", "General concepts only. Firm rules vary.", accountTypesGrid(site.accountTypes)));
}

async function pageResults() {
  const site = await loadSite();
  setTitle("Results");
  let items = [];
  try {
    items = (await api("/api/public/results")).items || [];
  } catch (e) {
    items = [];
  }
  const cycles = items.filter((i) => i.type === "cycle");
  const giveaways = items.filter((i) => i.type === "giveaway");
  render(
    pubShell(
      site,
      "Giveaway Results",
      "Verified winners from completed cycles and published giveaways.",
      `<div class="ch">
        <button class="btn o s" onclick="filterResults('all')">All</button>
        <button class="btn o s" onclick="filterResults('cycle')">Cycle Winners</button>
        <button class="btn o s" onclick="filterResults('giveaway')">Giveaway Winners</button>
      </div>
      <div id="resCycle">${Tb(["Type", "Winner", "Source", "Firm / Prize", "Value", "Date", "Status"], resultRows(cycles), "No cycle winners published yet.")}</div>
      <div id="resGiveaway">${Tb(["Type", "Winner", "Source", "Firm / Prize", "Value", "Date", "Status"], resultRows(giveaways), "No giveaway winners published yet.")}</div>`,
    ),
  );
}

function filterResults(kind) {
  const c = $("#resCycle");
  const g = $("#resGiveaway");
  if (!c || !g) return;
  c.style.display = kind === "giveaway" ? "none" : "block";
  g.style.display = kind === "cycle" ? "none" : "block";
}

async function pageReviews() {
  const site = await loadSite();
  setTitle("Reviews");
  let reviews = [];
  try {
    reviews = (await api("/api/public/reviews")).items || [];
  } catch (e) {
    reviews = [];
  }
  render(
    pubShell(
      site,
      "Traders Reviews",
      "Only approved, genuine reviews from FundX Network participants are published here.",
      reviewsBlock(reviews),
    ),
  );
}

async function pageFaqs() {
  const site = await loadSite(true);
  setTitle("FAQs");
  render(
    pubShell(
      site,
      "FAQs",
      "Search by keyword or browse by category.",
      `<input class="q" id="faqSearch" type="search" placeholder="Search FAQs…" aria-label="Search FAQs" oninput="filterFaqs()">
      <div id="faqList" class="fx-faq" style="margin-top:18px">${faqList(site.faqs)}</div>
      <p class="m" id="faqEmpty" style="display:none">No FAQs match your search.</p>`,
    ),
  );
}

function filterFaqs() {
  const q = ($("#faqSearch").value || "").toLowerCase().trim();
  let visible = 0;
  $$("#faqList details").forEach((d) => {
    const show = !q || d.dataset.q.includes(q);
    d.style.display = show ? "" : "none";
    if (show) visible++;
  });
  const empty = $("#faqEmpty");
  if (empty) empty.style.display = visible ? "none" : "block";
}

async function pageContact() {
  const site = await loadSite(true);
  setTitle("Contact");
  const email = (ME && ME.email) || "";
  const name = (ME && ME.full_name) || "";
  render(
    pubShell(
      site,
      "Contact Us",
      `${esc(site.settings.support_email || "support.fundxnetwork@gmail.com")} &middot; <a href="${esc(safeUrl(site.settings.discord_url) || "https://discord.gg/TEY3AAfa")}" target="_blank" rel="noopener">Discord</a>`,
      `<div class="fx-checkout">
        <form class="card" id="contactForm" onsubmit="submitContact(event)" novalidate>
          <label for="cName">Full name</label><input id="cName" name="full_name" value="${esc(name)}" autocomplete="name" required><em data-f="full_name"></em>
          <label for="cEmail">Email</label><input id="cEmail" name="email" type="email" value="${esc(email)}" autocomplete="email" required><em data-f="email"></em>
          <label for="cSubject">Subject</label><input id="cSubject" name="subject" required><em data-f="subject"></em>
          <label for="cMessage">Message</label><textarea id="cMessage" name="message" rows="5" required></textarea><em data-f="message"></em>
          <div class="ch"><button class="btn" type="submit">Send message</button></div>
          <div class="ms" role="alert"></div>
        </form>
        <div class="fx-benefits">
          <div class="fx-benefit"><div class="fx-benefit-icon">${fxIcon("headset")}</div><div><h3>Human support</h3><p>Real people answer support tickets and email — usually within ${esc(site.settings.support_hours || "24 hours")}.</p></div></div>
          <div class="fx-benefit"><div class="fx-benefit-icon">${fxIcon("discord")}</div><div><h3>Discord community</h3><p>Cycle updates, participation guidance and announcements are posted in our official Discord server.</p></div></div>
          <div class="fx-benefit"><div class="fx-benefit-icon">${fxIcon("fileCheck")}</div><div><h3>What to include</h3><p>For payment or cycle questions, include your account email and, where relevant, the payment reference.</p></div></div>
        </div>
      </div>`,
    ),
  );
}

async function submitContact(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const body = Object.fromEntries(new FormData(form).entries());
  await busy(btn, async () => {
    try {
      const res = await api("/api/contact", { method: "POST", body });
      form.reset();
      formMsg(form, res.message || "Your message has been sent.", "s");
      T("Message sent. We'll reply within 24 hours.");
    } catch (err) {
      applyFieldErrors(form, err);
      T(err.message, "e");
    }
  });
}

function legalShell(title, blocks) {
  return loadSite().then((site) => {
    setTitle(title);
    const icons = ["info", "fileCheck", "shield", "balance", "layers"];
    render(
      pubShell(
        site,
        title,
        "Last updated: " + dt(new Date().toISOString()),
        `<div class="fx-trust">${blocks
          .map((b, i) => `<article class="fx-trust-card"><div class="fx-step-icon">${fxIcon(icons[i % icons.length])}</div><h3>${esc(b[0])}</h3><p>${esc(b[1])}</p></article>`)
          .join("")}</div>`,
      ),
    );
  });
}

async function pageTerms() {
  await legalShell("Terms & Conditions", [
    ["Eligibility", "You must be at least 18 years old and provide accurate registration information. One account per person."],
    ["Participation packages", "Entry fees are payment for participation in a giveaway cycle. They are not deposits, investments, or purchases of trading accounts."],
    ["Payment verification", "Entries are confirmed only after manual verification of your payment. Submitting payment proof does not guarantee confirmation."],
    ["Cycles and winners", "Each package requires the published minimum number of participants before payment collection opens. Winners are selected manually by the FundX team and published results are final."],
    ["Risk notice", "Participation involves risk. Nothing on this platform guarantees winnings, trading results, or profits."],
  ]);
}

async function pagePrivacy() {
  await legalShell("Privacy Policy", [
    ["Information we collect", "Account details (name, email, optional Discord username), participation records, payment transaction references, and uploaded payment proofs."],
    ["How we use it", "To operate accounts, verify payments, manage giveaway cycles, deliver notifications, and provide support."],
    ["Payment proofs", "Uploaded proofs are stored securely and are visible only to you and FundX administrators."],
    ["Retention", "Records are retained while your account is active and afterwards as required for audit and dispute resolution."],
    ["Contact", "For privacy requests contact our support team through the contact page."],
  ]);
}

async function pageRules() {
  await legalShell("Participation Rules", [
    ["One entry per package per cycle", "You may submit one active entry per package in each cycle. You may enter all three packages."],
    ["Interest and thresholds", "Interest is recorded per package and cycle. Payment collection opens only after the minimum number of interested members is reached and an administrator opens collection."],
    ["Confirmed participants", "Only approved payments create confirmed entries. Rejected payments do not activate entries."],
    ["Winners", "Three winners per package per cycle are selected manually by the FundX team. Winning ends your five-round sequence."],
    ["Five-round benefit", "Five eligible unsuccessful rounds qualify you for the five-round confirmation benefit. Eligible rounds are counted only for confirmed, non-winning entries. Progress never resets automatically and full history is retained."],
    ["Third-cycle loyalty", "Members who complete three qualifying cycles unlock entry to the Third-Cycle Loyalty Giveaway."],
  ]);
}
