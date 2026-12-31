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
const NAV_MAIN = ["home", "about", "packages", "how-it-works", "partner-firms", "results", "faqs", "contact"];

const STEPS = [
  ["Create your account", "Register with your email, verify your address, and sign in to your client dashboard."],
  ["Choose your package", "Select a $10, $25 or $50 entry package and show your interest for the current cycle."],
  ["Submit your payment request", "When payment collection opens, submit your transaction ID and payment proof."],
  ["Manual verification", "Our team verifies your payment before your entry becomes confirmed."],
  ["Confirmed entry", "Approved payments activate your entry in the current giveaway cycle."],
  ["Follow your cycle", "Track rounds, results, giveaways and your five-round progress from the dashboard."],
];

function siteSetting(key, fallback = "") {
  return (SITE && SITE.settings && SITE.settings[key]) || fallback;
}

function navBar(site) {
  const s = (site && site.settings) || {};
  const labelOf = (id) => (PUB.find(([pid]) => pid === id) || [id, cap(id)])[1];
  const links = NAV_MAIN.map((id) => {
    const active = parseHash().path === id ? ' aria-current="page"' : "";
    return `<a href="#${id}"${active}>${labelOf(id)}</a>`;
  }).join("");
  const auth = ME
    ? `<a class="btn o" href="#${isAdmin() ? "admin-dashboard" : "client-dashboard"}">${isAdmin() ? "Admin Panel" : "Dashboard"}</a><button class="btn" onclick="signOut()">Sign Out</button>`
    : `<a class="btn o" href="#login">Login</a><a class="btn" href="#register">Get Started</a>`;
  const drLinks = PUB.map(([id, label]) => `<a href="#${id}" onclick="closeMenu()">${label}</a>`).join("");
  const drAuth = ME
    ? `<a href="#${isAdmin() ? "admin-dashboard" : "client-dashboard"}" onclick="closeMenu()">${isAdmin() ? "Admin Panel" : "Dashboard"}</a><button class="btn" onclick="signOut()">Sign Out</button>`
    : `<a href="#login" onclick="closeMenu()">Login</a><a class="btn" href="#register" onclick="closeMenu()">Get Started</a>`;
  return `<div class="bn">${esc(s.announcement || "Bigger opportunities. Smaller budgets.")}<a href="#packages">View Packages</a></div>
  <header class="nav"><div class="w">
    <a href="#home" aria-label="FundX Network home"><img class="logo" src="${LOGO}" alt="FundX Network"></a>
    <nav class="nl" aria-label="Main navigation">${links}</nav>
    <div class="nr">${auth}</div>
    <button class="mn2" aria-label="Open menu" onclick="$('#dr').classList.toggle('on')">&#9776; Menu</button>
  </div>
  <div id="dr" class="dr">${drLinks}<a class="btn o" href="https://discord.gg/TEY3AAfa" target="_blank" rel="noopener">Create a Ticket</a>${drAuth}</div></header>`;
}

function closeMenu() {
  const dr = $("#dr");
  if (dr) dr.classList.remove("on");
}

function footBar(site) {
  const s = (site && site.settings) || {};
  const support = s.support_email || "support.fundxnetwork@gmail.com";
  const discord = s.discord_url || "https://discord.gg/TEY3AAfa";
  return `<footer><div class="w">
    <div class="g3">
      <div><img class="logo" src="${LOGO}" alt="FundX Network"><p class="m">Bigger Opportunities. Smaller Budgets.</p></div>
      <div>${PUB.map(([id, label]) => `<a href="#${id}">${label}</a>`).join("")}</div>
      <div>
        <a href="#terms">Terms &amp; Conditions</a>
        <a href="#privacy">Privacy Policy</a>
        <a href="#rules">Participation Rules</a>
        <a href="#${ME ? (ME.role === "admin" ? "admin-dashboard" : "client-dashboard") : "login"}">${ME ? "Your Dashboard" : "Client Area"}</a>
        <a href="#admin-dashboard">Admin Panel</a>
      </div>
      <div class="m">${esc(support)}<br><a href="${esc(discord)}" target="_blank" rel="noopener">Official Discord</a></div>
    </div>
    <p class="m">${esc(s.footer_note || "Participation involves risk; nothing here guarantees winnings or trading results.")}</p>
    <p class="m">&copy; ${new Date().getFullYear()} FundX Network. All rights reserved.</p>
  </div></footer>`;
}

function pubShell(site, title, intro, body) {
  return `${navBar(site)}<main class="w"><section class="sec"><h1>${title}</h1>${intro ? `<p class="m" style="max-width:70ch">${intro}</p>` : ""}${body}</section></main>${footBar(site)}`;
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

function pkgCard(p) {
  const pkg = p.package;
  const c = p.cycle;
  const pct = Math.min(100, Math.round((p.interest_count / Math.max(1, p.min_required)) * 100));
  return `<article class="card${pkg.slug === "growth" ? " ft" : ""}">
    <small>${esc(pkg.name)} &mdash; $${pkg.price} Entry Package</small>
    <p class="m" style="margin-bottom:0">Chance to win a</p>
    <h3 class="big">$${esc(pkg.opportunity_label)}</h3>
    <p><b>funded account</b></p>
    <p>Entry Fee: <b>$${pkg.price}</b></p>
    <div class="bar" role="img" aria-label="${p.interest_count} of ${p.min_required} members interested"><i style="width:${pct}%"></i></div>
    <p class="m">${p.interest_count}/${p.min_required} members interested &middot; ${p.remaining} remaining</p>
    <p>${bd(stageLabel(p))} ${c ? `<span class="m">${esc(c.name)} &middot; ends ${dt(c.ends_at)}</span>` : ""}</p>
    <ul class="m">
      <li>Chance to win a $${esc(pkg.opportunity_label)} funded account.</li>
      <li>Winner may choose an available account type: Instant Funding, 1-Step or 2-Step Challenge.</li>
      <li>Account type availability depends on the chosen supported prop firm.</li>
      <li>Three winners per package per cycle once ${p.min_required} confirmed participants are reached.</li>
      <li>Entry valid for one giveaway cycle only.</li>
    </ul>
    <a class="btn" href="${ME ? (isAdmin() ? "#admin-packages" : "#client-packages") : "#register"}">${ME && !isAdmin() ? "Show Interest" : ME ? "Manage Package" : "Get Started"}</a>
    <a class="btn o" href="#how-it-works">How It Works</a>
  </article>`;
}

function faqList(faqs, limit) {
  const items = faqs.slice(0, limit || faqs.length);
  if (!items.length) return `<div class="empty">No FAQs have been published yet.</div>`;
  return items
    .map(
      (f) =>
        `<details class="f" data-q="${esc((f.question + " " + f.answer + " " + f.category).toLowerCase())}"><summary>${esc(f.question)}</summary><p class="m">${esc(f.answer)} <small>(${esc(f.category || "General")})</small></p></details>`,
    )
    .join("");
}

function firmCode(f) {
  if (!f.code) return `<p class="m" style="margin:8px 0 0">Affiliate / discount code coming soon.</p>`;
  return `<div style="margin-top:10px">
    <small>Affiliate / discount code</small>
    <div class="row" style="margin-top:4px">
      <code class="tag" style="border-style:solid;font-family:ui-monospace,monospace;font-size:14px;font-weight:700;padding:4px 12px">${esc(f.code)}</code>
      <button class="btn o s" type="button" data-code="${esc(f.code)}" onclick="copyText(this.dataset.code)" aria-label="Copy ${esc(f.name)} discount code">Copy code</button>
    </div>
  </div>`;
}

function firmsGrid(firms) {
  if (!firms.length) return `<div class="empty">Partner firms will be announced here.</div>`;
  return `<div class="g3">${firms
    .map(
      (f) =>
        `<article class="card">${
          f.logo_url
            ? `<div style="height:56px;display:grid;place-items:center"><img src="${esc(f.logo_url)}" alt="${esc(f.name)} logo" style="max-height:48px;max-width:180px"></div>`
            : `<div style="height:56px;border:1px dashed var(--ln);border-radius:10px;display:grid;place-items:center" class="m">${esc(f.name)}</div>`
        }<h3>${esc(f.name)}</h3>${firmCode(f)}<p class="m">${esc(f.sizes || "Account sizes are published by the admin team.")}</p>${(f.account_types || []).length ? `<div class="pill-list">${f.account_types.map((a) => `<span class="chip">${esc(a)}</span>`).join("")}</div>` : ""}</article>`,
    )
    .join("")}</div>`;
}

function accountTypesGrid(types) {
  if (!types.length) return `<div class="empty">Account types will be announced here.</div>`;
  return `<div class="g3">${types
    .map(
      (a) =>
        `<div class="card"><h3>${esc(a.name)}</h3><p class="m">${esc(a.description)} Firm-specific rules are set by each partner firm.</p></div>`,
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

async function pageHome() {
  const site = await loadSite();
  setTitle("Home");
  const s = site.settings;
  const stats = site.stats;
  let results = [];
  try {
    results = (await api("/api/public/results")).items || [];
  } catch (e) {
    results = [];
  }
  const recent = results.slice(0, 5);
  const heroTitle = esc(siteSetting("homepage_hero_title", "BIGGER OPPORTUNITIES. SMALLER BUDGETS.")).replace(/\.\s+/, ".<br>");
  const statCards = [
    [stats.members || 0, "Verified members"],
    [stats.cycles_completed || 0, "Completed cycles"],
    [stats.winners || 0, "Winners announced"],
  ];

  const hero = `<div class="hbg"><div class="w"><div class="hero">
    <div>
      <div class="lt">Listed on <b>Trustpilot</b></div>
      <h1>${heroTitle}</h1>
      <p class="m" style="max-width:60ch">Access bigger trading account opportunities through affordable participation packages and structured giveaway cycles.</p>
      <div class="ch"><a class="btn" href="#packages">Explore Packages</a><a class="btn o" href="#how-it-works">How It Works</a></div>
    </div>
    <div class="scene" aria-hidden="true">
      <i class="ring r1"></i><i class="ring r2"></i><i class="streak"></i>
      <div class="stage">
        ${site.packages
          .slice(0, 3)
          .map(
            (p, i) =>
              `<div class="gc c${i}"><small>${esc(p.package.name)} &middot; $${p.package.price} entry</small><b>$${esc(p.package.opportunity_label)}</b><span class="m">account opportunity</span></div>`,
          )
          .join("")}
      </div>
    </div>
  </div></div></div>`;

  const about = `<section class="sec">
    <div class="ab">
      <h2>About Us</h2>
      <h3>What is FundX Network?</h3>
      <p>FundX Network is a funded account sponsorship platform created to make funded trading opportunities accessible to everyone.</p>
      <p>We allow participants to enter structured giveaway cycles for a chance to receive funded trading accounts through partnered prop firms. Our system is community-based and operates through Discord, where participants can choose an entry package, complete payment verification, and participate in upcoming funded account selection cycles.</p>
      <p>We are <b>NOT</b> a prop firm and we do <b>NOT</b> sell trading accounts directly. Instead, winners receive sponsored funding support to obtain accounts through approved prop firms.</p>
      <p>FundX Network focuses on transparency, fairness, accessibility, and providing affordable opportunities for traders worldwide.</p>
    </div>
    <div class="g3 stg">
      ${statCards.map(([value, label]) => `<div class="card stc"><h2>${Number(value).toLocaleString("en-US")}</h2><p class="m">${esc(label)}</p></div>`).join("")}
    </div>
  </section>`;

  const body = `${about}
  <section class="sec">
    <div class="sp"><div><h2>Participation packages</h2><p class="m">Live interest for the current cycle of each package.</p></div><a class="btn o" href="#packages">All package details</a></div>
    <div class="g3">${site.packages.map(pkgCard).join("")}</div>
  </section>
  <section class="sec">
    <h2>How it works</h2>
    <div class="g3">${STEPS.map((st, i) => `<div class="card"><b style="color:var(--blue)">Step ${i + 1}</b><h3>${esc(st[0])}</h3><p class="m">${esc(st[1])}</p></div>`).join("")}</div>
  </section>
  <section class="sec">
    <h2>Five-round confirmation benefit</h2>
    <p class="m" style="max-width:70ch">If you complete five eligible unsuccessful participation rounds without winning, your account opportunity confirmation benefit becomes applicable under the published participation rules. Winning ends the sequence, and eligible round progress is never reset automatically.</p>
    <div class="rd" aria-hidden="true">${[1, 2, 3, 4, 5].map((n, i) => (i ? "<s></s>" : "") + `<div class="${n < 3 ? "k" : n === 3 ? "u" : ""}">${n}</div>`).join("")}</div>
    <a class="btn o" href="#rules">Read participation rules</a>
  </section>
  <section class="sec">
    <div class="sp"><div><h2>Partner firms</h2><p class="m">Winners may choose a firm approved by FundX administrators.</p></div><a class="btn o" href="#partner-firms">All partner firms</a></div>
    ${firmsGrid(site.firms)}
  </section>
  <section class="sec">
    <div class="sp"><div><h2>Available account types</h2><p class="m">General concepts only. Firm rules vary.</p></div><a class="btn o" href="#account-types">Account type details</a></div>
    ${accountTypesGrid(site.accountTypes)}
  </section>
  <section class="sec">
    <div class="sp"><div><h2>Latest results</h2><p class="m">Published after each cycle and giveaway is finalized.</p></div><a class="btn o" href="#results">All results</a></div>
    ${recent.length ? Tb(["Type", "Winner", "Source", "Firm / Prize", "Value", "Date", "Status"], resultRows(recent)) : `<div class="card"><p class="m">Results are published here after each cycle is finalized.</p><a class="btn o" href="#results">All results</a></div>`}
  </section>
  <section class="sec">
    <h2>Trust and transparency</h2>
    <div class="g3">${["Transparent participation records", "Clear package information", "Manual payment verification", "Visible participation history", "Published cycle results"].map((x) => `<div class="card">${esc(x)}</div>`).join("")}</div>
  </section>
  <section class="sec">
    <div class="sp"><h2>FAQ preview</h2><a class="btn o" href="#faqs">View All FAQs</a></div>
    ${faqList(site.faqs, 3)}
  </section>
  <section class="sec card">
    <h2>STAY CONNECTED WITH FUNDX NETWORK</h2>
    <p class="m">Join our official Discord server for updates, support, participation guidance, and announcements.</p>
    <a class="btn" href="${esc(s.discord_url || "https://discord.gg/TEY3AAfa")}" target="_blank" rel="noopener">Join Discord</a>
    <a class="btn o" href="#contact">Contact Support</a>
  </section>`;
  if (parseHash().path !== "home") return;
  render(`${navBar(site)}<main>${hero}<div class="w">${body}</div></main>${footBar(site)}`);
}

async function pageAbout() {
  const site = await loadSite();
  setTitle("About");
  render(
    pubShell(
      site,
      "About FundX Network",
      "FundX Network is an affordable trading account opportunity platform with participation packages and giveaway cycles.",
      `<div class="grid2">
        <div class="card"><h3>Our mission</h3><p class="m">We make participation in funded account opportunities accessible through low-cost entry packages, transparent cycles and manually verified payments.</p></div>
        <div class="card"><h3>Not a prop firm</h3><p class="m">FundX Network is not a prop firm and does not provide trading capital itself. Winners receive account opportunities through supported partner firms.</p></div>
        <div class="card"><h3>Transparent rules</h3><p class="m">Every package lists its entry price, opportunity value, minimum participant threshold and winner count. Results are published after each cycle.</p></div>
        <div class="card"><h3>Community support</h3><p class="m">Our team supports members through Discord tickets and email at ${esc(site.settings.support_email || "support.fundxnetwork@gmail.com")}.</p></div>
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
      `<div class="g3">${site.packages.map(pkgCard).join("")}</div>
      <div class="card" style="margin-top:18px"><h3>How entries work</h3>
        <p class="m">1. Show your interest in a package for the current cycle. 2. When the admin opens payment collection you submit your transaction ID and proof. 3. Payments are verified manually. 4. Confirmed participants enter the cycle where winners are selected manually by our team.</p>
        <p class="m">Each package requires at least ${site.packages.length ? site.packages[0].min_required : 25} interested members before payment collection opens, and ${site.packages.length ? site.packages[0].package.winners_per_cycle : 3} winners are selected per package per cycle. One entry per user per package per cycle.</p>
        <a class="btn" href="${ME ? "#client-packages" : "#register"}">${ME ? "Go to Packages & Interest" : "Create an account"}</a>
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
      `<div class="g3">${STEPS.map((st, i) => `<div class="card"><b style="color:var(--blue)">Step ${i + 1}</b><h3>${esc(st[0])}</h3><p class="m">${esc(st[1])}</p></div>`).join("")}</div>
      <div class="card" style="margin-top:18px"><h3>Giveaway cycles</h3>
        <p class="m">A cycle is the collection period for a package. Interest is tracked per package and cycle. Once the minimum number of interested members is reached, payment collection can be opened by an administrator. After payments are manually verified, confirmed participants wait for the cycle to be finalized.</p>
        <p class="m">Each cycle selects ${site.packages.length ? site.packages[0].package.winners_per_cycle : 3} winners per package. Results and winner records remain visible in the results page.</p>
      </div>
      <div class="card"><h3>Five-round benefit</h3>
        <div class="rd" aria-hidden="true">${[1, 2, 3, 4, 5].map((n, i) => (i ? "<s></s>" : "") + `<div class="${n < 3 ? "k" : n === 3 ? "u" : ""}">${n}</div>`).join("")}</div>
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
      `<div class="g3">${methods
        .map(
          (m) => `<div class="card"><h3>${esc(m.name)}</h3>${m.network ? `<p class="m">Network: ${esc(m.network)}</p>` : ""}<p class="m">${esc(m.instructions)}</p>
          ${m.wallet_address ? `<code class="ad">${esc(m.wallet_address)}</code><div class="ch"><button class="btn o s" onclick="copyText('${esc(m.wallet_address)}')">Copy address</button></div>` : ""}</div>`,
        )
        .join("")}</div>
      <div class="card" style="margin-top:18px"><h3>What to do after paying</h3>
        <ul class="m"><li>Sign in and open your dashboard.</li><li>Show interest in your chosen package if you haven't already.</li><li>Wait until payment collection is open for that cycle.</li><li>Submit the transaction ID and upload your payment screenshot or receipt.</li><li>Track the status from Payment History: Pending, Under Review, Approved or Rejected.</li></ul>
        <p class="m">Payments are only accepted during an active cycle with payment collection open. Never send payments to addresses shared outside this page or the official Discord.</p>
        <a class="btn" href="#${ME ? "client-payment-history" : "login"}">${ME ? "Submit Payment" : "Sign in to submit payment"}</a>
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
          <a class="btn" href="${ME ? (isAdmin() ? "#admin-partner-firms" : "#client-dashboard") : "#register"}">${ME ? (isAdmin() ? "Manage partner firms" : "Go to your dashboard") : "Join FundX Network"}</a>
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
  render(
    pubShell(
      site,
      "Member Reviews",
      "Only approved, real reviews are published.",
      `<div class="card"><p class="m">No published reviews yet. Reviews are verified and moderated by the FundX team before publication.</p>
      <a class="btn" href="#contact">Share your experience</a> ${bd("Pending Review")} ${bd("Published")}</div>`,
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
      <div id="faqList">${faqList(site.faqs)}</div>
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
      `${esc(site.settings.support_email || "support.fundxnetwork@gmail.com")} &middot; <a href="${esc(site.settings.discord_url || "https://discord.gg/TEY3AAfa")}" target="_blank" rel="noopener">Discord</a>`,
      `<form class="card" id="contactForm" onsubmit="submitContact(event)" novalidate>
        <label for="cName">Full name</label><input id="cName" name="full_name" value="${esc(name)}" autocomplete="name" required><em data-f="full_name"></em>
        <label for="cEmail">Email</label><input id="cEmail" name="email" type="email" value="${esc(email)}" autocomplete="email" required><em data-f="email"></em>
        <label for="cSubject">Subject</label><input id="cSubject" name="subject" required><em data-f="subject"></em>
        <label for="cMessage">Message</label><textarea id="cMessage" name="message" rows="5" required></textarea><em data-f="message"></em>
        <button class="btn" type="submit">Send message</button>
        <div class="ms" role="alert"></div>
      </form>`,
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
    render(
      pubShell(
        site,
        title,
        "Last updated: " + dt(new Date().toISOString()),
        blocks.map((b) => `<div class="card"><h3>${esc(b[0])}</h3><p class="m">${esc(b[1])}</p></div>`).join(""),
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
