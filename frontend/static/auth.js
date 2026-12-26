/* auth.js - Google Sign-In (login.html) + logout helper (index.html).
 * Flow: Google returns an ID token -> POST /auth/google -> server sets an HTTP-only
 * session cookie -> we redirect to index.html. We never store tokens in JS. */

// Loaded dynamically from GET /config so it matches GOOGLE_CLIENT_ID in .env.
let GOOGLE_CLIENT_ID = "";

async function loadClientId() {
  if (GOOGLE_CLIENT_ID) return GOOGLE_CLIENT_ID;
  try {
    const res = await fetch("/config", { credentials: "same-origin" });
    if (res.ok) {
      const data = await res.json();
      if (data.google_client_id) GOOGLE_CLIENT_ID = data.google_client_id;
    }
  } catch (_) {}
  return GOOGLE_CLIENT_ID;
}

async function handleCredential(response) {
  const errBox = document.getElementById("login-error");
  errBox.textContent = "";
  try {
    const res = await fetch("/auth/google", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ credential: response.credential }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok || body.ok === false) {
      throw new Error(body.error || "Sign-in failed. Please try again.");
    }
    window.location.href = "index.html";
  } catch (e) {
    errBox.textContent = e.message;
  }
}

async function initGoogleSignIn() {
  const holder = document.getElementById("g-signin");
  if (!holder) return;                       // not on the login page
  const clientId = await loadClientId();
  if (!clientId || clientId.startsWith("YOUR_")) return;
  if (!window.google || !google.accounts) {  // GSI script still loading
    return setTimeout(initGoogleSignIn, 150);
  }
  google.accounts.id.initialize({ client_id: clientId, callback: handleCredential });
  google.accounts.id.renderButton(holder, { theme: "outline", size: "large", text: "signin_with", width: 280 });
}

// Used by app.js. Needs a POST /auth/logout endpoint that clears the cookie.
async function logout() {
  try { await fetch("/auth/logout", { method: "POST", credentials: "same-origin" }); } catch (_) {}
  window.location.href = "login.html";
}

initGoogleSignIn();
