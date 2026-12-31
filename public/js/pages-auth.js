let pendingVerifyEmail = "";

function authCard(title, sub, inner) {
  return `<div class="aw"><div class="card au">
    <a href="#home" aria-label="FundX Network home"><img class="logo" src="${LOGO}" alt="FundX Network" style="margin-bottom:10px"></a>
    <h2>${esc(title)}</h2>
    ${sub ? `<p class="m">${sub}</p>` : ""}
    ${inner}
  </div></div>`;
}

function togglePw(id, btn) {
  const el = $("#" + id);
  if (!el) return;
  const show = el.type === "password";
  el.type = show ? "text" : "password";
  btn.textContent = show ? "Hide" : "Show";
  btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
}

function pwStrengthField(id, name, label, autocomplete) {
  return `<label for="${id}">${label}</label>
    <div class="pw"><input id="${id}" name="${name}" type="password" autocomplete="${autocomplete}" required oninput="setPwStrength(this,'#${id}Bar')"><button type="button" class="eye" aria-label="Show password" onclick="togglePw('${id}',this)">Show</button></div>
    <div class="sg"><i id="${id}Bar"></i></div>
    <em data-f="${name}"></em>`;
}

async function pageLogin() {
  setTitle("Client Login");
  await loadSite().catch(() => null);
  pendingVerifyEmail = "";
  if (ME && ME.realm === "client") return go("client-dashboard");
  const notice = AUTH_NOTICE;
  AUTH_NOTICE = "";
  render(
    authCard(
      "Client Area login",
      "Sign in to your FundX Network Client Area dashboard.",
      `<form id="loginForm" onsubmit="submitLogin(event)" novalidate>
        <label for="lEmail">Email</label><input id="lEmail" name="email" type="email" autocomplete="email" required><em data-f="email"></em>
        <label for="lPw">Password</label>
        <div class="pw"><input id="lPw" name="password" type="password" autocomplete="current-password" required><button type="button" class="eye" aria-label="Show password" onclick="togglePw('lPw',this)">Show</button></div>
        <em data-f="password"></em>
        <label style="display:flex;align-items:center;gap:6px;margin-top:10px"><input type="checkbox" name="remember_me"> Remember me for 30 days</label>
        <button class="btn" type="submit" style="width:100%;margin-top:8px">Sign in to Client Area</button>
        <div class="ms${notice ? " e" : ""}" role="alert">${esc(notice)}</div>
        <button type="button" class="btn o" id="resendBtn" style="display:none;margin-top:8px;width:100%" onclick="resendLoginVerification(this)">Resend verification email</button>
        <p class="m" style="margin-top:14px"><a href="#forgot-password">Forgot password?</a> &middot; <a href="#register">Create a client account</a></p>
        <p class="m" style="margin-top:8px">Website owner or administrator? <a href="#admin-login">Sign in to the Admin Panel</a>.</p>
      </form>`,
    ),
  );
}

async function submitLogin(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const email = form.email.value.trim();
  const password = form.password.value;
  if (!email) {
    form.querySelector('em[data-f="email"]').textContent = "Enter your email address";
    return;
  }
  if (!password) {
    form.querySelector('em[data-f="password"]').textContent = "Enter your password";
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/login", {
        method: "POST",
        area: "client",
        body: { email, password, remember_me: !!form.remember_me.checked, area: "client" },
      });
      if (res.requires_2fa) {
        renderTwoFactorChallenge("client", email);
        return;
      }
      completeAreaSignIn("client", res);
    } catch (err) {
      formMsg(form, err.message, "e");
      if (err.code === "EMAIL_NOT_VERIFIED") {
        pendingVerifyEmail = email;
        const rb = $("#resendBtn");
        if (rb) rb.style.display = "block";
      }
    }
  });
}

/* ------------------------------------------------------------ admin sign-in */

async function pageAdminLogin() {
  setTitle("Admin Panel Login");
  await loadSite().catch(() => null);
  if (isAdmin()) return go("admin-dashboard");
  const notice = AUTH_NOTICE;
  AUTH_NOTICE = "";
  render(
    authCard(
      "Admin Panel login",
      "Administrator access for FundX Network staff only.",
      `<form id="adminLoginForm" onsubmit="submitAdminLogin(event)" novalidate>
        <label for="alEmail">Admin email</label><input id="alEmail" name="email" type="email" autocomplete="email" required><em data-f="email"></em>
        <label for="alPw">Password</label>
        <div class="pw"><input id="alPw" name="password" type="password" autocomplete="current-password" required><button type="button" class="eye" aria-label="Show password" onclick="togglePw('alPw',this)">Show</button></div>
        <em data-f="password"></em>
        <label style="display:flex;align-items:center;gap:6px;margin-top:10px"><input type="checkbox" name="remember_me"> Remember me for 30 days</label>
        <button class="btn" type="submit" style="width:100%;margin-top:8px">Sign in to Admin Panel</button>
        <div class="ms${notice ? " e" : ""}" role="alert">${esc(notice)}</div>
        <p class="m" style="margin-top:14px"><a href="#admin-forgot-password">Forgot admin password?</a></p>
        <p class="m" style="margin-top:8px">Looking for your client account? <a href="#login">Client Area login</a>.</p>
      </form>`,
    ),
  );
}

async function submitAdminLogin(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const email = form.email.value.trim();
  const password = form.password.value;
  if (!email) {
    form.querySelector('em[data-f="email"]').textContent = "Enter your email address";
    return;
  }
  if (!password) {
    form.querySelector('em[data-f="password"]').textContent = "Enter your password";
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/login", {
        method: "POST",
        area: "admin",
        body: { email, password, remember_me: !!form.remember_me.checked, area: "admin" },
      });
      if (res.requires_2fa) {
        renderTwoFactorChallenge("admin", email);
        return;
      }
      completeAreaSignIn("admin", res);
    } catch (err) {
      formMsg(form, err.message, "e");
    }
  });
}

function completeAreaSignIn(area, res) {
  const target = area === "admin" ? "admin" : "client";
  setIdentity(target, res.user);
  if (target === "admin") ADMIN_ME_ERROR = null;
  else ME_ERROR = null;
  ME_CHECKED = true;
  AUTH_NOTICE = "";
  applySessionMeta(res, target);
  pendingVerifyEmail = "";
  T(target === "admin" ? "Signed in to the Admin Panel." : "Signed in successfully.");
  const fallback = target === "admin" ? "admin-dashboard" : "client-dashboard";
  const next = parseHash().params.get("next") || "";
  const safeNext = target === "admin" ? /^admin-[a-z0-9-]+$/ : /^client-[a-z0-9-]+$/;
  go(safeNext.test(next) ? next : fallback);
}

function renderTwoFactorChallenge(area, email) {
  setTitle("Two-factor verification");
  const target = area === "admin" ? "admin" : "client";
  render(
    authCard(
      "Two-factor verification",
      `Enter the 6-digit code from your authenticator app for <b>${esc(email)}</b>.`,
      `<form id="tfaForm" onsubmit="submitTwoFactor(event)" data-area="${target}" novalidate>
        <label for="tfaCode">Authentication code</label>
        <input id="tfaCode" name="code" inputmode="numeric" autocomplete="one-time-code" placeholder="123456" maxlength="9" required>
        <em data-f="code"></em>
        <button class="btn" type="submit" style="width:100%;margin-top:8px">Verify and sign in</button>
        <div class="ms" role="alert"></div>
        <p class="m" style="margin-top:12px">Lost your authenticator app? Enter one of your recovery codes instead (for example <b>ABCD-EFGH</b>).</p>
        <button type="button" class="btn o" style="width:100%;margin-top:8px" onclick="backToAreaLogin('${target}')">Back to sign in</button>
      </form>`,
    ),
  );
  const input = $("#tfaCode");
  if (input) setTimeout(() => input.focus(), 30);
}

function backToAreaLogin(area) {
  go(area === "admin" ? "admin-login" : "login");
}

async function submitTwoFactor(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const area = form.dataset.area === "admin" ? "admin" : "client";
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const code = form.code.value.trim();
  if (!code) {
    form.querySelector('em[data-f="code"]').textContent = "Enter your authentication code";
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/2fa/verify", { method: "POST", area, body: { code, area } });
      completeAreaSignIn(area, res);
    } catch (err) {
      if (err.code === "CHALLENGE_EXPIRED" || err.code === "TOO_MANY_ATTEMPTS") {
        AUTH_NOTICE = err.message;
        go(area === "admin" ? "admin-login" : "login");
        return;
      }
      applyFieldErrors(form, err);
      form.code.focus();
    }
  });
}

async function resendLoginVerification(btn) {
  const email = pendingVerifyEmail;
  if (!email) {
    T("Enter your email above and try signing in again.", "e");
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/resend-verification", { method: "POST", body: { email } });
      T(res.message || "Verification email requested.");
      const rb = $("#resendBtn");
      if (rb) rb.style.display = res.email_delivered === true ? "none" : "block";
    } catch (err) {
      T(err.message, "e");
    }
  });
}

async function pageRegister() {
  setTitle("Create Account");
  await loadSite().catch(() => null);
  render(
    authCard(
      "Create your account",
      "Join FundX Network and start exploring participation packages.",
      `<p class="m" style="margin-top:0">This form creates a customer account only. Administrator accounts are created exclusively by the FundX Network owner from the Admin Panel.</p>
      <form id="regForm" onsubmit="submitRegister(event)" novalidate>
        <label for="rName">Full name</label><input id="rName" name="full_name" autocomplete="name" required><em data-f="full_name"></em>
        <label for="rEmail">Email</label><input id="rEmail" name="email" type="email" autocomplete="email" required><em data-f="email"></em>
        <label for="rDiscord">Discord username (optional)</label><input id="rDiscord" name="discord_username" autocomplete="off" placeholder="username"><em data-f="discord_username"></em>
        ${pwStrengthField("rPw", "password", "Password", "new-password")}
        <p class="m" style="margin-top:0">At least 10 characters with letters and numbers.</p>
        <label for="rPw2">Confirm password</label>
        <div class="pw"><input id="rPw2" name="confirm_password" type="password" autocomplete="new-password" required><button type="button" class="eye" aria-label="Show password" onclick="togglePw('rPw2',this)">Show</button></div>
        <em data-f="confirm_password"></em>
        <label style="display:flex;align-items:flex-start;gap:8px;margin-top:10px"><input type="checkbox" id="rTerms" name="terms" style="width:auto;margin-top:4px"> <span class="m">I agree to the <a href="#terms">Terms &amp; Conditions</a>, <a href="#rules">Participation Rules</a> and <a href="#privacy">Privacy Policy</a>.</span></label>
        <em data-f="terms"></em>
        <button class="btn" type="submit" style="width:100%;margin-top:8px">Create account</button>
        <div class="ms" role="alert"></div>
        <button type="button" class="btn o" id="resendBtn" style="display:none;margin-top:8px;width:100%" onclick="resendFromPage(this)">Resend verification email</button>
        <p class="m" style="margin-top:14px">Already have an account? <a href="#login">Login</a></p>
      </form>`,
    ),
  );
}

async function submitRegister(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const data = Object.fromEntries(new FormData(form).entries());
  const email = (data.email || "").trim().toLowerCase();
  if (!form.terms.checked) {
    form.querySelector('em[data-f="terms"]').textContent = "Please accept the terms to continue";
    return;
  }
  if ((data.password || "").length < 10) {
    form.querySelector('em[data-f="password"]').textContent = "Use at least 10 characters";
    return;
  }
  if (data.password !== data.confirm_password) {
    form.querySelector('em[data-f="confirm_password"]').textContent = "Passwords do not match";
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/register", {
        method: "POST",
        body: {
          full_name: data.full_name,
          email,
          password: data.password,
          confirm_password: data.confirm_password,
          discord_username: data.discord_username || "",
        },
      });
      pendingVerifyEmail = res.email || email;
      if (res.email_delivered === true) {
        T("Verification email sent.");
        render(verificationSentCard(pendingVerifyEmail));
      } else {
        T("Account created, but the verification email could not be sent.", "e");
        const detail = res.email_error
          ? `<p class="m" style="margin-top:10px">Email service detail: ${esc(res.email_error)}</p>`
          : "";
        render(
          authCard(
            "Account created",
            "We couldn't send the verification email yet.",
            `<div class="ms e" role="alert">${esc(res.message || `Your account was created, but the verification email could not be sent to ${pendingVerifyEmail} right now.`)}</div>
            ${detail}
            <div class="ch" style="margin-top:14px"><button class="btn" onclick="resendFromPage(this)">Resend verification email</button><a class="btn o" href="#login">Go to Login</a></div>
            <p class="m" style="margin-top:12px">Your account is saved. Retrying the email will not create a duplicate account.</p>`,
          ),
        );
      }
    } catch (err) {
      applyFieldErrors(form, err);
      if (err.code === "EMAIL_IN_USE") {
        pendingVerifyEmail = email;
        const rb = $("#resendBtn");
        if (rb) rb.style.display = "block";
      }
    }
  });
}

function verificationSentCard(email) {
  return authCard(
    "Check your email",
    "Your account was created and the verification email was sent.",
    `<div class="ms s" role="status">Verification email sent to <b>${esc(email)}</b>. Click the link in the email to verify your address, then sign in. The link expires in 24 hours.</div>
    <div class="ch" style="margin-top:14px"><a class="btn" href="#login">Go to Login</a><button class="btn o" onclick="resendFromPage(this)">Resend email</button></div>
    <p class="m" style="margin-top:12px">Can't find it? Check your spam folder or contact support.</p>`,
  );
}

async function resendFromPage(btn) {
  const email = pendingVerifyEmail;
  if (!email) {
    T("Enter your email on the login page to resend verification.", "e");
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/resend-verification", { method: "POST", body: { email } });
      if (res.email_delivered === true) {
        T("Verification email sent.");
        render(verificationSentCard(email));
      } else {
        T(res.message || "Verification email requested.");
      }
    } catch (err) {
      T(err.message, "e");
    }
  });
}

async function pageForgot() {
  setTitle("Forgot Password");
  await loadSite().catch(() => null);
  render(forgotCard("client"));
}

async function pageAdminForgot() {
  setTitle("Forgot Admin Password");
  await loadSite().catch(() => null);
  render(forgotCard("admin"));
}

function forgotCard(area) {
  const target = area === "admin" ? "admin" : "client";
  const label = target === "admin" ? "admin" : "client";
  const back = target === "admin" ? "admin-login" : "login";
  return authCard(
    target === "admin" ? "Forgot admin password" : "Forgot password",
    `Enter the email for your ${label} account and we'll send a reset link for that account only.`,
    `<form id="forgotForm" onsubmit="submitForgot(event)" data-area="${target}" novalidate>
      <label for="fEmail">Email</label><input id="fEmail" name="email" type="email" autocomplete="email" required><em data-f="email"></em>
      <button class="btn" type="submit" style="width:100%;margin-top:8px">Send reset link</button>
      <div class="ms" role="alert"></div>
      <p class="m" style="margin-top:14px"><a href="#${back}">Back to login</a></p>
    </form>`,
  );
}

async function submitForgot(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const area = form.dataset.area === "admin" ? "admin" : "client";
  const email = form.email.value.trim();
  if (!email) {
    form.querySelector('em[data-f="email"]').textContent = "Enter your email address";
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/forgot-password", { method: "POST", area, body: { email, area } });
      formMsg(form, res.message || "If an account exists, a reset link has been sent.", "s");
      T("Reset request received.");
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}

async function pageReset(params) {
  setTitle("Reset Password");
  await loadSite().catch(() => null);
  const token = params.get("token") || "";
  if (!token) {
    render(
      authCard(
        "Reset password",
        "",
        `<div class="ms e" role="alert">This reset link is invalid or incomplete.</div>
        <a class="btn" style="margin-top:12px" href="#forgot-password">Request a new link</a>
        <p class="m" style="margin-top:14px"><a href="#login">Back to login</a></p>`,
      ),
    );
    return;
  }
  render(
    authCard(
      "Choose a new password",
      "Your reset link expires 30 minutes after it was sent.",
      `<form id="resetForm" onsubmit="submitReset(event)" novalidate data-token="${esc(token)}">
        ${pwStrengthField("nPw", "new_password", "New password", "new-password")}
        <p class="m" style="margin-top:0">At least 10 characters with letters and numbers.</p>
        <label for="nPw2">Confirm new password</label>
        <div class="pw"><input id="nPw2" name="confirm_password" type="password" autocomplete="new-password" required><button type="button" class="eye" aria-label="Show password" onclick="togglePw('nPw2',this)">Show</button></div>
        <em data-f="confirm_password"></em>
        <button class="btn" type="submit" style="width:100%;margin-top:8px">Reset password</button>
        <div class="ms" role="alert"></div>
        <p class="m" style="margin-top:14px"><a href="#login">Back to login</a></p>
      </form>`,
    ),
  );
}

async function submitReset(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const token = form.dataset.token;
  if (form.new_password.value !== form.confirm_password.value) {
    form.querySelector('em[data-f="confirm_password"]').textContent = "Passwords do not match";
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/reset-password", {
        method: "POST",
        body: { token, new_password: form.new_password.value, confirm_password: form.confirm_password.value },
      });
      const loginRoute = res.area === "admin" ? "admin-login" : "login";
      render(
        authCard(
          "Password reset",
          "",
          `<div class="ms s" role="status">${esc(res.message || "Your password has been reset.")}</div>
          <a class="btn" style="margin-top:12px;width:100%;text-align:center" href="#${loginRoute}">Sign in with your new password</a>`,
        ),
      );
      T("Password reset successfully.");
    } catch (err) {
      if (err.code === "INVALID_TOKEN") {
        formMsg(form, err.message + " Request a new reset link.", "e");
      } else {
        applyFieldErrors(form, err);
      }
    }
  });
}

function verifyStateCard(kind, message) {
  const ok = kind === "success";
  return authCard(
    ok ? "Email verified" : "Verification problem",
    "",
    `<div class="ms ${ok ? "s" : "e"}" role="${ok ? "status" : "alert"}">${esc(message)}</div>
    ${
      ok
        ? `<a class="btn" style="margin-top:14px;width:100%;text-align:center" href="#login">Sign in to your account</a>`
        : `<form id="resendForm" onsubmit="submitResendVerify(event)" novalidate style="margin-top:12px">
            <label for="rvEmail">Your email</label><input id="rvEmail" name="email" type="email" autocomplete="email" required><em data-f="email"></em>
            <button class="btn o" type="submit" style="width:100%">Send a new verification link</button>
            <div class="ms" role="alert"></div>
          </form>
          <p class="m" style="margin-top:14px"><a href="#login">Back to login</a> &middot; <a href="#contact">Contact support</a></p>`
    }`,
  );
}

async function pageVerifyEmail(params) {
  setTitle("Verify Email");
  await loadSite().catch(() => null);
  const token = params.get("token") || "";
  if (!token) {
    render(verifyStateCard("error", "This verification link is invalid or incomplete."));
    return;
  }
  render(loadingView("Verifying your email…"));
  try {
    const res = await api("/api/auth/verify-email", { method: "POST", body: { token } });
    render(verifyStateCard("success", res.message || "Email verified successfully. You can now sign in."));
    T("Email verified successfully.");
  } catch (err) {
    render(verifyStateCard("error", err.message || "This verification link is invalid or has expired."));
  }
}

async function submitResendVerify(ev) {
  ev.preventDefault();
  const form = ev.target;
  clearErrors(form);
  const btn = ev.submitter || form.querySelector("button[type=submit]");
  const email = form.email.value.trim();
  if (!email) {
    form.querySelector('em[data-f="email"]').textContent = "Enter your email address";
    return;
  }
  await busy(btn, async () => {
    try {
      const res = await api("/api/auth/resend-verification", { method: "POST", body: { email } });
      const delivered = res.email_delivered === true;
      formMsg(form, res.message || "If the account exists, a new verification email has been sent.", delivered ? "s" : "");
      T(delivered ? "Verification email sent." : "Verification email requested.");
    } catch (err) {
      applyFieldErrors(form, err);
    }
  });
}
