const CL = [
  ["client-dashboard", "Dashboard"],
  ["client-packages", "Packages & Interest"],
  ["client-my-packages", "My Packages"],
  ["client-my-participation", "My Participation"],
  ["client-payment-history", "Payments"],
  ["client-five-round-progress", "Five-Round Progress"],
  ["client-giveaways", "Giveaways"],
  ["client-notifications", "Notifications"],
  ["client-support", "Support"],
  ["client-profile", "Profile"],
  ["client-settings", "Settings"],
];

let preselectPackageId = null;
let clientDashCache = null;

async function dash(force = false) {
  if (clientDashCache && !force) return clientDashCache;
  clientDashCache = await api("/api/dashboard");
  return clientDashCache;
}

function clientShell(active, content) {
  const links = CL.map(([id, label]) => `<a href="#${id}" class="${id === active ? "on" : ""}" ${id === active ? 'aria-current="page"' : ""}>${label}</a>`).join("");
  const ownerEmail = (ADMIN_ME && ADMIN_ME.email || "").trim().toLowerCase();
  const clientEmail = (ME && ME.email || "").trim().toLowerCase();
  const showAdminPanel = !!ownerEmail && ownerEmail === clientEmail && isOwner();
  return `<div class="lay">
    <aside class="sb" aria-label="Client navigation">
      <a href="#home" aria-label="FundX Network home"><img class="logo" src="${LOGO}" alt="FundX Network" style="height:36px;margin-bottom:6px"></a>
      <div class="m" style="font-size:12px;margin:0 0 8px 4px">Client Area</div>
      ${links}
      <div style="margin-top:14px;border-top:1px solid var(--ln);padding-top:10px">
        ${showAdminPanel ? '<a href="#admin-dashboard">Open Admin Panel</a>' : ""}
        <a href="#home">Back to website</a>
        <button class="link" style="padding:8px 10px;font-size:14px" onclick="signOut('client')">Sign out</button>
      </div>
    </aside>
    <main class="mn">${content}</main>
  </div>`;
}

function pageHead(title, sub, right = "") {
  return `<div class="sp" style="margin-bottom:10px"><div><h1 style="font-size:clamp(26px,4vw,38px);margin-bottom:4px">${esc(title)}</h1>${sub ? `<p class="m" style="margin:0">${sub}</p>` : ""}</div>${right}</div>`;
}

const CL_PAGES = {
  "client-dashboard": clientDashboard,
  "client-packages": clientPackages,
  "client-my-packages": clientMyPackages,
  "client-my-participation": clientMyParticipation,
  "client-payment-history": clientPaymentHistory,
  "client-five-round-progress": clientFiveRound,
  "client-giveaways": clientGiveaways,
  "client-notifications": clientNotifications,
  "client-support": clientSupport,
  "client-profile": clientProfile,
  "client-settings": clientSettings,
};

async function renderClient(route) {
  if (!ME) {
    if (!ME_ERROR && !ME_CHECKED) await loadMe();
    if (ME_ERROR) {
      render(sessionErrorView(ME_ERROR, "We couldn't open your Client dashboard", "client"));
      return;
    }
  }
  if (!ME) {
    T("Please sign in to the Client Area to continue.", "e");
    return go(`login?next=${encodeURIComponent(route)}`);
  }
  setTitle("Dashboard");
  render(clientShell(route, loadingView("Loading your dashboard…")));
  const fn = CL_PAGES[route] || clientDashboard;
  try {
    const html = await fn();
    if (parseHash().path !== route) return;
    render(clientShell(route, html));
    if (route === "client-payment-history") initPaymentForm();
    if (route === "client-settings" && AUTO_START_2FA) {
      AUTO_START_2FA = false;
      startTwoFactorSetup();
    }
  } catch (err) {
    if (parseHash().path !== route) return;
    if (err.sessionExpired || err.status === 401) {
      ME = null;
      ME_CHECKED = true;
      AUTH_NOTICE = err.message || "Your session has expired. Please sign in again.";
      T(AUTH_NOTICE, "e");
      return go(`login?next=${encodeURIComponent(route)}`);
    }
    render(
      clientShell(
        route,
        `${pageHead("Something went wrong", "")}<div class="ms e" role="alert">${esc(err.message || "Could not load this page.")}</div>
        <p class="m">Your session is still active. This looks like a temporary server problem.</p>
        <div class="ch"><button class="btn o" onclick="route()">Try again</button></div>`,
      ),
    );
  }
}

/* ------------------------------------------------------------------ dashboard */

async function clientDashboard() {
  const d = await dash(true);
  const a = d.account;
  const p = d.profile;
  const unread = d.stats.unread_notifications || 0;
  const current = d.current_cycles || [];
  const activeViews = (d.packages || []).filter((v) => v.cycle && v.cycle.status === "active");
  const currentCards = current.length
    ? current
        .map((c) => {
          const view = activeViews.find((v) => v.cycle && v.cycle.id === c.id);
          const pct = view ? Math.min(100, Math.round((view.interest_count / Math.max(1, view.min_required)) * 100)) : 0;
          return `<div class="card">
            <div class="sp"><div><small>${esc(c.package_name)} &middot; ${esc(c.name)}</small><h3 style="margin:2px 0">${view ? `${view.interest_count}/${view.min_required} interested` : "Active cycle"}</h3></div>${bd(c.payment_collection_open ? "Payment Collection Open" : "Collecting Interest")}</div>
            <div class="bar"><i style="width:${pct}%"></i></div>
            <p class="m">Ends ${dt(c.ends_at)} (${relative(c.ends_at)}) &middot; ${view ? `${view.confirmed_count} confirmed participants` : ""}</p>
            ${view && view.can_pay ? `<a class="btn s" href="#client-payment-history" onclick="preselectPackage('${view.package.id}')">Submit payment</a>` : ""}
            ${view && view.can_show_interest ? `<button class="btn s" onclick="showInterest('${view.package.id}', this)">Show interest</button>` : ""}
          </div>`;
        })
        .join("")
    : `<div class="empty">No active cycle right now. Check back soon or explore packages.</div>`;

  const next = d.next_cycle
    ? `<div class="card"><h3>Next cycle</h3><p class="m">${esc(d.next_cycle.package_name || "")} &middot; ${esc(d.next_cycle.name || "")}</p><p>Starts ${dtt(d.next_cycle.starts_at)}</p></div>`
    : "";

  const recentNotes = (d.notifications || []).slice(0, 5);
  const tfaBanner = ME && ME.two_factor_prompt
    ? `<div class="card sec-banner" role="region" aria-label="Two-factor authentication invitation">
        <div class="sp">
          <div>
            <h3 style="margin:0 0 4px">Protect your account with two-factor authentication</h3>
            <p class="m" style="margin:0">Add a 6-digit code from an authenticator app when you sign in. Optional, and you can turn it on or off at any time.</p>
          </div>
          <div class="ch" style="margin:0">
            <button class="btn s" type="button" onclick="startTwoFactorSetup()">Set up 2FA</button>
            <button class="btn o s" type="button" onclick="dismissTwoFactorPrompt(this)">Not now</button>
          </div>
        </div>
      </div>`
    : "";
  return `
    ${pageHead(`Welcome back, ${esc((p.full_name || "").split(" ")[0] || "Member")}`, `Member since ${dt(p.created_at)} &middot; ${bd(p.is_verified ? "Verified" : "Unverified")} &middot; ${bd(p.status)}`, `<div class="row"><a class="btn o" href="#client-packages">Explore Packages</a>${unread ? `<a class="btn" href="#client-notifications">${unread} unread</a>` : ""}</div>`)}
    ${tfaBanner}
    <div class="g3">
      <div class="card stat"><b>${esc(a.active_package || "—")}</b><small>Active package</small></div>
      <div class="card stat"><b style="font-size:20px">${esc(a.participation_status)}</b><small>Participation status</small></div>
      <div class="card stat"><b>${a.total_cycles_completed}</b><small>Cycles completed</small></div>
      <div class="card stat"><b>${a.total_eligible_rounds} / 5</b><small>Eligible rounds</small></div>
      <div class="card stat"><b>${a.giveaway_participation_count}</b><small>Giveaway participations</small></div>
      <div class="card stat"><b style="font-size:20px">${bd(a.payment_status)}</b><small>Payment status</small></div>
    </div>
    <div class="sec-sm">
      <h2>Current cycle</h2>
      <div class="g3">${currentCards}${next}</div>
    </div>
    <div class="sec-sm">
      <div class="sp"><h2>Your packages</h2><a class="btn o s" href="#client-packages">Manage interest</a></div>
      ${Tb(
        ["Package", "Entry", "Opportunity", "Cycle", "Interest", "Payment", "Entry status", "Round progress"],
        (d.packages || []).map((v) => [
          `<b>${esc(v.package.name)}</b>`,
          money(v.package.price),
          money(v.package.opportunity_value).replace("$", "$") + "",
          esc((v.cycle && v.cycle.name) || "—"),
          v.interest ? bd(v.interest.status === "converted" ? "Confirmed" : "Interest recorded") : `<span class="m">None</span>`,
          v.payment ? bd(v.payment.status) : `<span class="m">—</span>`,
          v.participation ? bd(v.participation.status === "completed" ? (v.participation.result === "won" ? "Won" : "Completed") : "Confirmed") : `<span class="m">Not confirmed</span>`,
          v.round ? `${v.round.eligible_rounds} / 5` : "—",
        ]),
        "No packages available yet.",
      )}
    </div>
    <div class="grid2 sec-sm">
      <div class="card">
        <div class="sp"><h3 style="margin:0">Recent notifications</h3><a href="#client-notifications">View all</a></div>
        ${
          recentNotes.length
            ? recentNotes.map((n) => `<div class="nt" style="padding:8px 10px;margin-top:8px;border-left:3px solid var(--blue)"><b>${esc(n.title)}</b><div class="m" style="font-size:13px">${esc(n.body)}</div><small class="m">${dtt(n.created_at)}</small></div>`).join("")
            : `<p class="m">You have no notifications yet.</p>`
        }
      </div>
      <div class="card">
        <h3 style="margin-top:0">Quick actions</h3>
        <div class="ch"><a class="btn o" href="#client-packages">Show interest</a><a class="btn o" href="#client-payment-history">Submit payment</a><a class="btn o" href="#client-five-round-progress">Round progress</a><a class="btn o" href="#client-giveaways">Giveaways</a><a class="btn o" href="#client-support">Support</a></div>
        <p class="m">Third-cycle loyalty: ${a.third_cycle.qualifying_cycles} of 3 qualifying cycles completed ${a.third_cycle.eligible ? bd("Eligible") : ""}</p>
        <div class="bar"><i style="width:${Math.min(100, Math.round((a.third_cycle.qualifying_cycles / 3) * 100))}%"></i></div>
      </div>
    </div>`;
}

/* ------------------------------------------------------------------ packages & interest */

async function clientPackages() {
  const d = await dash(true);
  const cards = (d.packages || [])
    .map((v) => {
      const pkg = v.package;
      const c = v.cycle;
      const pct = Math.min(100, Math.round((v.interest_count / Math.max(1, v.min_required)) * 100));
      let action = "";
      let statusLine = "";
      if (v.participation) {
        statusLine = `Your entry is confirmed for ${esc(c ? c.name : "this cycle")}. ${v.participation.is_winner ? bd("Won") : ""}`;
        action = `<a class="btn o" href="#client-my-participation">View entry</a>`;
      } else if (v.payment) {
        statusLine = `Payment ${bd(v.payment.status)} &middot; Reference ${esc(v.payment.reference)}`;
        action = `<a class="btn o" href="#client-payment-history">View payment</a>`;
      } else if (v.interest) {
        statusLine = v.can_pay
          ? "Payment collection is open. Submit your payment to confirm your entry."
          : esc(v.payment_reason || "Interest recorded for this cycle.");
        action = v.can_pay ? `<a class="btn" href="#client-payment-history" onclick="preselectPackage('${pkg.id}')">Submit Payment</a>` : `<button class="btn o" disabled>Awaiting Payment Collection</button>`;
      } else if (v.can_show_interest) {
        statusLine = "Show your interest to join the current cycle for this package.";
        action = `<button class="btn" onclick="showInterest('${pkg.id}', this)">Show Interest</button>`;
      } else {
        statusLine = esc(v.interest_reason || v.payment_reason || "Not available for this cycle.");
        action = `<button class="btn o" disabled>Unavailable</button>`;
      }
      return `<article class="card${pkg.slug === "growth" ? " ft" : ""}">
        <div class="sp"><div><small>${esc(pkg.name)} package</small><h3 class="big" style="margin:4px 0">${money(pkg.price)}</h3></div><div style="text-align:right"><small>Opportunity</small><h3 style="margin:4px 0">${money(pkg.opportunity_value)}</h3></div></div>
        <p class="m">${esc(pkg.description || "")}</p>
        <div class="sp"><span>${bd(stageLabel(v))}</span>${c ? `<span class="m">${esc(c.name)} &middot; ends ${dt(c.ends_at)}</span>` : ""}</div>
        <div class="bar" role="img" aria-label="${v.interest_count} of ${v.min_required} members interested"><i style="width:${pct}%"></i></div>
        <p class="m">${v.interest_count}/${v.min_required} members interested &middot; ${v.remaining} remaining &middot; ${v.confirmed_count} confirmed</p>
        <div class="nt" style="padding:8px 10px;margin:8px 0">${statusLine}</div>
        ${v.interest ? `<p>${bd(v.interest.status === "converted" ? "Confirmed" : "Interest recorded")}</p>` : ""}
        <div class="ch">${action}${v.participation ? "" : `<a class="btn o" href="#client-payment-history" onclick="preselectPackage('${pkg.id}')">Payments</a>`}</div>
      </article>`;
    })
    .join("");
  return `
    ${pageHead("Packages & Interest", `${d.packages.length} packages &middot; minimum ${d.packages.length ? d.packages[0].min_required : 25} interested members opens payment collection`)}
    <div class="card" style="margin-bottom:16px">
      <h3 style="margin-top:0">How interest and payment work</h3>
      <p class="m">Show interest for a package in the current cycle. When enough members show interest, the admin opens payment collection. Only after your payment is manually verified does your entry become confirmed. One active interest and one active payment per package per cycle.</p>
      <div class="ch">${d.packages.map((v) => `<span class="chip">${esc(v.package.name)}: ${v.interest_count}/${v.min_required}</span>`).join("")}</div>
    </div>
    <div class="g3">${cards || `<div class="empty">No packages are available right now.</div>`}</div>`;
}

async function showInterest(packageId, btn) {
  await busy(btn, async () => {
    try {
      const res = await api(`/api/packages/${packageId}/interest`, { method: "POST" });
      clientDashCache = null;
      T(res.message || "Interest recorded.");
      await route();
    } catch (err) {
      T(err.message, "e");
      if (err.code === "ALREADY_INTERESTED" || err.code === "NO_ACTIVE_CYCLE") {
        clientDashCache = null;
        route();
      }
    }
  });
}

function preselectPackage(packageId) {
  preselectPackageId = packageId;
}

/* ------------------------------------------------------------------ my packages */

async function clientMyPackages() {
  const d = await dash(true);
  const parts = d.participations || [];
  const payments = d.payments || [];
  const packages = d.packages || [];
  const pkgPrice = {};
  packages.forEach((v) => (pkgPrice[v.package.id] = v.package));

  const cards = packages
    .filter((v) => v.participation || v.payment || (v.interest && v.interest.status === "converted"))
    .map((v) => {
      const pkg = v.package;
      const part = v.participation;
      const payment = v.payment;
      return `<div class="card">
        <div class="sp"><div><small>${esc(pkg.name)} &middot; ${esc((v.cycle && v.cycle.name) || "")}</small><h3 style="margin:4px 0">${money(pkg.opportunity_value)} opportunity</h3></div>${part ? bd(part.status === "confirmed" ? "Confirmed" : part.result === "won" ? "Won" : "Completed") : payment ? bd(payment.status) : bd("Interest recorded")}</div>
        <dl class="kv">
          <dt>Entry fee</dt><dd>${money(pkg.price)}</dd>
          <dt>Reference</dt><dd>${esc((part && part.payment_reference) || (payment && payment.reference) || "—")}</dd>
          <dt>Cycle</dt><dd>${esc((v.cycle && v.cycle.name) || "—")} ${v.cycle ? `&middot; ${cap(v.cycle.status)}` : ""}</dd>
          <dt>Confirmed</dt><dd>${part ? dt(part.confirmed_at) : "—"}</dd>
          <dt>Result</dt><dd>${part ? bd(part.result === "pending" ? "Pending" : part.result === "won" ? "Won" : "Not won") : "—"}</dd>
        </dl>
        <div class="ch"><a class="btn o s" href="#client-my-participation">Participation</a><a class="btn o s" href="#client-payment-history">Payments</a></div>
      </div>`;
    })
    .join("");

  return `
    ${pageHead("My Packages", "Every package you have shown interest in, paid for, or confirmed.")}
    ${cards ? `<div class="g3">${cards}</div>` : `<div class="card"><p class="m">You haven't joined any packages yet. Show interest in a package to get started.</p><a class="btn" href="#client-packages">Explore Packages</a></div>`}
    <div class="sec-sm">
      <h2>Payment records</h2>
      ${Tb(
        ["Reference", "Package", "Cycle", "Amount", "Status", "Submitted"],
        payments.map((p) => [esc(p.reference), esc(p.package_name), esc(p.cycle_name), money(p.amount), bd(p.status), dt(p.created_at)]),
        "No payments submitted yet.",
      )}
    </div>`;
}

/* ------------------------------------------------------------------ my participation */

async function clientMyParticipation() {
  const d = await dash(true);
  const parts = d.participations || [];
  const a = d.account;
  const activeParts = parts.filter((p) => p.status === "confirmed");
  const history = parts.filter((p) => p.status !== "confirmed");
  return `
    ${pageHead("My Participation", "Your confirmed entries, cycle history and results.")}
    <div class="g3">
      <div class="card stat"><b style="font-size:20px">${esc(a.active_package || "—")}</b><small>Active package</small></div>
      <div class="card stat"><b>${parts.length}</b><small>Total entries</small></div>
      <div class="card stat"><b>${a.total_cycles_completed}</b><small>Completed cycles</small></div>
      <div class="card stat"><b>${a.total_wins}</b><small>Total wins</small></div>
    </div>
    <div class="sec-sm">
      <h2>Active entries</h2>
      ${Tb(
        ["Package", "Cycle", "Reference", "Status", "Confirmed", "Result"],
        activeParts.map((p) => [`<b>${esc(p.package_name)}</b>`, esc(p.cycle_name), esc(p.payment_reference), bd(p.status), dt(p.confirmed_at), bd(p.is_winner ? "Won" : "Pending")]),
        "No confirmed entries yet. Confirm a package payment to enter a cycle.",
      )}
    </div>
    <div class="sec-sm">
      <h2>Cycle history</h2>
      ${Tb(
        ["Package", "Cycle", "Reference", "Result", "Confirmed", "Completed"],
        history.map((p) => [`<b>${esc(p.package_name)}</b>`, esc(p.cycle_name), esc(p.payment_reference), bd(p.result === "won" ? "Won" : "Not won"), dt(p.confirmed_at), dt(p.completed_at)]),
        "Completed cycles will appear here after a cycle is finalized.",
      )}
    </div>
    <div class="sec-sm">
      <h2>Giveaway participations</h2>
      <p class="m">You have entered ${a.giveaway_participation_count} giveaway(s). <a href="#client-giveaways">View giveaways</a></p>
    </div>`;
}

/* ------------------------------------------------------------------ payments */

function paymentMethodOptions(methods, selectedName) {
  return methods.map((m) => `<option value="${esc(m.name)}" ${m.name === selectedName ? "selected" : ""}>${esc(m.name)}${m.network ? " — " + esc(m.network) : ""}</option>`).join("");
}

async function clientPaymentHistory() {
  const [d, site] = await Promise.all([dash(true), loadSite(true)]);
  const options = (d.packages || []).filter((v) => v.can_pay);
  const payments = d.payments || [];
  const rejected = payments.filter((p) => p.status === "rejected");
  const methods = site.paymentMethods;

  const optionMap = {};
  options.forEach((v) => (optionMap[v.package.id] = v));
  if (preselectPackageId && !optionMap[preselectPackageId]) preselectPackageId = null;
  const selected = preselectPackageId || (options[0] && options[0].package.id) || "";
  preselectPackageId = null;

  const form = options.length
    ? `<form class="card" id="payForm" onsubmit="submitPayment(event)" novalidate style="margin-bottom:16px">
        <h3 style="margin-top:0">Submit a payment</h3>
        <p class="m">Payments are verified manually. Enter the transaction ID and upload a screenshot or receipt (PNG, JPG, WEBP or PDF, max 5 MB).</p>
        <label for="pkgSel">Package</label>
        <select id="pkgSel" name="package_id" required onchange="updatePaymentAmount()">
          ${options.map((v) => `<option value="${v.package.id}" ${v.package.id === selected ? "selected" : ""}>${esc(v.package.name)} — ${money(v.package.price)} (${esc(v.cycle.name)})</option>`).join("")}
        </select><em data-f="package_id"></em>
        <div class="sp" style="margin:8px 0"><span class="m">Amount to send</span><span class="pkgprice" id="payAmount">—</span></div>
        <label for="methodSel">Payment method</label>
        <select id="methodSel" name="method" required onchange="updateMethodInfo()">
          ${methods.length ? paymentMethodOptions(methods, "") : `<option value="USDT (ERC20)">USDT (ERC20)</option>`}
        </select><em data-f="method"></em>
        <div id="methodInfo" class="nt card" style="margin:10px 0;padding:12px 14px"></div>
        <label for="txId">Transaction ID</label><input id="txId" name="transaction_id" placeholder="e.g. 0x…" autocomplete="off" required><em data-f="transaction_id"></em>
        <label for="payNote">Note (optional)</label><textarea id="payNote" name="note" rows="2" maxlength="500"></textarea><em data-f="note"></em>
        <label for="proofFile">Payment proof (screenshot or receipt)</label>
        <input id="proofFile" name="proof" type="file" accept="image/png,image/jpeg,image/webp,application/pdf" required>
        <em data-f="proof"></em>
        <button class="btn" type="submit" style="margin-top:8px">Submit Payment for Verification</button>
        <div class="ms" role="alert"></div>
      </form>`
    : `<div class="card" style="margin-bottom:16px">
        <h3 style="margin-top:0">No payment available right now</h3>
        <p class="m">To submit a payment:</p>
        <ol class="m"><li>Show interest in a package in the current cycle.</li><li>Wait until the minimum interested members is reached and the admin opens payment collection.</li><li>Return here to submit your transaction ID and proof.</li></ol>
        <div class="g3">${(d.packages || [])
          .map((v) => `<div class="card"><b>${esc(v.package.name)}</b><div>${bd(stageLabel(v))}</div><p class="m" style="margin:6px 0">${esc(v.payment_reason || v.interest_reason || "")}</p>${v.can_show_interest ? `<button class="btn s" onclick="showInterest('${v.package.id}', this)">Show Interest</button>` : ""}</div>`)
          .join("")}</div>
        <div class="ch"><a class="btn o" href="#client-packages">Go to Packages &amp; Interest</a></div>
      </div>`;

  const rejectedNote = rejected.length
    ? `<div class="ms e" role="alert" style="display:block;margin-bottom:14px">${rejected
        .slice(0, 2)
        .map((p) => `Payment ${esc(p.reference)} (${esc(p.package_name)}) was rejected${p.admin_note ? `: ${esc(p.admin_note)}` : "."} You may submit a new payment with corrected details.`)
        .join("<br>")}</div>`
    : "";

  return `
    ${pageHead("Payments", "Submit payment proof and track verification status.")}
    ${rejectedNote}
    ${form}
    <div class="sp"><h2>Payment history</h2><span class="m">Pending &rarr; Under Review &rarr; Approved / Rejected</span></div>
    ${Tb(
      ["Reference", "Package", "Cycle", "Amount", "Method", "Transaction ID", "Submitted", "Status", "Proof"],
      payments.map(
        (p) => [
          `<b>${esc(p.reference)}</b>`,
          esc(p.package_name),
          esc(p.cycle_name),
          money(p.amount),
          esc(p.method),
          `<code style="font-size:12px">${esc(p.transaction_id)}</code>`,
          dt(p.created_at),
          `${bd(p.status)}${p.admin_note ? `<div class="m" style="font-size:12px;margin-top:4px">${esc(p.admin_note)}</div>` : ""}`,
          p.proof && p.proof.url ? `<a class="btn o s" href="${p.proof.url}" target="_blank" rel="noopener">View</a>` : "—",
        ],
      ),
      "No payments submitted yet.",
    )}`;
}

function updatePaymentAmount() {
  const sel = $("#pkgSel");
  const out = $("#payAmount");
  if (!sel || !out) return;
  const opt = sel.options[sel.selectedIndex];
  const text = opt ? opt.textContent : "";
  const match = text.match(/—\s*(\$[\d,.]+)/);
  out.textContent = match ? match[1] : "—";
}

function updateMethodInfo() {
  const sel = $("#methodSel");
  const box = $("#methodInfo");
  if (!sel || !box) return;
  const m = (SITE.paymentMethods || []).find((x) => x.name === sel.value);
  if (!m) {
    box.innerHTML = `<p class="m" style="margin:0">Send the exact package amount using your selected method, then enter the transaction ID and upload the receipt.</p>`;
    return;
  }
  box.innerHTML = `<b>${esc(m.name)}</b>${m.network ? `<div class="m">Network: ${esc(m.network)}</div>` : ""}<p class="m" style="margin:6px 0">${esc(m.instructions)}</p>${
    m.wallet_address
      ? `<code class="ad">${esc(m.wallet_address)}</code><div class="ch"><button type="button" class="btn o s" onclick="copyText('${esc(m.wallet_address)}')">Copy address</button></div>`
      : ""
  }`;
}

function initPaymentForm() {
  if ($("#pkgSel")) {
    updatePaymentAmount();
    updateMethodInfo();
    const form = $("#payForm");
    if (form) form.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

async function submitPayment(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const fileInput = $("#proofFile");
  const file = fileInput && fileInput.files && fileInput.files[0];
  if (!file) {
    form.querySelector('em[data-f="proof"]').textContent = "Upload your payment screenshot or receipt";
    return;
  }
  const allowed = ["image/png", "image/jpeg", "image/webp", "application/pdf"];
  if (!allowed.includes(file.type)) {
    form.querySelector('em[data-f="proof"]').textContent = "Upload a PNG, JPG, WEBP or PDF file";
    return;
  }
  if (file.size > 5 * 1024 * 1024) {
    form.querySelector('em[data-f="proof"]').textContent = "File must be 5 MB or smaller";
    return;
  }
  const fd = new FormData();
  fd.append("package_id", form.package_id.value);
  fd.append("method", form.method.value);
  fd.append("transaction_id", form.transaction_id.value.trim());
  fd.append("note", form.note.value.trim());
  fd.append("proof", file);
  await busy(btn, async () => {
    try {
      const res = await api("/api/payments", { method: "POST", body: fd });
      clientDashCache = null;
      T(res.message || "Payment submitted for verification.");
      await route();
    } catch (err) {
      applyFieldErrors(form, err);
      T(err.message, "e");
    }
  });
}

/* ------------------------------------------------------------------ five-round progress */

async function clientFiveRound() {
  const [rounds, site] = await Promise.all([api("/api/rounds/me"), loadSite(true)]);
  const items = rounds.items || [];
  const third = rounds.third_cycle || { qualifying_cycles: 0, required_cycles: 3, eligible: false, cycles: [] };

  const cards = items
    .map((r) => {
      const circles = [1, 2, 3, 4, 5]
        .map((n, i) => (i ? "<s></s>" : "") + `<div class="${n <= r.eligible_rounds ? "k" : n === r.eligible_rounds + 1 && r.status === "in_progress" ? "u" : ""}" aria-label="Round ${n}${n <= r.eligible_rounds ? " counted" : ""}">${n}</div>`)
        .join("");
      const alloc = r.allocation;
      const historyRows = (r.history || [])
        .slice()
        .reverse()
        .map((h) => [esc(h.cycle_name || "—"), bd(h.result === "won" ? "Won" : "Not won"), h.counted ? "Yes" : "No", dt(h.recorded_at)]);
      return `<div class="card" style="margin-bottom:14px">
        <div class="sp"><div><small>Package</small><h3 style="margin:2px 0">${esc(r.package_name || "Package")}</h3></div>${bd(r.status_label)}</div>
        <div class="rd" role="img" aria-label="${r.eligible_rounds} of 5 eligible rounds counted">${circles}</div>
        <p><b>${r.eligible_rounds} of 5</b> eligible rounds counted &middot; <b>${r.remaining_rounds}</b> remaining</p>
        <div class="bar"><i style="width:${Math.min(100, r.eligible_rounds * 20)}%"></i></div>
        ${
          alloc
            ? `<div class="card nt" style="margin-top:10px"><div class="sp"><b>Five-round benefit</b>${bd(alloc.status_label)}</div>
                <dl class="kv"><dt>Partner firm</dt><dd>${esc(alloc.account_provider || "To be assigned")}</dd><dt>Account type</dt><dd>${esc(alloc.account_type || "—")}</dd><dt>Account size</dt><dd>${esc(alloc.account_size || "—")}</dd><dt>Delivery status</dt><dd>${esc(alloc.delivery_status || "—")}</dd>${alloc.admin_note ? `<dt>Admin note</dt><dd>${esc(alloc.admin_note)}</dd>` : ""}</dl>
                <p class="m" style="margin:0">Our team verifies eligibility, approves the benefit, assigns your funded account with a partner firm, and confirms delivery.</p></div>`
            : ""
        }
        <h3 style="margin-top:14px">Round history</h3>
        ${Tb(["Cycle", "Result", "Counted", "Recorded"], historyRows, "No completed rounds yet.")}
      </div>`;
    })
    .join("");

  return `
    ${pageHead("Five-Round Progress", "Eligible unsuccessful rounds accumulate toward the five-round confirmation benefit.")}
    <div class="grid2" style="margin-bottom:14px">
      <div class="card">
        <h3 style="margin-top:0">How the five-round benefit works</h3>
        <ul class="m">
          <li>Only confirmed entries in completed cycles count.</li>
          <li>Unsuccessful rounds add one eligible round.</li>
          <li>Winning ends the sequence immediately.</li>
          <li>After five eligible unsuccessful rounds you become eligible for the confirmation benefit.</li>
          <li>Progress is never reset automatically and your full history is always kept.</li>
        </ul>
      </div>
      <div class="card">
        <div class="sp"><h3 style="margin:0">Third-cycle loyalty</h3>${bd(third.eligible ? "Eligible" : "Not eligible")}</div>
        <p class="m">${third.eligible ? "You unlocked entry to the Third-Cycle Loyalty Giveaway." : "Complete three qualifying cycles to unlock the Third-Cycle Loyalty Giveaway."}</p>
        <div class="bar"><i style="width:${Math.min(100, Math.round((third.qualifying_cycles / third.required_cycles) * 100))}%"></i></div>
        <p><b>${third.qualifying_cycles}</b> of ${third.required_cycles} qualifying cycles</p>
        <div class="pill-list">${(third.cycles || []).map((c) => `<span class="chip">${esc(c.cycle_name || "Cycle")} &middot; ${esc(c.package_name || "")}</span>`).join("") || `<span class="m">No qualifying cycles yet.</span>`}</div>
        <div class="ch"><a class="btn o s" href="#client-giveaways">View giveaways</a></div>
      </div>
    </div>
    ${cards || `<div class="card"><p class="m">Your five-round tracker starts after your first approved payment. Show interest and confirm a package to begin.</p><a class="btn" href="#client-packages">Explore Packages</a></div>`}`;
}

/* ------------------------------------------------------------------ giveaways */

async function clientGiveaways() {
  const res = await api("/api/giveaways");
  const items = res.items || [];
  const open = items.filter((g) => g.status === "active" || g.status === "upcoming");
  const past = items.filter((g) => g.status === "closed" || g.status === "published");

  const openCards = open
    .map((g) => {
      const part = g.participation;
      const elig = g.eligibility || { eligible: false, reason: "" };
      let action = "";
      if (part) {
        action = `<div class="sp"><div>${bd(part.status === "winner" ? "Winner" : part.status)} <span class="m">Entered ${dt(part.joined_at)}</span></div>${part.is_winner ? `<span class="b ok">You won: ${esc(part.prize_allocated || g.prize_details || "Prize")}</span>` : ""}</div>`;
      } else if (g.status === "upcoming") {
        action = `<button class="btn o" disabled>Opens ${dt(g.starts_at)}</button>`;
      } else if (!elig.eligible) {
        action = `<button class="btn o" disabled>Not eligible yet</button>`;
      } else {
        action = `<button class="btn" onclick="enterGiveaway('${g.id}', this)">Enter Giveaway</button>`;
      }
      return `<article class="card${part && part.is_winner ? " winner" : ""}">
        <div class="sp"><div><small>${g.type === "third_cycle_loyalty" ? "Loyalty Giveaway" : "Community Giveaway"}</small><h3 style="margin:4px 0">${esc(g.name)}</h3></div>${bd(g.status)}</div>
        <p class="m">${esc(g.description || "")}</p>
        <dl class="kv">
          <dt>Prize</dt><dd>${esc(g.prize_details || "To be announced")}</dd>
          <dt>Ends</dt><dd>${dtt(g.ends_at)} (${relative(g.ends_at)})</dd>
          <dt>Participants</dt><dd>${g.participants_count}</dd>
          <dt>Eligibility</dt><dd>${bd(elig.eligible ? "Eligible" : "Not eligible")} <span class="m">${esc(elig.reason || "")}</span></dd>
        </dl>
        ${g.type === "third_cycle_loyalty" ? `<div class="bar sm"><i style="width:${Math.min(100, Math.round((elig.qualifying_cycles / Math.max(1, elig.required_cycles || 3)) * 100))}%"></i></div><p class="m">${elig.qualifying_cycles || 0} / ${elig.required_cycles || 3} qualifying cycles completed</p>` : ""}
        ${action}
      </article>`;
    })
    .join("");

  const pastRows = past.map((g) => [
    `<b>${esc(g.name)}</b>`,
    g.type === "third_cycle_loyalty" ? "Loyalty" : "Community",
    bd(g.status),
    g.winners && g.winners.length ? g.winners.map((w) => `${esc(w.name)}${w.prize ? ` — ${esc(w.prize)}` : ""}`).join("<br>") : `<span class="m">No winners announced</span>`,
    g.participation ? bd(g.participation.is_winner ? "Won" : g.participation.status) : `<span class="m">Not entered</span>`,
    dt(g.published_at || g.ends_at),
  ]);

  return `
    ${pageHead("Giveaways", "Community giveaways and the third-cycle loyalty giveaway.")}
    <p class="m">Giveaway winners are selected manually by our team. Eligibility is verified by FundX administrators before winners are announced.</p>
    <div class="g3" style="margin-top:12px">${openCards || `<div class="empty">No giveaways are open right now. Check back soon.</div>`}</div>
    <div class="sec-sm">
      <h2>Previous giveaways</h2>
      ${Tb(["Giveaway", "Type", "Status", "Winners", "Your entry", "Date"], pastRows, "No completed giveaways yet.")}
    </div>`;
}

async function enterGiveaway(id, btn) {
  await busy(btn, async () => {
    try {
      const res = await api(`/api/giveaways/${id}/participate`, { method: "POST" });
      T(res.message || "Giveaway entry confirmed.");
      await route();
    } catch (err) {
      T(err.message, "e");
      if (err.status === 409 || err.status === 403) route();
    }
  });
}

/* ------------------------------------------------------------------ notifications */

async function clientNotifications() {
  const res = await api("/api/notifications/me");
  const items = res.items || [];
  const unread = res.unread || 0;
  return `
    ${pageHead("Notifications", unread ? `${unread} unread notification${unread > 1 ? "s" : ""}` : "You're all caught up.", unread ? `<button class="btn o" onclick="markAllRead(this)">Mark all as read</button>` : "")}
    ${
      items.length
        ? items
            .map(
              (n) => `<div class="card nt${n.status === "unread" ? " winner" : ""}" style="margin-bottom:10px">
          <div class="sp"><b>${esc(n.title)}</b><span class="m">${dtt(n.created_at)} ${n.status === "unread" ? bd("Unread") : ""}</span></div>
          <p class="m" style="margin:6px 0 0">${esc(n.body)}</p>
          ${n.status === "unread" ? `<button class="btn o s" style="margin-top:8px" onclick="markRead('${n.id}', this)">Mark as read</button>` : ""}
        </div>`,
            )
            .join("")
        : `<div class="empty">No notifications yet.</div>`
    }`;
}

async function markRead(id, btn) {
  await busy(btn, async () => {
    try {
      await api(`/api/notifications/${id}/read`, { method: "POST" });
      await route();
    } catch (err) {
      T(err.message, "e");
    }
  });
}

async function markAllRead(btn) {
  await busy(btn, async () => {
    try {
      await api("/api/notifications/read-all", { method: "POST" });
      T("All notifications marked as read.");
      await route();
    } catch (err) {
      T(err.message, "e");
    }
  });
}

/* ------------------------------------------------------------------ support */

async function clientSupport() {
  const site = await loadSite(true);
  const s = site.settings || {};
  const discord = s.discord_url || "https://discord.gg/TEY3AAfa";
  return `
    ${pageHead("Support", "We usually reply within 24 hours.")}
    <div class="g3" style="margin-bottom:14px">
      <a class="card" href="${esc(discord)}" target="_blank" rel="noopener"><h3>Discord ticket</h3><p class="m">Open a ticket in our official Discord server.</p></a>
      <a class="card" href="mailto:${esc(s.support_email || "support.fundxnetwork@gmail.com")}"><h3>Email support</h3><p class="m">${esc(s.support_email || "support.fundxnetwork@gmail.com")}</p></a>
      <a class="card" href="#faqs"><h3>FAQs</h3><p class="m">Quick answers to common questions.</p></a>
    </div>
    <form class="card" id="contactForm" onsubmit="submitContact(event)" novalidate>
      <h3 style="margin-top:0">Send us a message</h3>
      <label for="cName">Full name</label><input id="cName" name="full_name" value="${esc(ME.full_name || "")}" required><em data-f="full_name"></em>
      <label for="cEmail">Email</label><input id="cEmail" name="email" type="email" value="${esc(ME.email || "")}" required><em data-f="email"></em>
      <label for="cSubject">Subject</label><input id="cSubject" name="subject" required><em data-f="subject"></em>
      <label for="cMessage">Message</label><textarea id="cMessage" name="message" rows="5" required></textarea><em data-f="message"></em>
      <button class="btn" type="submit">Send message</button>
      <div class="ms" role="alert"></div>
    </form>`;
}

/* ------------------------------------------------------------------ profile */

async function clientProfile() {
  const d = await dash(true);
  const p = d.profile;
  return `
    ${pageHead("Profile", "Manage your account details.")}
    <div class="grid2">
      <form class="card" id="profileForm" onsubmit="submitProfile(event)" novalidate>
        <h3 style="margin-top:0">Personal information</h3>
        <label for="pfName">Full name</label><input id="pfName" name="full_name" value="${esc(p.full_name)}" required><em data-f="full_name"></em>
        <label for="pfEmail">Email</label><input id="pfEmail" type="email" value="${esc(p.email)}" disabled>
        <p class="m" style="margin-top:2px">Email cannot be changed. Contact support if you need help.</p>
        <label for="pfDiscord">Discord username</label><input id="pfDiscord" name="discord_username" value="${esc(p.discord_username || "")}" placeholder="username"><em data-f="discord_username"></em>
        <button class="btn" type="submit" style="margin-top:8px">Save changes</button>
        <div class="ms" role="alert"></div>
      </form>
      <div class="card">
        <h3 style="margin-top:0">Account overview</h3>
        <dl class="kv">
          <dt>Member since</dt><dd>${dt(p.created_at)}</dd>
          <dt>Email status</dt><dd>${bd(p.is_verified ? "Verified" : "Unverified")}</dd>
          <dt>Account status</dt><dd>${bd(p.status)}</dd>
          <dt>Role</dt><dd>${esc(cap(p.role))}</dd>
          <dt>Last login</dt><dd>${dtt(p.last_login_at)}</dd>
        </dl>
        <div class="ch"><a class="btn o" href="#client-settings">Security settings</a><a class="btn o" href="#client-support">Need help?</a></div>
      </div>
    </div>`;
}

async function submitProfile(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  await busy(btn, async () => {
    try {
      const res = await api("/api/profile", {
        method: "PATCH",
        body: { full_name: form.full_name.value.trim(), discord_username: form.discord_username.value.trim() },
      });
      ME = res.user;
      clientDashCache = null;
      formMsg(form, res.message || "Profile updated.", "s");
      T("Profile updated.");
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}

/* ------------------------------------------------------------------ settings */

let AUTO_START_2FA = false;
let _lastRecoveryCodes = [];

async function clientSettings() {
  const [d, tfaStatus, sessions, activity] = await Promise.all([
    dash(true),
    api("/api/auth/2fa/status", { area: "client" }).catch(() => ({ enabled: false, recovery_codes_remaining: 0 })),
    api("/api/auth/sessions", { area: "client" }).catch(() => ({ items: [] })),
    api("/api/auth/login-activity", { area: "client" }).catch(() => ({ items: [] })),
  ]);
  const p = d.profile;
  const tfaEnabled = !!tfaStatus.enabled;
  const remaining = tfaStatus.recovery_codes_remaining || 0;
  const sessionRows = (sessions.items || []).map((s) => [
    `<div><b>${esc(s.device)}</b>${s.current ? ` ${bd("This device")}` : ""}<div class="m" style="font-size:12px">${esc(s.ip || "Unknown IP")}</div></div>`,
    `${dt(s.created_at)}<div class="m" style="font-size:12px">Last active ${relative(s.last_active_at)}</div>`,
    dt(s.expires_at),
    `<button class="btn o s" type="button" onclick="revokeSession('${esc(s.id)}', ${s.current ? "true" : "false"}, this)">${s.current ? "Sign out" : "Revoke"}</button>`,
  ]);
  const activityRows = (activity.items || []).slice(0, 12).map((a) => [
    bd(a.success === false ? "Failed" : a.event === "logout" ? "Signed out" : "Success"),
    esc(cap(a.method || "password")),
    esc(a.device),
    esc(a.ip || "—"),
    dtt(a.created_at),
  ]);
  return `
    ${pageHead("Settings", "Password, two-factor authentication, devices and account security.")}
    <div class="grid2">
      <form class="card" id="pwForm" onsubmit="submitChangePassword(event)" novalidate>
        <h3 style="margin-top:0">Change password</h3>
        <label for="cpCur">Current password</label>
        <div class="pw"><input id="cpCur" name="current_password" type="password" autocomplete="current-password" required><button type="button" class="eye" onclick="togglePw('cpCur',this)">Show</button></div>
        <em data-f="current_password"></em>
        ${pwStrengthField("cpNew", "new_password", "New password", "new-password")}
        <p class="m" style="margin-top:0">At least 10 characters with letters and numbers.</p>
        <label for="cpNew2">Confirm new password</label>
        <div class="pw"><input id="cpNew2" name="confirm_password" type="password" autocomplete="new-password" required><button type="button" class="eye" onclick="togglePw('cpNew2',this)">Show</button></div>
        <em data-f="confirm_password"></em>
        <button class="btn" type="submit" style="margin-top:8px">Update password</button>
        <div class="ms" role="alert"></div>
      </form>
      <div class="card">
        <h3 style="margin-top:0">Account security</h3>
        <dl class="kv">
          <dt>Email</dt><dd>${esc(p.email)}</dd>
          <dt>Verification</dt><dd>${bd(p.is_verified ? "Verified" : "Unverified")}</dd>
          <dt>Account status</dt><dd>${bd(p.status)}</dd>
          <dt>Two-factor auth</dt><dd>${bd(tfaEnabled ? "Enabled" : "Disabled")}</dd>
          <dt>Last login</dt><dd>${dtt(p.last_login_at)}</dd>
        </dl>
        <p class="m">Changing your password signs out all other sessions on every device.</p>
        <div class="ch"><button class="btn o" type="button" onclick="signOut('client')">Sign out</button><a class="btn o" href="#client-support">Contact support</a></div>
      </div>
    </div>
    <div class="card" id="tfaCard" style="margin-top:16px">
      <div class="sp">
        <div>
          <h3 style="margin:0 0 4px">Two-factor authentication (2FA)</h3>
          <p class="m" style="margin:0">${tfaEnabled ? "Signing in requires a 6-digit code from your authenticator app or one of your recovery codes." : "Add a 6-digit code from Google Authenticator, Microsoft Authenticator or another compatible app when you sign in."}</p>
        </div>
        ${bd(tfaEnabled ? "Enabled" : "Disabled")}
      </div>
      <dl class="kv" style="margin-top:10px">
        <dt>Status</dt><dd>${tfaEnabled ? `Enabled${tfaStatus.enabled_at ? ` since ${dt(tfaStatus.enabled_at)}` : ""}` : "Not enabled"}</dd>
        <dt>Recovery codes</dt><dd>${tfaEnabled ? `${remaining} unused code${remaining === 1 ? "" : "s"} remaining` : "Generated when you enable 2FA"}</dd>
      </dl>
      <div class="ch">
        ${
          tfaEnabled
            ? `<button class="btn o" type="button" onclick="openRecoveryRegenerate()">Regenerate recovery codes</button><button class="btn o" type="button" onclick="openDisableTwoFactor()">Disable two-factor authentication</button>`
            : `<button class="btn" type="button" id="enable2faBtn" onclick="startTwoFactorSetup()">Enable two-factor authentication</button>`
        }
      </div>
    </div>
    <div class="grid2" style="margin-top:16px">
      <div class="card">
        <div class="sp"><h3 style="margin:0">Devices &amp; sessions</h3><button class="btn o s" type="button" onclick="signOutEverywhere(this)">Sign out of all devices</button></div>
        <p class="m">Browsers currently signed in to your Client Area account.</p>
        ${Tb(["Device", "Signed in", "Expires", "Action"], sessionRows, "No active sessions found.")}
      </div>
      <div class="card">
        <h3 style="margin-top:0">Login activity</h3>
        <p class="m">Recent sign-in attempts and session events for this account.</p>
        ${Tb(["Result", "Method", "Device", "IP", "When"], activityRows, "No login activity recorded yet.")}
      </div>
    </div>`;
}

function startTwoFactorSetup() {
  if (parseHash().path !== "client-settings") {
    AUTO_START_2FA = true;
    return go("client-settings");
  }
  busy($("#enable2faBtn"), async () => {
    try {
      const s = await api("/api/auth/2fa/setup", { method: "POST", area: "client", body: { area: "client" } });
      M(`<h3 style="margin-top:0">Set up two-factor authentication</h3>
        <p class="m">1. Scan this QR code with Google Authenticator, Microsoft Authenticator, Authy or another compatible authenticator app.</p>
        <div class="qr-wrap"><img class="qr" src="${esc(s.qr)}" alt="QR code to add FundX Network to your authenticator app" width="220" height="220"></div>
        <p class="m">2. Can&apos;t scan it? Enter this setup key manually:</p>
        <div class="sp"><code class="ad" id="tfaManualKey">${esc(s.secret)}</code><button class="btn o s" type="button" onclick="copyText(document.getElementById('tfaManualKey').textContent)">Copy key</button></div>
        <form id="tfaEnableForm" onsubmit="submitEnableTwoFactor(event)" novalidate style="margin-top:12px">
          <label for="tfaEnableCode">3. Enter the 6-digit code from the app</label>
          <input id="tfaEnableCode" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="9" placeholder="123456" required>
          <em data-f="code"></em>
          <button class="btn" type="submit" style="width:100%;margin-top:8px">Verify and enable 2FA</button>
          <div class="ms" role="alert"></div>
        </form>`);
    } catch (err) {
      T(err.message, "e");
      if (err.code === "TWO_FACTOR_ALREADY_ENABLED") route();
    }
  });
}

async function submitEnableTwoFactor(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const code = form.code.value.trim();
  if (!code) {
    form.querySelector('em[data-f="code"]').textContent = "Enter the 6-digit code from your app";
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/2fa/enable", { method: "POST", area: "client", body: { code, area: "client" } });
      if (ME) {
        ME.two_factor_enabled = true;
        ME.two_factor_prompt = false;
        ME.recovery_codes_remaining = res.recovery_codes_remaining;
      }
      showRecoveryCodes(
        res.recovery_codes,
        "Two-factor authentication is enabled",
        "Save these backup recovery codes somewhere safe. Each code can be used once to sign in if you lose access to your authenticator app.",
      );
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}

function showRecoveryCodes(codes, title, intro) {
  _lastRecoveryCodes = Array.isArray(codes) ? codes : [];
  M(`<h3 style="margin-top:0">${esc(title)}</h3>
    <p class="m">${esc(intro)}</p>
    <div class="rcodes" role="list" aria-label="Recovery codes">${_lastRecoveryCodes.map((c) => `<code role="listitem">${esc(c)}</code>`).join("")}</div>
    <div class="ch">
      <button class="btn o s" type="button" onclick="copyText(_lastRecoveryCodes.join('\\n'))">Copy codes</button>
      <button class="btn o s" type="button" onclick="downloadRecoveryCodes()">Download .txt</button>
    </div>
    <button class="btn" type="button" style="width:100%;margin-top:8px" onclick="_lastRecoveryCodes=[];X();route()">I have saved my recovery codes</button>`);
}

function downloadRecoveryCodes() {
  const body = `FundX Network two-factor recovery codes\\nGenerated for ${(ME && ME.email) || "your account"}\\nEach code can be used once.\\n\\n${_lastRecoveryCodes.join("\\n")}\\n`;
  const blob = new Blob([body], { type: "text/plain" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "fundx-recovery-codes.txt";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function openDisableTwoFactor() {
  M(`<h3 style="margin-top:0">Disable two-factor authentication</h3>
    <p class="m">Confirm your password and a current authenticator code (or a recovery code) to turn off 2FA.</p>
    <form id="tfaDisableForm" onsubmit="submitDisableTwoFactor(event)" novalidate>
      <label for="disPw">Current password</label>
      <div class="pw"><input id="disPw" name="password" type="password" autocomplete="current-password" required><button type="button" class="eye" onclick="togglePw('disPw',this)">Show</button></div>
      <em data-f="password"></em>
      <label for="disCode">Authenticator or recovery code</label>
      <input id="disCode" name="code" inputmode="text" autocomplete="one-time-code" required>
      <em data-f="code"></em>
      <button class="btn" type="submit" style="width:100%;margin-top:8px">Disable 2FA</button>
      <div class="ms" role="alert"></div>
    </form>`);
}

async function submitDisableTwoFactor(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/2fa/disable", {
        method: "POST",
        area: "client",
        body: { password: form.password.value, code: form.code.value.trim(), area: "client" },
      });
      if (ME) {
        ME.two_factor_enabled = false;
        ME.two_factor_prompt = false;
        ME.recovery_codes_remaining = 0;
      }
      X();
      T(res.message || "Two-factor authentication disabled.");
      route();
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}

function openRecoveryRegenerate() {
  M(`<h3 style="margin-top:0">Regenerate recovery codes</h3>
    <p class="m">Confirm your password and a current authenticator code. Your previous recovery codes will stop working immediately.</p>
    <form id="tfaRegenForm" onsubmit="submitRegenerateRecovery(event)" novalidate>
      <label for="regPw">Current password</label>
      <div class="pw"><input id="regPw" name="password" type="password" autocomplete="current-password" required><button type="button" class="eye" onclick="togglePw('regPw',this)">Show</button></div>
      <em data-f="password"></em>
      <label for="regCode">Authenticator code</label>
      <input id="regCode" name="code" inputmode="numeric" autocomplete="one-time-code" required>
      <em data-f="code"></em>
      <button class="btn" type="submit" style="width:100%;margin-top:8px">Generate new recovery codes</button>
      <div class="ms" role="alert"></div>
    </form>`);
}

async function submitRegenerateRecovery(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/2fa/recovery-codes/regenerate", {
        method: "POST",
        area: "client",
        body: { password: form.password.value, code: form.code.value.trim(), area: "client" },
      });
      if (ME) ME.recovery_codes_remaining = res.recovery_codes_remaining;
      showRecoveryCodes(res.recovery_codes, "New recovery codes", "Your previous recovery codes no longer work. Save these new codes somewhere safe.");
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}

async function revokeSession(id, isCurrent, btn) {
  const question = isCurrent ? "Sign out of this device now?" : "Sign out that device?";
  if (!window.confirm(question)) return;
  await busy(btn, async () => {
    try {
      const res = await api(`/api/auth/sessions/${encodeURIComponent(id)}`, { method: "DELETE", area: "client" });
      T(res.message || "Session signed out.");
      if (isCurrent || res.current) {
        resetSessionState("client");
        return go("login");
      }
      route();
    } catch (err) {
      T(err.message, "e");
    }
  });
}

async function signOutEverywhere(btn) {
  if (!window.confirm("Sign out of all devices, including this one?")) return;
  await busy(btn, async () => {
    try {
      await api("/api/auth/logout-all?area=client", { method: "POST", area: "client" });
      resetSessionState("client");
      clientDashCache = null;
      T("Signed out of all devices.");
      go("login");
    } catch (err) {
      T(err.message, "e");
    }
  });
}

async function dismissTwoFactorPrompt(btn) {
  await busy(btn, async () => {
    try {
      await api("/api/auth/2fa/prompt-dismiss", { method: "POST", area: "client", body: { area: "client" } });
      if (ME) ME.two_factor_prompt = false;
      route();
    } catch (err) {
      T(err.message, "e");
    }
  });
}

async function submitChangePassword(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  if (form.new_password.value !== form.confirm_password.value) {
    form.querySelector('em[data-f="confirm_password"]').textContent = "Passwords do not match";
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/profile/change-password", {
        method: "POST",
        body: {
          current_password: form.current_password.value,
          new_password: form.new_password.value,
          confirm_password: form.confirm_password.value,
        },
      });
      form.reset();
      formMsg(form, res.message || "Password updated successfully.", "s");
      T("Password updated.");
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}
