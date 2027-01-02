const ADMIN_ONLY_PAGES = ["admin-accounts"];

const AD = [
  ["admin-dashboard", "Dashboard"],
  ["admin-users", "Users"],
  ["admin-accounts", "Admin Accounts"],
  ["admin-package-interests", "Package Interests"],
  ["admin-packages", "Packages"],
  ["admin-purchases", "Purchases"],
  ["admin-payment-verification", "Payment Verification"],
  ["admin-participation", "Participation"],
  ["admin-cycles", "Cycles"],
  ["admin-winners", "Winners"],
  ["admin-giveaways", "Giveaways"],
  ["admin-five-round-benefit", "Loyalty & Allocations"],
  ["admin-partner-firms", "Partner Firms"],
  ["admin-account-types", "Account Types"],
  ["admin-reviews", "Reviews & Messages"],
  ["admin-faqs", "FAQs"],
  ["admin-notifications", "Notifications"],
  ["admin-discord", "Discord"],
  ["admin-payment-methods", "Payment Methods"],
  ["admin-website-content", "Website Content"],
  ["admin-settings", "Settings"],
  ["admin-activity-logs", "Activity Logs"],
];

const AS = {
  users: { page: 1, search: "", status: "", package_id: "", q: "" },
  interests: { page: 1, package_id: "", status: "" },
  payments: { page: 1, status: "" },
  purchases: { page: 1, search: "", q: "" },
  participants: { page: 1, cycle_id: "", status: "", package_id: "" },
  logs: { page: 1 },
  loyalty: { level: "all" },
  content: {},
  giveaways: [],
  cycles: [],
  loyaltyData: null,
  packages: [],
};

function adminShell(active, content) {
  const items = AD.filter(([id]) => !ADMIN_ONLY_PAGES.includes(id) || isOwner());
  const links = items.map(([id, label]) => `<a href="#${id}" class="${id === active ? "on" : ""}" ${id === active ? 'aria-current="page"' : ""}>${label}</a>`).join("");
  return `<div class="lay">
    <aside class="sb a" aria-label="Admin navigation">
      <a href="#home" aria-label="FundX Network home"><img class="logo" src="${LOGO}" alt="FundX Network" style="height:36px;margin-bottom:6px"></a>
      <div class="m" style="font-size:12px;margin:0 0 8px 4px">Admin Panel &middot; ${isOwner() ? "Owner" : "Administrator"}</div>
      ${links}
      <div style="margin-top:14px;border-top:1px solid var(--ln);padding-top:10px">
        <a href="#home">Back to website</a>
        <button class="link" style="padding:8px 10px;font-size:14px" onclick="signOut('admin')">Sign out of Admin</button>
      </div>
    </aside>
    <main class="mn">${content}</main>
  </div>`;
}

const AD_PAGES = {
  "admin-dashboard": adminDashboard,
  "admin-users": adminUsers,
  "admin-accounts": adminAccounts,
  "admin-package-interests": adminPackageInterests,
  "admin-packages": adminPackages,
  "admin-purchases": adminPurchases,
  "admin-payment-verification": adminPaymentVerification,
  "admin-participation": adminParticipation,
  "admin-cycles": adminCycles,
  "admin-winners": adminWinners,
  "admin-giveaways": adminGiveaways,
  "admin-five-round-benefit": adminLoyalty,
  "admin-partner-firms": () => adminContentPage("partner_firms"),
  "admin-account-types": () => adminContentPage("account_types"),
  "admin-reviews": adminReviews,
  "admin-faqs": () => adminContentPage("faqs"),
  "admin-notifications": adminNotifications,
  "admin-discord": adminDiscord,
  "admin-payment-methods": () => adminContentPage("payment_methods"),
  "admin-website-content": adminWebsiteContent,
  "admin-settings": adminSettings,
  "admin-activity-logs": adminActivityLogs,
};

let LAST_ADMIN_ROUTE = null;

function sessionErrorView(err, title = "We couldn't open the Admin Panel", area = "admin") {
  const message = (err && err.message) || "We couldn't verify your session right now.";
  return `<div class="aw"><div class="card au">
    <h3 style="margin-bottom:6px">${esc(title)}</h3>
    <p class="m" role="alert">${esc(message)}</p>
    <p class="m">You have not been signed out. This is usually a temporary connection or server problem.</p>
    <div class="ch"><button class="btn" onclick="retrySessionCheck()">Try again</button><button class="btn o" onclick="signOut('${area}')">Sign out</button></div>
  </div></div>`;
}

async function retrySessionCheck() {
  render(loadingView("Checking your session…"));
  await loadMe();
  await route();
}

async function renderAdmin(route) {
  setTitle("Admin Panel");
  if (!ADMIN_ME) {
    if (!ADMIN_ME_ERROR && !ME_CHECKED) await loadMe();
    if (ADMIN_ME_ERROR) {
      render(sessionErrorView(ADMIN_ME_ERROR, "We couldn't open the Admin Panel", "admin"));
      return;
    }
  }
  if (!ADMIN_ME) {
    AUTH_NOTICE = AUTH_NOTICE || "Please sign in to open the Admin Panel.";
    T(AUTH_NOTICE, "e");
    return go(`admin-login?next=${encodeURIComponent(route)}`);
  }
  if (!isOwner()) {
    AUTH_NOTICE = "Only the FundX Network owner account can access the Admin Panel.";
    T(AUTH_NOTICE, "e");
    return go(`admin-login?next=${encodeURIComponent(route)}`);
  }
  if (ADMIN_ONLY_PAGES.includes(route) && !isOwner()) {
    T("Only the FundX Network owner can manage administrator accounts.", "e");
    return go("admin-dashboard");
  }
  const previousRoute = LAST_ADMIN_ROUTE;
  LAST_ADMIN_ROUTE = route;
  if (route === "admin-payment-verification" && previousRoute !== route) {
    AS.payments = { page: 1, status: "" };
  }
  render(adminShell(route, loadingView("Loading admin panel…")));
  const fn = AD_PAGES[route] || adminDashboard;
  try {
    const html = await fn();
    if (parseHash().path !== route) return;
    render(adminShell(route, html));
  } catch (err) {
    if (parseHash().path !== route) return;
    if (err.sessionExpired || err.status === 401) {
      ADMIN_ME = null;
      ME_CHECKED = true;
      AUTH_NOTICE = err.message || "Your session has expired. Please sign in again.";
      T(AUTH_NOTICE, "e");
      return go(`admin-login?next=${encodeURIComponent(route)}`);
    }
    if (err.status === 403) {
      await loadMe();
      if (!isOwner()) {
        AUTH_NOTICE = err.message || "Only the FundX Network owner account can access the Admin Panel.";
        T(AUTH_NOTICE, "e");
        return go(`admin-login?next=${encodeURIComponent(route)}`);
      }
      T(err.message || "You don't have permission to do that.", "e");
      if (route !== "admin-dashboard") return go("admin-dashboard");
    }
    render(
      adminShell(
        route,
        `${pageHead("Something went wrong", "")}<div class="ms e" role="alert">${esc(err.message || "Could not load this page.")}</div>
        <p class="m">Your session is still active. This looks like a temporary server problem.</p>
        <div class="ch"><button class="btn o" onclick="route()">Try again</button></div>`,
      ),
    );
  }
}

/* ------------------------------------------------------------------ dashboard */

async function adminDashboard() {
  const d = await api("/api/admin/overview");
  const u = d.users;
  const l = d.loyalty;
  const p = d.payments;
  return `
    ${pageHead("Admin Overview", "Platform health, pending items and recent activity.", `<div class="row"><button class="btn o" onclick="SITE=null;route()">Refresh</button><a class="btn" href="#admin-payment-verification">Review payments${p.pending + p.under_review ? ` (${p.pending + p.under_review})` : ""}</a></div>`)}
    <div class="g3">
      <div class="card stat"><b>${u.total}</b><small>Total users &middot; ${u.verified} verified &middot; ${u.new_7d} new in 7 days</small></div>
      <div class="card stat"><b>${u.active}</b><small>Active users &middot; ${u.suspended} suspended</small></div>
      <div class="card stat"><b>${d.interests.total_active}</b><small>Active package interests</small></div>
      <div class="card stat"><b>${p.pending + p.under_review}</b><small>Payments awaiting verification</small></div>
      <div class="card stat"><b>${money(p.approved_volume)}</b><small>Approved volume (${p.approved} payments)</small></div>
      <div class="card stat"><b>${d.cycles.active}</b><small>Active cycles &middot; ${d.cycles.completed} completed</small></div>
      <div class="card stat"><b>${d.participants.confirmed}</b><small>Confirmed participants</small></div>
      <div class="card stat"><b>${l.eligible + l.under_admin_review + l.approved}</b><small>5-round eligible / pending allocation &middot; ${l.account_assigned} assigned</small></div>
      <div class="card stat"><b>${l.third_cycle_eligible}</b><small>Third-cycle eligible members</small></div>
    </div>
    <div class="sec-sm">
      <h2>Package interest thresholds</h2>
      <div class="g3">${(d.interests.by_package || [])
        .map((s) => {
          const pct = Math.min(100, Math.round((s.interest_count / Math.max(1, s.min_required)) * 100));
          return `<div class="card"><div class="sp"><div><small>${esc(s.package.name)} &middot; ${esc((s.cycle && s.cycle.name) || "No cycle")}</small><h3 style="margin:2px 0">${s.interest_count}/${s.min_required} interested</h3></div>${bd(stageLabel(s))}</div><div class="bar"><i style="width:${pct}%"></i></div><p class="m">${s.confirmed_count} confirmed &middot; ${s.remaining} remaining</p><a class="btn o s" href="#admin-package-interests">Manage</a></div>`;
        })
        .join("")}</div>
    </div>
    <div class="sec-sm">
      <div class="sp"><h2>Payments awaiting verification</h2><a class="btn o s" href="#admin-payment-verification">Open queue</a></div>
      ${Tb(
        ["Reference", "User", "Package", "Amount", "Submitted", "Status", "Action"],
        (d.pending_payments || []).map((pay) => [esc(pay.reference), `${esc(pay.user_name)}<div class="m" style="font-size:12px">${esc(pay.user_email)}</div>`, esc(pay.package_name), money(pay.amount), dt(pay.created_at), bd(pay.status), `<button class="btn s" onclick="openPaymentModal('${pay.id}')">Review</button>`]),
        "No payments awaiting verification.",
      )}
    </div>
    <div class="grid2 sec-sm">
      <div class="card">
        <h3 style="margin-top:0">Recent users</h3>
        ${Tb(
          ["Name", "Email", "Verified", "Joined"],
          (d.recent_users || []).map((x) => [`<b>${esc(x.full_name)}</b>`, esc(x.email), bd(x.is_verified ? "Yes" : "No"), dt(x.created_at)]),
          "No users yet.",
        )}
        <a class="btn o s" href="#admin-users">All users</a>
      </div>
      <div class="card">
        <h3 style="margin-top:0">Recent admin activity</h3>
        ${Tb(
          ["Admin", "Action", "Details", "When"],
          (d.recent_activity || []).map((a) => [esc(a.admin_name), `<code>${esc(a.action)}</code>`, esc(a.details), dtt(a.created_at)]),
          "No admin activity yet.",
        )}
        <a class="btn o s" href="#admin-activity-logs">All activity</a>
      </div>
    </div>`;
}

/* ------------------------------------------------------------------ users */

function adminUsersPage(p) {
  AS.users.page = p;
  route();
}

function setUserFilter(key, val) {
  AS.users[key] = val;
  if (key !== "page") AS.users.page = 1;
  route();
}

function applyUserSearch(ev) {
  ev.preventDefault();
  AS.users.search = ev.target.search.value.trim();
  AS.users.page = 1;
  route();
}

async function adminUsers() {
  const s = AS.users;
  const params = new URLSearchParams({ page: s.page, limit: 20 });
  if (s.search) params.set("search", s.search);
  if (s.status) params.set("status", s.status);
  if (s.package_id) params.set("package_id", s.package_id);
  const d = await api("/api/admin/users?" + params.toString());
  const pkgs = (await api("/api/admin/packages")).items || [];
  const rows = d.items.map((u) => [
    `<b>${esc(u.full_name)}</b>${u.discord_username ? `<div class="m" style="font-size:12px">@${esc(u.discord_username)}</div>` : ""}`,
    esc(u.email),
    bd(u.is_verified ? "Yes" : "No"),
    bd(u.status),
    u.packages.length ? u.packages.map((p) => `<span class="chip">${esc(p)}</span>`).join("") : `<span class="m">—</span>`,
    u.paid_entries,
    `${u.eligible_rounds} / 5`,
    u.giveaway_entries,
    dt(u.created_at),
    `<div class="tbl-actions"><button class="btn o s" onclick="openUserModal('${u.id}')">View</button><button class="btn o s" onclick="setUserStatus('${u.id}','${u.status === "active" ? "suspended" : "active"}')">${u.status === "active" ? "Suspend" : "Activate"}</button></div>`,
  ]);
  return `
    ${pageHead("Users", `${d.total} registered member${d.total === 1 ? "" : "s"}`)}
    <form class="row" onsubmit="applyUserSearch(event)" style="margin-bottom:10px">
      <input name="search" type="search" value="${esc(s.search)}" placeholder="Search name, email or Discord…" style="max-width:300px" aria-label="Search users">
      <button class="btn" type="submit">Search</button>
      <select style="max-width:170px" aria-label="Filter by status" onchange="setUserFilter('status', this.value)">
        <option value="" ${s.status === "" ? "selected" : ""}>All statuses</option>
        <option value="active" ${s.status === "active" ? "selected" : ""}>Active</option>
        <option value="suspended" ${s.status === "suspended" ? "selected" : ""}>Suspended</option>
      </select>
      <select style="max-width:180px" aria-label="Filter by package" onchange="setUserFilter('package_id', this.value)">
        <option value="">All packages</option>
        ${pkgs.map((x) => `<option value="${x.package.id}" ${s.package_id === x.package.id ? "selected" : ""}>${esc(x.package.name)}</option>`).join("")}
      </select>
    </form>
    ${Tb(["User", "Email", "Verified", "Status", "Packages", "Paid entries", "Eligible rounds", "Giveaways", "Joined", "Actions"], rows, "No users match these filters.")}
    ${pgBar(d.page, d.pages, "adminUsersPage")}`;
}

async function openUserModal(id) {
  try {
    const d = await api(`/api/admin/users/${id}`);
    const u = d.user;
    const html = `
      <div class="sp"><h3 style="margin:0">${esc(u.full_name)}</h3><button class="btn o s" onclick="X()">Close</button></div>
      <p class="m">${esc(u.email)} ${u.discord_username ? `&middot; @${esc(u.discord_username)}` : ""}</p>
      <div class="sp">${bd(u.is_verified ? "Verified" : "Unverified")} ${bd(u.status)} <span class="m">Joined ${dt(u.created_at)} &middot; Last login ${dtt(u.last_login_at)}</span></div>
      <div class="ch">
        <button class="btn o s" onclick="setUserStatus('${u.id}','${u.status === "active" ? "suspended" : "active"}')">${u.status === "active" ? "Suspend account" : "Activate account"}</button>
      </div>
      <h4>Third-cycle loyalty</h4>
      <p class="m">${d.third_cycle.qualifying_cycles} / 3 qualifying cycles ${bd(d.third_cycle.eligible ? "Eligible" : "Not eligible")}</p>
      <h4>Interests</h4>
      ${Tb(["Package", "Cycle", "Status", "Date"], d.interests.map((i) => [esc(i.package_name), esc(i.cycle_name), bd(i.status), dt(i.created_at)]), "No interests.")}
      <h4>Payments</h4>
      ${Tb(["Reference", "Package", "Amount", "Status", "Proof"], d.payments.map((p) => [esc(p.reference), esc(p.package_name), money(p.amount), bd(p.status), p.proof && p.proof.url ? `<a href="${p.proof.url}" target="_blank" rel="noopener">View</a>` : "—"]), "No payments.")}
      <h4>Participation</h4>
      ${Tb(["Package", "Cycle", "Status", "Result", "Confirmed"], d.participations.map((p) => [esc(p.package_name), esc(p.cycle_name), bd(p.status), bd(p.result), dt(p.confirmed_at)]), "No confirmed entries.")}
      <h4>Five-round progress</h4>
      ${Tb(["Package", "Eligible rounds", "Status", "Allocation"], d.rounds.map((r) => [esc(r.package_name), `${r.eligible_rounds} / 5`, bd(r.status_label), r.allocation ? bd(r.allocation.status_label) : "—"]), "No round progress yet.")}
      <h4>Giveaways</h4>
      ${Tb(["Giveaway", "Status", "Winner", "Prize", "Joined"], d.giveaways.map((g) => [esc(g.giveaway_name), bd(g.status), g.is_winner ? bd("Winner") : "—", esc(g.prize_allocated || "—"), dt(g.joined_at)]), "No giveaway entries.")}`;
    M(html, "xl");
  } catch (err) {
    T(err.message, "e");
  }
}

async function setUserStatus(id, status) {
  if (!confirm(`Are you sure you want to ${status === "suspended" ? "suspend" : "activate"} this account?`)) return;
  try {
    await api(`/api/admin/users/${id}`, { method: "PATCH", body: { status } });
    T(`User ${status}.`);
    X();
    await route();
  } catch (err) {
    T(err.message, "e");
  }
}

/* ------------------------------------------------------------------ package interests */

function adminInterestsPage(p) {
  AS.interests.page = p;
  route();
}

function setInterestFilter(key, val) {
  AS.interests[key] = val;
  AS.interests.page = 1;
  route();
}

async function adminPackageInterests() {
  const s = AS.interests;
  const params = new URLSearchParams({ page: s.page, limit: 25 });
  if (s.package_id) params.set("package_id", s.package_id);
  if (s.status) params.set("status", s.status);
  const d = await api("/api/admin/interests?" + params.toString());
  const counts = d.counts || [];
  const exportUrl = `/api/admin/interests/export${s.package_id ? `?package_id=${encodeURIComponent(s.package_id)}` : ""}`;
  const cards = counts
    .map((c) => {
      const pct = Math.min(100, Math.round((c.interest_count / Math.max(1, c.min_required)) * 100));
      const open = c.payment_collection_open;
      return `<div class="card">
        <div class="sp"><div><small>${esc(c.package.name)} &middot; ${esc((c.cycle && c.cycle.name) || "No cycle")}</small><h3 style="margin:2px 0">${c.interest_count}/${c.min_required} interested</h3></div>${bd(c.threshold_reached ? "Threshold reached" : "Below threshold")} ${bd(open ? "Payment Collection Open" : "Payment Collection Closed")}</div>
        <div class="bar"><i style="width:${pct}%"></i></div>
        <p class="m">${c.remaining} remaining &middot; ${c.confirmed_count} confirmed &middot; ${c.cycle ? `Ends ${dt(c.cycle.ends_at)}` : "No active cycle"}</p>
        <div class="ch">
          ${c.cycle ? `<button class="btn ${open ? "o" : ""} s" onclick="toggleCollection('${c.cycle.id}', ${!open})">${open ? "Close Payment Collection" : "Open Payment Collection"}</button>` : ""}
          <button class="btn o s" onclick="setInterestFilter('package_id','${c.package.id}')">Filter list</button>
        </div>
      </div>`;
    })
    .join("");

  return `
    ${pageHead("Package Interests", "Live interest per package and cycle. Open payment collection when the minimum threshold is reached.", `<div class="row"><a class="btn o" href="${exportUrl}" target="_blank" rel="noopener">Export CSV</a><a class="btn" href="#admin-cycles">Manage cycles</a></div>`)}
    <div class="g3" style="margin-bottom:14px">${cards}</div>
    <div class="row" style="margin-bottom:10px">
      <select style="max-width:200px" aria-label="Filter by package" onchange="setInterestFilter('package_id', this.value)">
        <option value="">All packages</option>
        ${counts.map((c) => `<option value="${c.package.id}" ${s.package_id === c.package.id ? "selected" : ""}>${esc(c.package.name)}</option>`).join("")}
      </select>
      <select style="max-width:200px" aria-label="Filter by status" onchange="setInterestFilter('status', this.value)">
        <option value="" ${s.status === "" ? "selected" : ""}>All interest statuses</option>
        <option value="interested" ${s.status === "interested" ? "selected" : ""}>Interested</option>
        <option value="converted" ${s.status === "converted" ? "selected" : ""}>Converted (confirmed)</option>
      </select>
      <span class="m">${d.total} record${d.total === 1 ? "" : "s"}</span>
    </div>
    ${Tb(
      ["User", "Email", "Package", "Cycle", "Interest", "Payment", "Entry", "Date"],
      d.items.map((i) => [
        `<b>${esc(i.user_name)}</b>`,
        esc(i.user_email),
        esc(i.package_name),
        esc(i.cycle_name),
        bd(i.status === "converted" ? "Confirmed" : i.status),
        bd(i.payment_status === "none" ? "No payment" : i.payment_status),
        i.confirmed ? bd("Confirmed") : `<span class="m">Not confirmed</span>`,
        dt(i.created_at),
      ]),
      "No interest submissions match these filters.",
    )}
    ${pgBar(d.page, d.pages, "adminInterestsPage")}`;
}

async function toggleCollection(cycleId, open) {
  if (!confirm(open ? "Open payment collection for this cycle? Interested members will be notified." : "Close payment collection for this cycle?")) return;
  try {
    const res = await api(`/api/admin/cycles/${cycleId}/payment-collection`, { method: "POST", body: { open } });
    T(res.message || "Updated.");
    await route();
  } catch (err) {
    T(err.message, "e");
  }
}

/* ------------------------------------------------------------------ packages */

async function adminPackages() {
  const d = await api("/api/admin/packages");
  AS.packages = d.items || [];
  const cards = AS.packages
    .map(
      (x) => `<div class="card">
        <div class="sp"><div><small>${esc(x.package.slug)}</small><h3 style="margin:2px 0">${esc(x.package.name)} — ${money(x.package.price)}</h3></div>${bd(x.package.status)}</div>
        <p class="m">${esc(x.package.description || "")}</p>
        <dl class="kv">
          <dt>Opportunity</dt><dd>${money(x.package.opportunity_value)}</dd>
          <dt>Min participants</dt><dd>${x.min_required}</dd>
          <dt>Winners / cycle</dt><dd>${x.package.winners_per_cycle}</dd>
          <dt>Current cycle</dt><dd>${x.cycle ? `${esc(x.cycle.name)} (${cap(x.cycle.status)})` : "None"}</dd>
          <dt>Interested</dt><dd>${x.interest_count}/${x.min_required}</dd>
        </dl>
        <button class="btn o s" onclick="openPackageModal('${x.package.id}')">Edit package</button>
      </div>`,
    )
    .join("");
  return `
    ${pageHead("Packages", "Package prices, opportunity values, thresholds and winner counts.", `<a class="btn o" href="#packages" target="_blank" rel="noopener">View public page</a>`)}
    <div class="g3">${cards}</div>
    <p class="m" style="margin-top:12px">Changes to minimum participants and winners per cycle also apply to the current active and upcoming cycles. Completed cycles are never modified.</p>`;
}

function openPackageModal(id) {
  const x = AS.packages.find((p) => p.package.id === id);
  if (!x) return T("Reload the page and try again.", "e");
  const p = x.package;
  M(
    `<div class="sp"><h3 style="margin:0">Edit ${esc(p.name)} package</h3><button class="btn o s" onclick="X()">Close</button></div>
    <form id="pkgForm" onsubmit="savePackage(event, '${id}')" novalidate>
      <label for="pkName">Name</label><input id="pkName" name="name" value="${esc(p.name)}" required><em data-f="name"></em>
      <label for="pkPrice">Entry price (USD)</label><input id="pkPrice" name="price" type="number" min="1" max="100000" value="${p.price}" required><em data-f="price"></em>
      <label for="pkOpp">Opportunity value (USD)</label><input id="pkOpp" name="opportunity_value" type="number" min="0" value="${p.opportunity_value}" required><em data-f="opportunity_value"></em>
      <label for="pkLabel">Opportunity label</label><input id="pkLabel" name="opportunity_label" value="${esc(p.opportunity_label)}" required><em data-f="opportunity_label"></em>
      <label for="pkMin">Minimum participants</label><input id="pkMin" name="min_participants" type="number" min="1" value="${p.min_participants}" required><em data-f="min_participants"></em>
      <label for="pkWinners">Winners per cycle</label><input id="pkWinners" name="winners_per_cycle" type="number" min="1" max="10" value="${p.winners_per_cycle}" required><em data-f="winners_per_cycle"></em>
      <label for="pkDesc">Description</label><textarea id="pkDesc" name="description" rows="2">${esc(p.description || "")}</textarea><em data-f="description"></em>
      <label for="pkStatus">Status</label><select id="pkStatus" name="status"><option value="active" ${p.status === "active" ? "selected" : ""}>Active</option><option value="inactive" ${p.status !== "active" ? "selected" : ""}>Inactive</option></select>
      <div class="ch" style="margin-top:10px"><button class="btn" type="submit">Save package</button><button class="btn o" type="button" onclick="X()">Cancel</button></div>
      <div class="ms" role="alert"></div>
    </form>`,
    "wide",
  );
}

async function savePackage(ev, id) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const body = {
    name: form.name.value.trim(),
    price: Number(form.price.value),
    opportunity_value: Number(form.opportunity_value.value),
    opportunity_label: form.opportunity_label.value.trim(),
    min_participants: Number(form.min_participants.value),
    winners_per_cycle: Number(form.winners_per_cycle.value),
    description: form.description.value.trim(),
    status: form.status.value,
  };
  await busy(btn, async () => {
    try {
      const res = await api(`/api/admin/packages/${id}`, { method: "PATCH", body });
      SITE = null;
      T(res.message || "Package updated.");
      X();
      await route();
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}

/* ------------------------------------------------------------------ payments (shared helpers) */

function paymentRows(items, actionLabel = "Review") {
  return items.map((p) => [
    `<b>${esc(p.reference)}</b>`,
    `${esc(p.user_name)}<div class="m" style="font-size:12px">${esc(p.user_email)}</div>`,
    `${esc(p.package_name)}<div class="m" style="font-size:12px">${esc(p.cycle_name)}</div>`,
    money(p.amount),
    esc(p.method),
    dt(p.created_at),
    `${bd(p.status)}${p.admin_note ? `<div class="m" style="font-size:12px;margin-top:4px">${esc(p.admin_note)}</div>` : ""}`,
    `<button class="btn s" onclick="openPaymentModal('${p.id}')">${actionLabel}</button>`,
  ]);
}

async function openPaymentModal(id) {
  try {
    const d = await api(`/api/admin/payments/${id}`);
    const p = d.payment;
    const proof = p.proof && p.proof.url ? (String(p.proof.content_type || "").startsWith("image/") ? `<a href="${p.proof.url}" target="_blank" rel="noopener"><img class="proof" src="${p.proof.url}" alt="Payment proof for ${esc(p.reference)}"></a>` : `<a class="btn o" href="${p.proof.url}" target="_blank" rel="noopener">Open payment proof (${esc(p.proof.content_type || "file")})</a>`) : `<div class="empty">No proof uploaded.</div>`;
    const canReview = p.status === "pending" || p.status === "under_review";
    const html = `
      <div class="sp"><h3 style="margin:0">Payment ${esc(p.reference)}</h3><button class="btn o s" onclick="X()">Close</button></div>
      <div class="sp">${bd(p.status)} <span class="m">Submitted ${dtt(p.created_at)}</span></div>
      <dl class="kv">
        <dt>User</dt><dd>${esc(p.user_name)} &middot; ${esc(p.user_email)} ${(d.payment.user_detail && d.payment.user_detail.is_verified) ? bd("Verified") : bd("Unverified")}</dd>
        <dt>Package / cycle</dt><dd>${esc(p.package_name)} &middot; ${esc(p.cycle_name)}</dd>
        <dt>Amount</dt><dd><b>${money(p.amount)}</b> ${esc(p.currency || "USD")}</dd>
        <dt>Method</dt><dd>${esc(p.method)}</dd>
        <dt>Transaction ID</dt><dd><code>${esc(p.transaction_id)}</code></dd>
        <dt>User note</dt><dd>${esc(p.note || "—")}</dd>
        ${p.reviewed_by ? `<dt>Reviewed by</dt><dd>${esc(p.reviewed_by)} &middot; ${dtt(p.reviewed_at)}</dd>` : ""}
        ${p.admin_note ? `<dt>Admin note</dt><dd>${esc(p.admin_note)}</dd>` : ""}
      </dl>
      <h4>Payment proof</h4>
      ${proof}
      ${
        canReview
          ? `<label for="revNote" style="margin-top:12px">Admin note (shown to the user, required context for rejections)</label>
             <textarea id="revNote" rows="2" maxlength="500" placeholder="e.g. Transaction verified on chain / Transaction ID not found">${esc(p.admin_note || "")}</textarea>
             <div class="ch">
               ${p.status === "pending" ? `<button class="btn o" onclick="reviewPayment('${p.id}','under_review')">Mark Under Review</button>` : ""}
               <button class="btn" onclick="reviewPayment('${p.id}','approved')">Approve Payment</button>
               <button class="btn o" onclick="reviewPayment('${p.id}','rejected')">Reject Payment</button>
             </div>`
          : `<p class="m">This payment is finalized (${esc(cap(p.status))}).</p>`
      }
      <div class="ms" role="alert"></div>`;
    M(html, "wide");
  } catch (err) {
    T(err.message, "e");
  }
}

async function reviewPayment(id, status) {
  const noteEl = $("#revNote");
  const note = noteEl ? noteEl.value.trim() : "";
  if (status === "rejected" && !confirm("Reject this payment? The user will be notified and can submit a new payment.")) return;
  if (status === "approved" && !confirm("Approve this payment and confirm the user's entry?")) return;
  try {
    const res = await api(`/api/admin/payments/${id}`, { method: "PATCH", body: { status, admin_note: note } });
    T(res.message || "Payment updated.");
    X();
    await route();
  } catch (err) {
    const box = $("#md .ms");
    if (box) {
      box.className = "ms e";
      box.textContent = err.message;
    } else {
      T(err.message, "e");
    }
  }
}

/* ------------------------------------------------------------------ purchases (all payments) */

function adminPaymentsPage(p) {
  AS.payments.page = p;
  route();
}

function setPaymentFilter(status) {
  AS.payments.status = status;
  AS.payments.page = 1;
  route();
}

async function adminPurchases() {
  const s = AS.purchases;
  const params = new URLSearchParams({ page: s.page, limit: 25 });
  if (s.search) params.set("search", s.search);
  const d = await api("/api/admin/payments?" + params.toString());
  return `
    ${pageHead("Purchases & Payments", `${d.total} payment record${d.total === 1 ? "" : "s"}`)}
    <form class="row" onsubmit="applyPurchaseSearch(event)" style="margin-bottom:10px">
      <input name="search" type="search" value="${esc(s.search)}" placeholder="Search reference, user, email or transaction ID…" style="max-width:360px" aria-label="Search payments">
      <button class="btn" type="submit">Search</button>
    </form>
    ${Tb(["Reference", "User", "Package", "Amount", "Method", "Submitted", "Status", ""], paymentRows(d.items, "View"), "No payments found.")}
    ${pgBar(d.page, d.pages, "adminPaymentsPage")}`;
}

function applyPurchaseSearch(ev) {
  ev.preventDefault();
  AS.purchases.search = ev.target.search.value.trim();
  AS.purchases.page = 1;
  route();
}

/* ------------------------------------------------------------------ payment verification */

async function adminPaymentVerification() {
  const s = AS.payments;
  const params = new URLSearchParams({ page: s.page, limit: 25 });
  if (s.status) params.set("status", s.status);
  const d = await api("/api/admin/payments?" + params.toString());
  const c = d.counts || {};
  const tabs = [
    ["", `All (${(c.pending || 0) + (c.under_review || 0) + (c.approved || 0) + (c.rejected || 0)})`],
    ["pending", `Pending (${c.pending || 0})`],
    ["under_review", `Under Review (${c.under_review || 0})`],
    ["approved", `Approved (${c.approved || 0})`],
    ["rejected", `Rejected (${c.rejected || 0})`],
  ];
  return `
    ${pageHead("Payment Verification", "Verify payment proofs manually. Submitting proof alone does not activate an entry — approving does.")}
    <div class="ch">${tabs.map(([v, label]) => `<button class="btn ${s.status === v ? "" : "o"} s" onclick="setPaymentFilter('${v}')">${label}</button>`).join("")}</div>
    <div class="card nt" style="padding:12px 14px;margin-bottom:10px"><span class="m">Pending: ${c.pending || 0} &middot; Under review: ${c.under_review || 0} &middot; Approved: ${c.approved || 0} &middot; Rejected: ${c.rejected || 0}</span></div>
    ${Tb(["Reference", "User", "Package", "Amount", "Method", "Submitted", "Status", "Action"], paymentRows(d.items, "Review"), "No payments match this filter.")}
    ${pgBar(d.page, d.pages, "adminPaymentsPage")}`;
}

/* ------------------------------------------------------------------ participation */

function adminParticipantsPage(p) {
  AS.participants.page = p;
  route();
}

function setParticipantFilter(key, val) {
  AS.participants[key] = val;
  AS.participants.page = 1;
  route();
}

async function adminParticipation() {
  const s = AS.participants;
  const params = new URLSearchParams({ page: s.page, limit: 25 });
  if (s.cycle_id) params.set("cycle_id", s.cycle_id);
  if (s.status) params.set("status", s.status);
  const [d, cyclesRes] = await Promise.all([api("/api/admin/participants?" + params.toString()), api("/api/admin/cycles")]);
  const cycles = cyclesRes.items || [];
  return `
    ${pageHead("Participation", "Confirmed and completed entries by cycle.")}
    <div class="row" style="margin-bottom:10px">
      <select style="max-width:280px" aria-label="Filter by cycle" onchange="setParticipantFilter('cycle_id', this.value)">
        <option value="">All cycles</option>
        ${cycles.map((c) => `<option value="${c.id}" ${s.cycle_id === c.id ? "selected" : ""}>${esc(c.package_name)} — ${esc(c.name)} (${cap(c.status)})</option>`).join("")}
      </select>
      <select style="max-width:180px" aria-label="Filter by status" onchange="setParticipantFilter('status', this.value)">
        <option value="" ${s.status === "" ? "selected" : ""}>All statuses</option>
        <option value="confirmed" ${s.status === "confirmed" ? "selected" : ""}>Confirmed</option>
        <option value="completed" ${s.status === "completed" ? "selected" : ""}>Completed</option>
      </select>
      <span class="m">${d.total} entr${d.total === 1 ? "y" : "ies"}</span>
    </div>
    ${Tb(
      ["User", "Email", "Package", "Cycle", "Payment ref", "Status", "Result", "Winner", "Confirmed"],
      d.items.map((p) => [`<b>${esc(p.user_name)}</b>`, esc(p.user_email), esc(p.package_name), esc(p.cycle_name), esc(p.payment_reference), bd(p.status), bd(p.result), p.is_winner ? bd("Won") : "—", dt(p.confirmed_at)]),
      "No participants match these filters.",
    )}
    ${pgBar(d.page, d.pages, "adminParticipantsPage")}`;
}

/* ------------------------------------------------------------------ cycles */

async function adminCycles() {
  const d = await api("/api/admin/cycles");
  AS.cycles = d.items || [];
  const pkgs = d.packages || [];
  return `
    ${pageHead("Giveaway Cycles", "Create cycles, open payment collection, select winners and finalize results.", `<button class="btn" onclick="openCycleForm()">New Cycle</button>`)}
    ${Tb(
      ["Package", "Cycle", "Start", "End", "Status", "Payment Collection", "Interested", "Confirmed", "Winners", "Actions"],
      AS.cycles.map((c) => [
        esc(c.package_name),
        `<b>${esc(c.name)}</b>`,
        dt(c.starts_at),
        dt(c.ends_at),
        bd(c.status),
        `${bd(c.payment_collection_open ? "Payment Collection Open" : "Payment Collection Closed")} ${c.status !== "completed" ? `<button class="btn o s" onclick="toggleCollection('${c.id}', ${!c.payment_collection_open})">${c.payment_collection_open ? "Close" : "Open"}</button>` : ""}`,
        c.interest_count,
        c.confirmed_count,
        c.winners_count,
        `<div class="tbl-actions">
          <button class="btn o s" onclick="openCycleModal('${c.id}')">View</button>
          ${c.status === "upcoming" ? `<button class="btn s" onclick="activateCycle('${c.id}', this)">Activate</button>` : ""}
          ${c.status === "active" ? `<button class="btn s" onclick="openCycleModal('${c.id}')">Winners &amp; Complete</button>` : ""}
          ${c.status === "completed" ? `<button class="btn s" onclick="startNextCycle('${c.id}', this)">Start Next Cycle</button>` : ""}
        </div>`,
      ]),
      "No cycles yet. Create a cycle for a package to begin.",
    )}
    <p class="m" style="margin-top:12px">Completed cycles are archived and can never be edited or deleted. Use "Start Next Cycle" to open the next cycle for the same package.</p>`;
}

function openCycleForm() {
  api("/api/admin/packages")
    .then((d) => {
      const pkgs = (d.items || []).map((x) => x.package);
      M(
        `<div class="sp"><h3 style="margin:0">Create a new cycle</h3><button class="btn o s" onclick="X()">Close</button></div>
        <form id="cycleForm" onsubmit="createCycle(event)" novalidate>
          <label for="cyPkg">Package</label>
          <select id="cyPkg" name="package_id" required>${pkgs.map((p, i) => `<option value="${p.id}" ${i === 0 ? "selected" : ""}>${esc(p.name)} — ${money(p.price)}</option>`).join("")}</select><em data-f="package_id"></em>
          <label for="cyName">Cycle name (optional)</label><input id="cyName" name="name" placeholder="Automatic: next cycle number"><em data-f="name"></em>
          <label for="cyStart">Start date &amp; time</label><input id="cyStart" name="starts_at" type="datetime-local" value="${toLocalInput(new Date().toISOString())}" required><em data-f="starts_at"></em>
          <label for="cyEnd">End date &amp; time</label><input id="cyEnd" name="ends_at" type="datetime-local" value="${localInputDefault(5)}" required><em data-f="ends_at"></em>
          <p class="m">Only one active cycle per package is allowed. Creating a cycle that starts now activates it immediately and notifies interested members.</p>
          <div class="ch"><button class="btn" type="submit">Create cycle</button><button class="btn o" type="button" onclick="X()">Cancel</button></div>
          <div class="ms" role="alert"></div>
        </form>`,
        "wide",
      );
    })
    .catch((err) => T(err.message, "e"));
}

async function createCycle(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  await busy(btn, async () => {
    try {
      const res = await api("/api/admin/cycles", {
        method: "POST",
        body: {
          package_id: form.package_id.value,
          name: form.name.value.trim() || undefined,
          starts_at: fromLocalInput(form.starts_at.value),
          ends_at: fromLocalInput(form.ends_at.value),
        },
      });
      T(res.message || "Cycle created.");
      X();
      await route();
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}

async function openCycleModal(id) {
  try {
    const d = await api(`/api/admin/cycles/${id}`);
    const c = d.cycle;
    const confirmed = (c.participants || []).filter((p) => p.status === "confirmed");
    const completed = c.status === "completed";
    const winnerChecks = confirmed
      .map(
        (p) => `<label style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid #0e2a5c"><input type="checkbox" class="winchk" value="${p.id}" ${p.is_winner ? "checked" : ""} style="width:auto"><span><b>${esc(p.user_name)}</b> <span class="m">${esc(p.user_email)}</span></span></label>`,
      )
      .join("");
    const html = `
      <div class="sp"><h3 style="margin:0">${esc(c.package_name)} — ${esc(c.name)}</h3><button class="btn o s" onclick="X()">Close</button></div>
      <div class="sp">${bd(c.status)} ${bd(c.payment_collection_open ? "Payment Collection Open" : "Payment Collection Closed")} <span class="m">${dt(c.starts_at)} &rarr; ${dt(c.ends_at)}</span></div>
      <div class="ch">
        ${c.status !== "completed" ? `<button class="btn o s" onclick="toggleCollection('${c.id}', ${!c.payment_collection_open})">${c.payment_collection_open ? "Close Payment Collection" : "Open Payment Collection"}</button>` : ""}
        ${c.status === "upcoming" ? `<button class="btn s" onclick="activateCycle('${c.id}', this)">Activate Cycle</button>` : ""}
        ${completed ? `<button class="btn s" onclick="startNextCycle('${c.id}', this)">Start Next Cycle</button>` : ""}
      </div>
      <dl class="kv">
        <dt>Interested</dt><dd>${c.interest_count} / ${c.min_participants} minimum</dd>
        <dt>Confirmed entries</dt><dd>${c.confirmed_count}</dd>
        <dt>Winners allowed</dt><dd>${c.winners_per_cycle} per package</dd>
        <dt>Created</dt><dd>${dtt(c.created_at)}</dd>
        ${c.completed_at ? `<dt>Completed</dt><dd>${dtt(c.completed_at)}${c.completed_by_name ? ` by ${esc(c.completed_by_name)}` : ""}</dd>` : ""}
        ${c.completion_notes ? `<dt>Notes</dt><dd>${esc(c.completion_notes)}</dd>` : ""}
      </dl>
      <h4>Confirmed participants (${confirmed.length})</h4>
      ${
        confirmed.length
          ? `<p class="m">Select up to ${c.winners_per_cycle} winner${c.winners_per_cycle > 1 ? "s" : ""} manually. Winners must be chosen before the cycle can be completed.</p>${winnerChecks}`
          : `<div class="empty">No confirmed participants in this cycle.</div>`
      }
      ${
        c.status === "active"
          ? `<div class="ch" style="margin-top:10px"><button class="btn o" onclick="saveCycleWinners('${c.id}')">Save Winners</button></div>
             <label for="cycleNotes" style="margin-top:10px">Completion notes (optional)</label>
             <textarea id="cycleNotes" rows="2" maxlength="500"></textarea>
             <div class="ch"><button class="btn" onclick="completeCycle('${c.id}', this)">Complete Cycle &amp; Finalize Results</button></div>
             <p class="m">Completing the cycle counts eligible rounds (non-winners +1), ends sequences for winners, tracks third-cycle loyalty and sends notification emails to all participants. This cannot be undone.</p>`
          : ""
      }
      <h4>Interested members (${(c.interests || []).length})</h4>
      ${Tb(["Name", "Email", "Status", "Payment", "Confirmed"], (c.interests || []).map((i) => [esc(i.user_name), esc(i.user_email), bd(i.status === "converted" ? "Confirmed" : i.status), bd(i.payment_status === "none" ? "No payment" : i.payment_status), i.confirmed ? bd("Confirmed") : "—"]), "No interested members.")}`;
    M(html, "xl");
  } catch (err) {
    T(err.message, "e");
  }
}

async function activateCycle(id, btn) {
  if (!confirm("Activate this cycle now? Interested members will be notified.")) return;
  await busy(btn, async () => {
    try {
      const res = await api(`/api/admin/cycles/${id}/activate`, { method: "POST" });
      T(res.message || "Cycle activated.");
      X();
      await route();
    } catch (err) {
      T(err.message, "e");
    }
  });
}

async function saveCycleWinners(id) {
  const ids = $$(".winchk:checked").map((c) => c.value);
  try {
    const res = await api(`/api/admin/cycles/${id}/winners`, { method: "POST", body: { participant_ids: ids } });
    T(ids.length ? `Saved ${ids.length} winner${ids.length > 1 ? "s" : ""}.` : "Winners cleared.");
    X();
    await route();
    openCycleModal(id);
  } catch (err) {
    T(err.message, "e");
  }
}

async function completeCycle(id, btn) {
  const notes = ($("#cycleNotes") && $("#cycleNotes").value.trim()) || "";
  if (!confirm("Complete this cycle? Eligible rounds and loyalty tracking will be updated and participants will be notified. This cannot be undone.")) return;
  await busy(btn, async () => {
    try {
      const res = await api(`/api/admin/cycles/${id}/complete`, { method: "POST", body: { notes } });
      const s = res.summary || {};
      X();
      await route();
      M(
        `<h3 style="margin-top:0">Cycle completed</h3>
        <p class="m">${esc(res.cycle.package_name)} — ${esc(res.cycle.name)}</p>
        <dl class="kv">
          <dt>Participants</dt><dd>${s.participants || 0}</dd>
          <dt>Winners</dt><dd>${(s.winners || []).map((w) => esc(w.user_name)).join(", ") || "None"}</dd>
          <dt>Newly 5-round eligible</dt><dd>${(s.newly_eligible || []).map((x) => `${esc(x.user_name)} (${esc(x.package_name)})`).join(", ") || "None"}</dd>
          <dt>Newly third-cycle eligible</dt><dd>${(s.third_cycle_newly_eligible || []).map((x) => esc(x.user_name)).join(", ") || "None"}</dd>
        </dl>
        <p class="m">Participants were notified. You can now start the next cycle for this package.</p>
        <button class="btn" onclick="X()">Close</button>`,
        "wide",
      );
    } catch (err) {
      const box = $("#md .ms");
      if (box) {
        box.className = "ms e";
        box.textContent = err.message;
      }
      T(err.message, "e");
    }
  });
}

async function startNextCycle(id, btn) {
  if (!confirm("Start the next cycle for this package? It will become active immediately and members will be notified.")) return;
  await busy(btn, async () => {
    try {
      const res = await api(`/api/admin/cycles/${id}/next`, { method: "POST" });
      T(res.message || "Next cycle started.");
      X();
      await route();
    } catch (err) {
      T(err.message, "e");
    }
  });
}

/* ------------------------------------------------------------------ winners */

async function adminWinners() {
  const d = await api("/api/admin/participants?status=completed&limit=200");
  const winners = (d.items || []).filter((p) => p.result === "won" || p.is_winner);
  return `
    ${pageHead("Winners", "Manually verified cycle winners. Winners are selected by the FundX team — never automatically.", `<a class="btn" href="#admin-cycles">Manage cycle winners</a>`)}
    ${Tb(
      ["Cycle", "Package", "Winner", "Email", "Reference", "Completed"],
      winners.map((w) => [esc(w.cycle_name), esc(w.package_name), `<b>${esc(w.user_name)}</b>`, esc(w.user_email), esc(w.payment_reference), dt(w.completed_at)]),
      "No cycle winners finalized yet. Select winners from an active cycle to finalize results.",
    )}`;
}

/* ------------------------------------------------------------------ giveaways */

function openGiveawayForm(id) {
  const g = id ? AS.giveaways.find((x) => x.id === id) : null;
  const editing = !!g;
  const starts = g ? g.starts_at : new Date().toISOString();
  const ends = g ? g.ends_at : new Date(Date.now() + 14 * 86400000).toISOString();
  const status = g ? g.status : "active";
  M(
    `<div class="sp"><h3 style="margin:0">${editing ? "Edit giveaway" : "New giveaway"}</h3><button class="btn o s" onclick="X()">Close</button></div>
    <form id="giveawayForm" onsubmit="saveGiveaway(event, ${editing ? `'${g.id}'` : "null"})" novalidate>
      <label for="gaName">Name</label><input id="gaName" name="name" value="${esc(g ? g.name : "")}" required><em data-f="name"></em>
      <label for="gaType">Type</label>
      <select id="gaType" name="type">
        <option value="general" ${(!g || g.type === "general") ? "selected" : ""}>General — all verified members</option>
        <option value="third_cycle_loyalty" ${g && g.type === "third_cycle_loyalty" ? "selected" : ""}>Third-cycle loyalty — eligible members only</option>
      </select><em data-f="type"></em>
      <label for="gaPrize">Prize details</label><input id="gaPrize" name="prize_details" value="${esc(g ? g.prize_details : "")}" placeholder="e.g. Sponsored funded account opportunity"><em data-f="prize_details"></em>
      <label for="gaDesc">Description</label><textarea id="gaDesc" name="description" rows="2">${esc(g ? g.description : "")}</textarea><em data-f="description"></em>
      <label for="gaStart">Starts</label><input id="gaStart" name="starts_at" type="datetime-local" value="${toLocalInput(starts)}"><em data-f="starts_at"></em>
      <label for="gaEnd">Ends</label><input id="gaEnd" name="ends_at" type="datetime-local" value="${toLocalInput(ends)}"><em data-f="ends_at"></em>
      <label for="gaCount">Number of winners</label><input id="gaCount" name="winners_count" type="number" min="1" max="50" value="${g ? g.winners_count : 3}"><em data-f="winners_count"></em>
      <label for="gaStatus">Status</label>
      <select id="gaStatus" name="status">
        <option value="draft" ${status === "draft" ? "selected" : ""}>Draft</option>
        <option value="upcoming" ${status === "upcoming" ? "selected" : ""}>Upcoming</option>
        <option value="active" ${status === "active" ? "selected" : ""}>Active</option>
        <option value="closed" ${status === "closed" ? "selected" : ""}>Closed (entry ended, before publishing)</option>
      </select>
      <div class="ch" style="margin-top:10px"><button class="btn" type="submit">${editing ? "Save changes" : "Create giveaway"}</button><button class="btn o" type="button" onclick="X()">Cancel</button></div>
      <div class="ms" role="alert"></div>
    </form>`,
    "wide",
  );
}

async function saveGiveaway(ev, id) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const body = {
    name: form.name.value.trim(),
    type: form.type.value,
    prize_details: form.prize_details.value.trim(),
    description: form.description.value.trim(),
    starts_at: fromLocalInput(form.starts_at.value),
    ends_at: fromLocalInput(form.ends_at.value),
    winners_count: Number(form.winners_count.value),
  };
  const status = form.status.value;
  await busy(btn, async () => {
    try {
      if (id) {
        body.status = status;
        const res = await api(`/api/admin/giveaways/${id}`, { method: "PATCH", body });
        T(res.message || "Giveaway updated.");
      } else {
        body.status = status === "closed" ? "draft" : status;
        const res = await api("/api/admin/giveaways", { method: "POST", body });
        T(res.message || "Giveaway created.");
      }
      X();
      await route();
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}

async function deleteGiveaway(id) {
  if (!confirm("Delete this giveaway? Giveaways with participants cannot be deleted.")) return;
  try {
    const res = await api(`/api/admin/giveaways/${id}`, { method: "DELETE" });
    T(res.message || "Giveaway deleted.");
    await route();
  } catch (err) {
    T(err.message, "e");
  }
}

async function adminGiveaways() {
  const d = await api("/api/admin/giveaways");
  AS.giveaways = d.items || [];
  return `
    ${pageHead("Giveaways", `${d.third_cycle_eligible_users} member${d.third_cycle_eligible_users === 1 ? "" : "s"} currently eligible for the third-cycle loyalty giveaway.`, `<button class="btn" onclick="openGiveawayForm()">New Giveaway</button>`)}
    ${Tb(
      ["Giveaway", "Type", "Status", "Starts", "Ends", "Winner slots", "Participants", "Winners", "Actions"],
      AS.giveaways.map((g) => [
        `<b>${esc(g.name)}</b><div class="m" style="font-size:12px">${esc(g.prize_details || "")}</div>`,
        g.type === "third_cycle_loyalty" ? "Third-cycle loyalty" : "General",
        bd(g.status),
        dt(g.starts_at),
        dt(g.ends_at),
        g.winners_count,
        g.participants_count,
        g.winners_count_selected,
        `<div class="tbl-actions"><button class="btn s" onclick="openGiveawayManage('${g.id}')">Manage</button><button class="btn o s" onclick="openGiveawayForm('${g.id}')">Edit</button><button class="btn o s" onclick="deleteGiveaway('${g.id}')">Delete</button></div>`,
      ]),
      "No giveaways yet. Create a giveaway to open entries.",
    )}
    <p class="m" style="margin-top:12px">Giveaway winners are selected manually and announced only after an admin publishes results. Published giveaways are kept as history and cannot be deleted.</p>`;
}

async function openGiveawayManage(id) {
  try {
    const d = await api(`/api/admin/giveaways/${id}`);
    const g = d.giveaway;
    const published = g.status === "published";
    const rows = (g.participants || [])
      .map(
        (p) => `<tr>
          <td><input type="checkbox" class="gawin" value="${p.id}" ${p.is_winner ? "checked" : ""} ${(!p.eligibility_verified || published) ? "disabled" : ""} style="width:auto" aria-label="Select ${esc(p.user_name)} as winner" ${p.is_winner ? "data-was-win='1'" : ""}></td>
          <td><b>${esc(p.user_name)}</b><div class="m" style="font-size:12px">${esc(p.user_email)}</div></td>
          <td>${p.qualifying_cycles}</td>
          <td>${p.eligibility_verified ? bd("Eligible") : bd("Not eligible")} ${published ? "" : `<button class="btn o s" onclick="updateGiveawayParticipant('${p.id}','${g.id}',{eligibility_verified:${!p.eligibility_verified}})">${p.eligibility_verified ? "Revoke" : "Verify"}</button>`}</td>
          <td>${bd(p.status)}</td>
          <td>${esc(p.prize_allocated || "—")}</td>
          <td>${p.admin_approved ? bd("Approved") : bd("Pending")} ${published ? "" : `<button class="btn o s" onclick="updateGiveawayParticipant('${p.id}','${g.id}',{admin_approved:${!p.admin_approved}})">${p.admin_approved ? "Unapprove" : "Approve prize"}</button>`}</td>
        </tr>`,
      )
      .join("");
    const html = `
      <div class="sp"><h3 style="margin:0">${esc(g.name)}</h3><button class="btn o s" onclick="X()">Close</button></div>
      <div class="sp">${bd(g.status)} <span class="m">${g.type === "third_cycle_loyalty" ? "Third-cycle loyalty giveaway" : "General giveaway"} &middot; ${dt(g.starts_at)} &rarr; ${dt(g.ends_at)}</span></div>
      <p class="m">${esc(g.description || "")}</p>
      <dl class="kv">
        <dt>Prize</dt><dd>${esc(g.prize_details || "—")}</dd>
        <dt>Winner slots</dt><dd>${g.winners_count}</dd>
        <dt>Participants</dt><dd>${g.participants_count}</dd>
        <dt>Selected winners</dt><dd>${g.winners_count_selected}</dd>
        ${published ? `<dt>Published</dt><dd>${dtt(g.published_at)}</dd>` : ""}
      </dl>
      ${
        published
          ? ""
          : `<label for="gaWinPrize">Prize for selected winners</label><input id="gaWinPrize" value="${esc(g.prize_details || "")}" placeholder="Prize allocated to winners">
             <div class="ch" style="margin-top:8px">
               <button class="btn o" onclick="saveGiveawayWinners('${g.id}')">Save Winners</button>
               <button class="btn" onclick="publishGiveaway('${g.id}', this)">Publish Results</button>
             </div>
             <p class="m">Select winners manually from verified participants, then publish to announce results and notify winners by email.</p>`
      }
      <h4>Participants (${(g.participants || []).length})</h4>
      ${
        rows
          ? `<div class="sc"><table><thead><tr><th>Winner</th><th>Member</th><th>Qualifying cycles</th><th>Eligibility</th><th>Status</th><th>Prize</th><th>Admin approval</th></tr></thead><tbody>${rows}</tbody></table></div>`
          : `<div class="empty">No entries yet.</div>`
      }`;
    M(html, "xl");
  } catch (err) {
    T(err.message, "e");
  }
}

async function updateGiveawayParticipant(pid, giveawayId, body) {
  try {
    await api(`/api/admin/giveaway-participants/${pid}`, { method: "PATCH", body });
    T("Participant updated.");
    X();
    await route();
    openGiveawayManage(giveawayId);
  } catch (err) {
    T(err.message, "e");
  }
}

async function saveGiveawayWinners(giveawayId) {
  const ids = $$(".gawin:checked").map((c) => c.value);
  const prizeEl = $("#gaWinPrize");
  const prize = prizeEl ? prizeEl.value.trim() : "";
  try {
    const res = await api(`/api/admin/giveaways/${giveawayId}/winners`, { method: "POST", body: { participant_ids: ids, prize_allocated: prize || undefined } });
    T(ids.length ? `Saved ${ids.length} winner${ids.length > 1 ? "s" : ""}.` : "Winners cleared.");
    X();
    await route();
    openGiveawayManage(giveawayId);
  } catch (err) {
    T(err.message, "e");
  }
}

async function publishGiveaway(giveawayId, btn) {
  if (!confirm("Publish results? Winners will be announced, notified by email and shown on the public results page.")) return;
  await busy(btn, async () => {
    try {
      const res = await api(`/api/admin/giveaways/${giveawayId}/publish`, { method: "POST" });
      T(res.message || "Results published.");
      X();
      await route();
    } catch (err) {
      T(err.message, "e");
    }
  });
}

/* ------------------------------------------------------------------ loyalty & allocations */

function setLoyaltyLevel(level) {
  AS.loyalty.level = level;
  route();
}

async function adminLoyalty() {
  const d = await api(`/api/admin/loyalty?level=${encodeURIComponent(AS.loyalty.level)}`);
  const site = await loadSite();
  AS.loyaltyData = d;
  const s = d.stats || {};
  const rounds = d.rounds || [];
  const allocations = d.allocations || [];
  const third = d.third_cycle || [];
  return `
    ${pageHead("Loyalty & Allocations", "Monitor five-round progress, manage funded account allocations and track third-cycle loyalty.")}
    <div class="g3">
      <div class="card stat"><b>${s.tracking || 0}</b><small>Members tracked</small></div>
      <div class="card stat"><b>${s.approaching || 0}</b><small>Approaching (3–4 rounds)</small></div>
      <div class="card stat"><b>${s.eligible_pending || 0}</b><small>Eligible / awaiting allocation</small></div>
      <div class="card stat"><b>${s.account_assigned || 0}</b><small>Accounts assigned</small></div>
      <div class="card stat"><b>${s.completed || 0}</b><small>Allocations completed</small></div>
      <div class="card stat"><b>${s.third_cycle_eligible || 0}</b><small>Third-cycle eligible</small></div>
    </div>
    <div class="sec-sm">
      <div class="sp"><h2>Five-round progress</h2>
        <div class="ch">
          <button class="btn ${AS.loyalty.level === "all" ? "" : "o"} s" onclick="setLoyaltyLevel('all')">All</button>
          <button class="btn ${AS.loyalty.level === "approaching" ? "" : "o"} s" onclick="setLoyaltyLevel('approaching')">Approaching</button>
          <button class="btn ${AS.loyalty.level === "eligible" ? "" : "o"} s" onclick="setLoyaltyLevel('eligible')">Reached 5 rounds</button>
        </div>
      </div>
      ${Tb(
        ["User", "Email", "Package", "Eligible rounds", "Remaining", "Status", "Updated", "History"],
        rounds.map((r) => [
          `<b>${esc(r.user_name)}</b>`,
          esc(r.user_email),
          esc(r.package_name),
          `${r.eligible_rounds} / 5`,
          r.remaining_rounds,
          bd(r.status_label),
          dt(r.updated_at),
          `<button class="btn o s" onclick="openRoundHistory('${r.id}')">View</button>`,
        ]),
        "No round progress yet.",
      )}
    </div>
    <div class="sec-sm">
      <h2>Eligibility &amp; account allocations</h2>
      <p class="m">Verify eligibility, approve the benefit, assign the partner firm, account type and size, and confirm delivery.</p>
      ${Tb(
        ["User", "Package", "Status", "Partner firm", "Account type", "Size", "Delivery", "Note", "Actions"],
        allocations.map((a) => {
          const acts = [];
          if (a.status === "eligible") acts.push(`<button class="btn s" onclick="allocationAction('${a.id}','verify')">Verify</button>`);
          if (a.status === "eligible" || a.status === "under_admin_review") acts.push(`<button class="btn s" onclick="allocationAction('${a.id}','approve')">Approve</button>`);
          if ((a.status === "approved" || a.status === "under_admin_review") && a.status !== "eligible") acts.push(`<button class="btn s" onclick="openAllocModal('${a.id}','assign')">Assign account</button>`);
          if (a.status === "account_assigned") {
            acts.push(`<button class="btn o s" onclick="openAllocModal('${a.id}','update')">Update delivery</button>`);
            acts.push(`<button class="btn s" onclick="openAllocModal('${a.id}','complete')">Mark complete</button>`);
          }
          return [
            `<b>${esc(a.user_name)}</b><div class="m" style="font-size:12px">${esc(a.user_email)}</div>`,
            esc(a.package_name),
            bd(a.status_label),
            esc(a.account_provider || "—"),
            esc(a.account_type || "—"),
            esc(a.account_size || "—"),
            esc(a.delivery_status || "—"),
            esc(a.admin_note || "—"),
            `<div class="tbl-actions">${acts.join("") || "—"}</div>`,
          ];
        }),
        "No members have reached five eligible rounds yet.",
      )}
    </div>
    <div class="sec-sm">
      <h2>Third-cycle loyalty tracking</h2>
      ${Tb(
        ["User", "Email", "Qualifying cycles", "Eligible", "Eligible since", "Cycles"],
        third.map((t) => [`<b>${esc(t.user_name)}</b>`, esc(t.user_email), `${t.qualifying_cycles} / 3`, bd(t.eligible ? "Eligible" : "Not eligible"), dt(t.eligible_at), (t.cycles || []).map((c) => `<span class="chip">${esc(c.cycle_name || "")} · ${esc(c.package_name || "")}</span>`).join("") || "—"]),
        "No members tracked for third-cycle loyalty yet.",
      )}
    </div>`;
}

function openRoundHistory(roundId) {
  const r = ((AS.loyaltyData && AS.loyaltyData.rounds) || []).find((x) => x.id === roundId);
  if (!r) return;
  M(
    `<div class="sp"><h3 style="margin:0">${esc(r.user_name)} — ${esc(r.package_name)}</h3><button class="btn o s" onclick="X()">Close</button></div>
    <p class="m">${esc(r.user_email)} &middot; ${bd(r.status_label)} &middot; ${r.eligible_rounds} / 5 eligible rounds</p>
    <div class="rd" aria-hidden="true">${[1, 2, 3, 4, 5].map((n, i) => (i ? "<s></s>" : "") + `<div class="${n <= r.eligible_rounds ? "k" : n === r.eligible_rounds + 1 && r.status === "in_progress" ? "u" : ""}">${n}</div>`).join("")}</div>
    ${Tb(["Cycle", "Result", "Counted", "Recorded"], (r.history || []).slice().reverse().map((h) => [esc(h.cycle_name || "—"), bd(h.result === "won" ? "Won" : "Not won"), h.counted ? "Yes" : "No", dtt(h.recorded_at)]), "No rounds recorded yet.")}
    <p class="m">Round progress is never reset automatically and keys are never overwritten; winning ends the sequence.</p>`,
    "wide",
  );
}

async function allocationAction(id, action) {
  const label = action === "verify" ? "move this record to admin review" : "approve this five-round eligibility";
  if (!confirm(`Are you sure you want to ${label}?`)) return;
  try {
    const res = await api(`/api/admin/allocations/${id}`, { method: "PATCH", body: { action } });
    T(res.message || "Updated.");
    await route();
  } catch (err) {
    T(err.message, "e");
  }
}

function openAllocModal(id, action) {
  const a = ((AS.loyaltyData && AS.loyaltyData.allocations) || []).find((x) => x.id === id);
  if (!a) return T("Reload the page and try again.", "e");
  const firms = ((SITE && SITE.firms) || []).map((f) => f.name);
  const types = ((SITE && SITE.accountTypes) || []).map((t) => t.name);
  const title = action === "assign" ? "Assign account allocation" : action === "complete" ? "Mark allocation complete" : "Update delivery status";
  M(
    `<div class="sp"><h3 style="margin:0">${title}</h3><button class="btn o s" onclick="X()">Close</button></div>
    <p class="m">${esc(a.user_name)} (${esc(a.user_email)}) &middot; ${esc(a.package_name)} &middot; ${bd(a.status_label)}</p>
    <form id="allocForm" onsubmit="submitAlloc(event, '${id}', '${action}')" novalidate>
      ${
        action === "assign"
          ? `<label for="alFirm">Partner firm</label><select id="alFirm" name="account_provider" required>${firms.map((f) => `<option value="${esc(f)}" ${a.account_provider === f ? "selected" : ""}>${esc(f)}</option>`).join("") || `<option value="Funded Trader Markets (FTM)">Funded Trader Markets (FTM)</option>`}</select><em data-f="account_provider"></em>
             <label for="alType">Account type</label><select id="alType" name="account_type">${types.map((t) => `<option value="${esc(t)}" ${a.account_type === t ? "selected" : ""}>${esc(t)}</option>`).join("") || `<option value="Instant Funding">Instant Funding</option>`}</select><em data-f="account_type"></em>
             <label for="alSize">Account size</label><input id="alSize" name="account_size" value="${esc(a.account_size || "")}" placeholder="e.g. $25,000" required><em data-f="account_size"></em>
             <label for="alDelivery">Delivery status</label><input id="alDelivery" name="delivery_status" value="${esc(a.delivery_status || "Pending delivery")}"><em data-f="delivery_status"></em>`
          : action === "complete"
            ? `<label for="alDelivery">Final delivery status</label><input id="alDelivery" name="delivery_status" value="${esc(a.delivery_status && a.delivery_status !== "Pending delivery" ? a.delivery_status : "Delivered")}"><em data-f="delivery_status"></em>`
            : `<label for="alDelivery">Delivery status</label><input id="alDelivery" name="delivery_status" value="${esc(a.delivery_status || "")}"><em data-f="delivery_status"></em>`
      }
      <label for="alNote">Admin note (shown to the user)</label><textarea id="alNote" name="admin_note" rows="2" maxlength="500">${esc(a.admin_note || "")}</textarea><em data-f="admin_note"></em>
      <div class="ch" style="margin-top:10px"><button class="btn" type="submit">Save</button><button class="btn o" type="button" onclick="X()">Cancel</button></div>
      <div class="ms" role="alert"></div>
    </form>`,
    "wide",
  );
}

async function submitAlloc(ev, id, action) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const body = { action };
  ["account_provider", "account_type", "account_size", "delivery_status", "admin_note"].forEach((k) => {
    if (form[k]) body[k] = form[k].value.trim();
  });
  await busy(btn, async () => {
    try {
      const res = await api(`/api/admin/allocations/${id}`, { method: "PATCH", body });
      T(res.message || "Allocation updated.");
      X();
      await route();
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}

/* ------------------------------------------------------------------ content management */

const CONTENT_CONF = {
  faqs: {
    title: "FAQs",
    sub: "Public FAQ entries shown on the website.",
    cols: ["Order", "Category", "Question", "Answer", "Status"],
    row: (f) => [f.order, esc(f.category || "General"), `<b>${esc(f.question)}</b>`, esc(f.answer), bd(f.status)],
    fields: (item) => `
      <label for="cfCat">Category</label><input id="cfCat" name="category" value="${esc(item ? item.category : "General")}">
      <label for="cfQ">Question</label><input id="cfQ" name="question" value="${esc(item ? item.question : "")}" required><em data-f="question"></em>
      <label for="cfA">Answer</label><textarea id="cfA" name="answer" rows="3" required>${esc(item ? item.answer : "")}</textarea><em data-f="answer"></em>
      <label for="cfOrder">Order</label><input id="cfOrder" name="order" type="number" value="${item ? item.order : 10}">
      <label for="cfStatus">Status</label><select id="cfStatus" name="status"><option value="published" ${!item || item.status === "published" ? "selected" : ""}>Published</option><option value="hidden" ${item && item.status === "hidden" ? "selected" : ""}>Hidden</option></select>`,
    collect: (form) => ({ category: form.category.value.trim(), question: form.question.value.trim(), answer: form.answer.value.trim(), order: Number(form.order.value || 0), status: form.status.value }),
  },
  partner_firms: {
    title: "Partner Firms",
    sub: "Prop firms winners may choose from.",
    cols: ["Name", "Discount code", "Sizes", "Account types", "Status"],
    row: (f) => [`<b>${esc(f.name)}</b>`, f.code ? `<code>${esc(f.code)}</code>` : "—", esc(f.sizes || "—"), (f.account_types || []).map((a) => `<span class="chip">${esc(a)}</span>`).join("") || "—", bd(f.status)],
    fields: (item) => `
      <label for="cfName">Firm name</label><input id="cfName" name="name" value="${esc(item ? item.name : "")}" required><em data-f="name"></em>
      <label for="cfCode">Affiliate / discount code</label><input id="cfCode" name="code" value="${esc(item ? item.code || "" : "")}" placeholder="e.g. FUNDX"><em data-f="code"></em>
      <label for="cfSite">Website link</label><input id="cfSite" name="website_url" value="${esc(item ? item.website_url || "" : "")}" placeholder="https://partnerfirm.com"><em data-f="website_url"></em>
      <label for="cfOffers">Available offers</label><textarea id="cfOffers" name="offers" rows="2" placeholder="e.g. 20% off any challenge with code FUNDX">${esc(item ? item.offers || "" : "")}</textarea><em data-f="offers"></em>
      <label for="cfLogo">Logo URL</label><input id="cfLogo" name="logo_url" value="${esc(item ? item.logo_url || "" : "")}" placeholder="https://partnerfirm.com/logo.png"><em data-f="logo_url"></em>
      <label for="cfSizes">Account sizes</label><input id="cfSizes" name="sizes" value="${esc(item ? item.sizes : "")}" placeholder="e.g. $10K – $100K">
      <label for="cfTypes">Account types (comma separated)</label><input id="cfTypes" name="account_types" value="${esc(item ? (item.account_types || []).join(", ") : "")}" placeholder="Instant Funding, 1-Step Challenge">
      <label for="cfStatus">Status</label><select id="cfStatus" name="status"><option value="enabled" ${!item || item.status === "enabled" ? "selected" : ""}>Enabled</option><option value="disabled" ${item && item.status === "disabled" ? "selected" : ""}>Disabled</option></select>`,
    collect: (form) => ({ name: form.name.value.trim(), code: form.code.value.trim(), website_url: form.website_url.value.trim(), offers: form.offers.value.trim(), logo_url: form.logo_url.value.trim(), sizes: form.sizes.value.trim(), account_types: form.account_types.value.split(",").map((x) => x.trim()).filter(Boolean), status: form.status.value }),
  },
  account_types: {
    title: "Account Types",
    sub: "Account type concepts shown on the website.",
    cols: ["Name", "Description", "Status"],
    row: (f) => [`<b>${esc(f.name)}</b>`, esc(f.description || "—"), bd(f.status)],
    fields: (item) => `
      <label for="cfName">Name</label><input id="cfName" name="name" value="${esc(item ? item.name : "")}" required><em data-f="name"></em>
      <label for="cfDesc">Description</label><textarea id="cfDesc" name="description" rows="2">${esc(item ? item.description : "")}</textarea>
      <label for="cfStatus">Status</label><select id="cfStatus" name="status"><option value="enabled" ${!item || item.status === "enabled" ? "selected" : ""}>Enabled</option><option value="disabled" ${item && item.status === "disabled" ? "selected" : ""}>Disabled</option></select>`,
    collect: (form) => ({ name: form.name.value.trim(), description: form.description.value.trim(), status: form.status.value }),
  },
  payment_methods: {
    title: "Payment Methods",
    sub: "Wallet addresses and instructions shown to members.",
    cols: ["Name", "Network", "Wallet address", "Instructions", "Status"],
    row: (f) => [`<b>${esc(f.name)}</b>`, esc(f.network || "—"), `<code style="font-size:12px">${esc(f.wallet_address || "—")}</code>`, esc(f.instructions || "—"), bd(f.status)],
    fields: (item) => `
      <label for="cfName">Method name</label><input id="cfName" name="name" value="${esc(item ? item.name : "")}" required><em data-f="name"></em>
      <label for="cfNet">Network</label><input id="cfNet" name="network" value="${esc(item ? item.network : "")}" placeholder="e.g. USDT ERC20">
      <label for="cfAddr">Wallet address</label><input id="cfAddr" name="wallet_address" value="${esc(item ? item.wallet_address : "")}">
      <label for="cfIns">Instructions</label><textarea id="cfIns" name="instructions" rows="3">${esc(item ? item.instructions : "")}</textarea>
      <label for="cfStatus">Status</label><select id="cfStatus" name="status"><option value="enabled" ${!item || item.status === "enabled" ? "selected" : ""}>Enabled</option><option value="disabled" ${item && item.status === "disabled" ? "selected" : ""}>Disabled</option></select>`,
    collect: (form) => ({ name: form.name.value.trim(), network: form.network.value.trim(), wallet_address: form.wallet_address.value.trim(), instructions: form.instructions.value.trim(), status: form.status.value }),
  },
};

let contentKindsLoaded = {};
let contentWriteBack = null;

async function adminContentPage(kind) {
  const conf = CONTENT_CONF[kind];
  const d = await api(`/api/admin/content/${kind}`);
  AS.content[kind] = d.items || [];
  return `
    ${pageHead(conf.title, conf.sub, `<button class="btn" onclick="openContentForm('${kind}')">Add new</button>`)}
    ${Tb(
      conf.cols.concat(["Actions"]),
      AS.content[kind].map((item) => conf.row(item).concat([`<div class="tbl-actions"><button class="btn o s" onclick="openContentForm('${kind}','${item.id}')">Edit</button><button class="btn o s" onclick="deleteContent('${kind}','${item.id}')">Delete</button></div>`])),
      `No ${conf.title.toLowerCase()} yet.`,
    )}`;
}

function openContentForm(kind, id) {
  const conf = CONTENT_CONF[kind];
  const item = id ? (AS.content[kind] || []).find((x) => x.id === id) : null;
  M(
    `<div class="sp"><h3 style="margin:0">${item ? "Edit" : "Add"} ${esc(conf.title.replace(/s$/, ""))}</h3><button class="btn o s" onclick="X()">Close</button></div>
    <form id="contentForm" onsubmit="saveContent(event, '${kind}', ${id ? `'${id}'` : "null"})" novalidate>
      ${conf.fields(item)}
      <div class="ch" style="margin-top:10px"><button class="btn" type="submit">${item ? "Save changes" : "Create"}</button><button class="btn o" type="button" onclick="X()">Cancel</button></div>
      <div class="ms" role="alert"></div>
    </form>`,
    "wide",
  );
}

async function saveContent(ev, kind, id) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const conf = CONTENT_CONF[kind];
  const body = conf.collect(form);
  try {
    const res = id ? await api(`/api/admin/content/${kind}/${id}`, { method: "PATCH", body }) : await api(`/api/admin/content/${kind}`, { method: "POST", body });
    SITE = null;
    T(res.message || "Saved.");
    X();
    await route();
  } catch (err) {
    applyFieldErrors(form, err);
  }
}

async function deleteContent(kind, id) {
  if (!confirm("Delete this item? This cannot be undone.")) return;
  try {
    const res = await api(`/api/admin/content/${kind}/${id}`, { method: "DELETE" });
    SITE = null;
    T(res.message || "Deleted.");
    await route();
  } catch (err) {
    T(err.message, "e");
  }
}

/* ------------------------------------------------------------------ reviews & messages */

async function adminReviews() {
  const d = await api("/api/admin/contact-messages");
  return `
    ${pageHead("Reviews & Messages", "Contact form messages received from visitors and members.")}
    <div class="card" style="margin-bottom:14px"><h3 style="margin-top:0">Member reviews</h3><p class="m">No published reviews yet. Reviews are collected through support and published manually after verification.</p><p>${bd("Pending Review")} ${bd("Published")}</p></div>
    ${Tb(
      ["Name", "Email", "Subject", "Message", "Received"],
      (d.items || []).map((m) => [`<b>${esc(m.full_name)}</b>`, esc(m.email), esc(m.subject), esc(m.message), dtt(m.created_at)]),
      "No contact messages yet.",
    )}`;
}

/* ------------------------------------------------------------------ notifications */

async function adminNotifications() {
  const [d, st] = await Promise.all([
    api("/api/admin/notifications?limit=150"),
    api("/api/admin/email-status").catch(() => null),
  ]);
  const c = d.counts || {};
  const cols = {
    payment_submitted: "Payment submitted",
    payment_approved: "Payment approved",
    payment_rejected: "Payment rejected",
    email_verification: "Email verification",
    registration: "Registration",
    password_reset: "Password reset",
    package_interest: "Package interest",
    cycle_activation: "Cycle activation",
    cycle_completion: "Cycle completion",
    cycle_winner: "Cycle winner",
    five_round_eligibility: "Five-round eligibility",
    giveaway_participation: "Giveaway participation",
    giveaway_winner: "Giveaway winner",
    account_allocation: "Account allocation",
    contact_message: "Contact message",
    password_changed: "Password changed",
    account_status: "Account status",
  };
  let emailPanel = "";
  if (st && st.config) {
    const cfg = st.config;
    const modeLabel =
      cfg.mode === "gmail_smtp" ? "Gmail SMTP" : cfg.mode === "resend" ? "Resend API" : cfg.mode === "dev_outbox" ? "Development outbox (no real emails)" : "Not configured";
    const senderDomain = cfg.sender_domain || "";
    const domains = st.domains || [];
    const delivery = st.delivery || null;
    const matching = domains.filter((x) => x.name && (senderDomain === x.name || senderDomain.endsWith("." + x.name)));
    const senderVerified = matching.some((x) => x.status === "verified");
    const effectiveSender = delivery && delivery.effective_sender ? delivery.effective_sender : cfg.from_address || "—";
    let warning = "";
    if (cfg.mode === "dev_outbox") {
      warning = `<div class="ms e" role="alert">Development outbox is active (EMAIL_DEV_MODE=true). Emails are only written to a local file and are never delivered. Set EMAIL_DEV_MODE=false on the backend to send real emails.</div>`;
    } else if (cfg.mode === "unconfigured") {
      warning = `<div class="ms e" role="alert">No eligible provider is configured. Gmail requires GMAIL_SMTP_USER and a Google App Password in GMAIL_APP_PASSWORD. Resend requires a verified sender domain; unverified senders are rejected.</div>`;
    } else if (cfg.mode === "gmail_smtp" && !cfg.smtp_configured) {
      warning = `<div class="ms e" role="alert">Gmail SMTP is selected but credentials are incomplete. Set GMAIL_SMTP_USER and GMAIL_APP_PASSWORD in the Vercel project environment.</div>`;
    } else if (cfg.mode === "gmail_smtp") {
      warning = `<div class="ms s" role="status">Gmail SMTP is configured. Provider acceptance is recorded; check the failed email log for any SMTP rejection.</div>`;
    } else if (cfg.mode === "resend" && !senderVerified) {
      warning = `<div class="ms e" role="alert">The configured Resend sender domain is not confirmed as verified. Sending is blocked rather than using Resend's owner-only test address. Use Gmail SMTP or verify a sender domain.</div>`;
    } else if (cfg.mode === "resend") {
      warning = `<div class="ms s" role="status">Resend reports the configured sender domain as verified.</div>`;
    }
    const domainRows = domains.map((dm) => [
      `<b>${esc(dm.name)}</b>`,
      bd(dm.status || "not_started"),
      (dm.records || []).length
        ? dm.records
            .map(
              (r) =>
                `<div style="margin:4px 0"><b>${esc(r.type)}</b> <code class="ad" style="display:inline-block;padding:2px 6px">${esc(r.name)}</code> &rarr; <code class="ad" style="display:inline-block;padding:2px 6px;word-break:break-all">${esc(r.value)}</code> ${bd(r.status || "not_started")}</div>`,
            )
            .join("")
        : "—",
    ]);
    emailPanel = `
      <div class="card" style="margin-bottom:14px">
        <div class="sp"><div><h3 style="margin:0">Email delivery</h3><p class="m" style="margin:2px 0 0">Configuration, Resend domain verification and delivery status.</p></div><button class="btn o s" onclick="refreshEmailStatus(this)">Recheck status</button></div>
        <dl class="kv" style="margin-top:12px">
          <dt>Delivery mode</dt><dd>${esc(modeLabel)}</dd>
          <dt>Sender in use</dt><dd>${esc(effectiveSender || "Not set")}</dd>
          <dt>Provider ready</dt><dd>${bd(delivery && delivery.available ? "Ready" : "Not ready")}</dd>
          ${cfg.mode === "resend" ? `<dt>Resend API key</dt><dd>${bd(cfg.api_key_configured ? "Connected" : "Missing")}</dd>` : cfg.mode === "gmail_smtp" ? `<dt>Gmail SMTP credentials</dt><dd>${bd(cfg.smtp_configured ? "Configured" : "Missing")}</dd>` : ""}
          <dt>Verification/reset link origin</dt><dd>${esc(cfg.frontend_url || "—")}</dd>
          <dt>Support email</dt><dd>${esc(cfg.support_email || "—")}</dd>
        </dl>
        ${warning}
        ${cfg.mode === "resend" && domainRows.length ? `<div style="margin-top:12px">${Tb(["Domain", "Status", "Required DNS records"], domainRows, "No domains found in Resend.")}</div>` : ""}
        <div style="margin-top:14px"><h4>Email verification</h4>${Tb(["Client accounts", "Verified", "Unverified", "Verification accepted", "Verification failed"], [[st.verification_stats?.accounts || 0, st.verification_stats?.verified || 0, st.verification_stats?.unverified || 0, st.verification_stats?.verification_emails_accepted || 0, st.verification_stats?.verification_emails_failed || 0]], "No verification activity yet.")}</div>
      </div>`;
  }
  return `
    ${pageHead("Notifications", "Email delivery tracking for all system notifications.", `<button class="btn o" onclick="route()">Refresh</button>`)}
    ${emailPanel}
    <div class="g3" style="margin-bottom:12px">
      <div class="card stat"><b>${c.sent || 0}</b><small>Accepted by email provider (not inbox confirmation)</small></div>
      <div class="card stat"><b>${c.logged || 0}</b><small>Logged (dev outbox)</small></div>
      <div class="card stat"><b>${c.failed || 0}</b><small>Failed</small></div>
    </div>
    ${Tb(
      ["Date", "Recipient", "Category", "Subject", "Provider / sender", "Delivery", "Exact provider error"],
      (d.items || []).map((n) => [dtt(n.created_at), esc(n.to || "—"), esc(cols[n.category] || cap(n.category)), `<b>${esc(n.title)}</b>`, `${esc(n.email_provider || "—")}<div class="m">${esc(n.sender || "")}</div>`, bd(n.email_status || "pending"), esc(n.email_error || "—")]),
      "No notifications sent yet.",
    )}`;
}

async function refreshEmailStatus(btn) {
  await busy(btn, async () => {
    try {
      await api("/api/admin/email-status?refresh=1");
      T("Email delivery status refreshed.");
      await route();
    } catch (err) {
      T(err.message, "e");
    }
  });
}

/* ------------------------------------------------------------------ settings pages */

const SETTING_GROUPS = {
  discord: {
    title: "Discord",
    sub: "Discord invitation and community integration details shown on the website.",
    keys: [
      ["discord_url", "Discord invite URL"],
      ["discord_server", "Discord server status"],
      ["discord_confirmed_channel", "Confirmed entries channel"],
      ["discord_package_roles", "Package roles"],
    ],
  },
  website: {
    title: "Website Content",
    sub: "Announcement bar and homepage copy.",
    keys: [
      ["announcement", "Announcement bar", "textarea"],
      ["homepage_hero_title", "Homepage hero title"],
      ["site_title", "Site title"],
      ["footer_note", "Footer note", "textarea"],
    ],
  },
  settings: {
    title: "Settings",
    sub: "Platform contact details and general settings.",
    keys: [
      ["site_title", "Site title"],
      ["support_email", "Support email"],
      ["support_hours", "Support hours"],
      ["discord_url", "Discord invite URL"],
      ["announcement", "Announcement bar", "textarea"],
      ["footer_note", "Footer note", "textarea"],
    ],
  },
};

async function settingsForm(group) {
  const conf = SETTING_GROUPS[group];
  const d = await api("/api/admin/settings");
  const s = d.settings || {};
  const fields = conf.keys
    .map(([key, label, type]) =>
      type === "textarea"
        ? `<label for="st_${key}">${esc(label)}</label><textarea id="st_${key}" name="${key}" rows="2" maxlength="2000">${esc(s[key] || "")}</textarea>`
        : `<label for="st_${key}">${esc(label)}</label><input id="st_${key}" name="${key}" value="${esc(s[key] || "")}" maxlength="2000">`,
    )
    .join("");
  const adminInfo =
    group === "settings"
      ? `<div class="card"><h3 style="margin-top:0">Admin account</h3><dl class="kv"><dt>Name</dt><dd>${esc(ADMIN_ME.full_name)}</dd><dt>Email</dt><dd>${esc(ADMIN_ME.email)}</dd><dt>Role</dt><dd>${bd(cap(ADMIN_ME.role))}</dd></dl><p class="m">Admin accounts are bootstrapped from the ADMIN_EMAIL and ADMIN_PASSWORD environment variables on the backend.</p></div>`
      : "";
  return `
    ${pageHead(conf.title, conf.sub)}
    <div class="grid2">
      <form class="card" id="settingsForm" onsubmit="saveSettings(event, '${group}')" novalidate>
        ${fields}
        <div class="ch" style="margin-top:10px"><button class="btn" type="submit">Save settings</button></div>
        <div class="ms" role="alert"></div>
      </form>
      ${adminInfo}
    </div>`;
}

async function adminDiscord() {
  return settingsForm("discord");
}
async function adminWebsiteContent() {
  return settingsForm("website");
}
async function adminSettings() {
  return settingsForm("settings");
}

async function saveSettings(ev, group) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const body = {};
  SETTING_GROUPS[group].keys.forEach(([key]) => {
    if (form[key]) body[key] = form[key].value.trim();
  });
  await busy(btn, async () => {
    try {
      const res = await api("/api/admin/settings", { method: "PUT", body: { settings: body } });
      SITE = null;
      formMsg(form, res.message || "Settings saved.", "s");
      T("Settings saved.");
    } catch (err) {
      formMsg(form, err.message, "e");
    }
  });
}

/* ------------------------------------------------------------------ activity logs */

function adminLogsPage(p) {
  AS.logs.page = p;
  route();
}

async function adminActivityLogs() {
  const d = await api(`/api/admin/activity-logs?page=${AS.logs.page}&limit=30`);
  return `
    ${pageHead("Activity Logs", `${d.total} recorded admin action${d.total === 1 ? "" : "s"}.`)}
    ${Tb(
      ["When", "Admin", "Action", "Target", "Details", "Status"],
      (d.items || []).map((l) => [dtt(l.created_at), `${esc(l.admin_name)}<div class="m" style="font-size:12px">${esc(l.admin_email)}</div>`, `<code>${esc(l.action)}</code>`, `${esc(l.target_type)}${l.target_id ? `<div class="m" style="font-size:11px">${esc(l.target_id)}</div>` : ""}`, esc(l.details || "—"), bd(l.status)]),
      "No admin activity recorded yet.",
    )}
    ${pgBar(d.page, d.pages, "adminLogsPage")}`;
}

/* ------------------------------------------------------------------ admin accounts (owner only) */

async function adminAccounts() {
  const d = await api("/api/admin/owner/admins");
  const rows = d.items.map((a) => [
    `<b>${esc(a.full_name)}</b>${a.role === "owner" ? ' <span class="b ok">Owner</span>' : ""}`,
    esc(a.email),
    esc(cap(a.role)),
    bd(a.status),
    dt(a.created_at),
    dtt(a.last_login_at),
    a.role === "owner" || a.id === d.owner_id
      ? `<span class="m">Protected</span>`
      : `<div class="tbl-actions"><button class="btn o s" onclick="setAdminAccountStatus('${a.id}','${a.status === "active" ? "suspended" : "active"}')">${a.status === "active" ? "Suspend" : "Activate"}</button><button class="btn o s" onclick="removeAdminAccount('${a.id}','${esc(a.email)}')">Remove</button></div>`,
  ]);
  return `${pageHead("Admin Accounts", "Only the owner can create, suspend or remove administrator accounts.", `<button class="btn o" onclick="route()">Refresh</button>`)}
    <div class="ms s" role="status">Customer sign-ups always receive the standard member role. They can never access the Admin Panel or create administrator accounts.</div>
    <div class="card" style="margin:14px 0">
      <h3 style="margin-top:0">Create administrator account</h3>
      <p class="m">The new account gets Administrator access to the Admin Panel. Owner-level controls stay with the owner account.</p>
      <form id="adminCreateForm" onsubmit="createAdminAccount(event)" novalidate>
        <label for="naName">Full name</label><input id="naName" name="full_name" autocomplete="off" required><em data-f="full_name"></em>
        <label for="naEmail">Email</label><input id="naEmail" name="email" type="email" autocomplete="off" required><em data-f="email"></em>
        <label for="naPw">Temporary password</label>
        <div class="pw"><input id="naPw" name="password" type="password" autocomplete="new-password" required><button type="button" class="eye" aria-label="Show password" onclick="togglePw('naPw',this)">Show</button></div>
        <em data-f="password"></em>
        <p class="m" style="margin-top:0">At least 10 characters with letters and numbers. Share it securely with the administrator.</p>
        <button class="btn" type="submit">Create administrator account</button>
        <div class="ms" role="alert"></div>
      </form>
    </div>
    ${Tb(["Name", "Email", "Role", "Status", "Created", "Last login", "Actions"], rows, "No administrator accounts yet.")}`;
}

async function createAdminAccount(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const data = Object.fromEntries(new FormData(form).entries());
  if ((data.password || "").length < 10) {
    form.querySelector('em[data-f="password"]').textContent = "Use at least 10 characters";
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/admin/owner/admins", {
        method: "POST",
        body: { full_name: data.full_name, email: data.email, password: data.password },
      });
      T(res.message || "Administrator account created.");
      await route();
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}

async function setAdminAccountStatus(id, status) {
  if (!confirm(`${status === "suspended" ? "Suspend" : "Activate"} this administrator account?`)) return;
  try {
    await api(`/api/admin/owner/admins/${id}`, { method: "PATCH", body: { status } });
    T(`Administrator ${status}.`);
    await route();
  } catch (err) {
    T(err.message, "e");
  }
}

async function removeAdminAccount(id, email) {
  if (!confirm(`Permanently remove the administrator account ${email}?`)) return;
  try {
    const res = await api(`/api/admin/owner/admins/${id}`, { method: "DELETE" });
    T(res.message || "Administrator account removed.");
    await route();
  } catch (err) {
    T(err.message, "e");
  }
}
