/* auth.js - Google Sign-In (login.html) + logout helper (index.html).
 * Flow: Google returns an ID token -> POST /auth/google -> server sets an HTTP-only
 * session cookie -> we redirect to index.html. We never store tokens in JS. */

// TODO: paste the OAuth Client ID that Trisha creates in Google Cloud Console.
const GOOGLE_CLIENT_ID = "694905133993-g3q218lo531okvvahf7gacohfjt2t8ld.apps.googleusercontent.com";

async function handleCredential(response) {
  const errBox = document.getElementById("login-error");
  errBox.textContent = "";

  try {
    const res = await fetch("/auth/google", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        credential: response.credential
      })
    });

    const body = await res.json();

    if (!res.ok) {
      throw new Error(body.detail || "Google sign-in failed.");
    }

    sessionStorage.setItem(
      "cropsage_access_token",
      body.access_token
    );

    sessionStorage.setItem(
      "cropsage_user",
      JSON.stringify(body.user)
    );

    window.location.href = "index.html";
  } catch (error) {
    errBox.textContent = error.message;
  }
}

function initGoogleSignIn() {
  const holder = document.getElementById("g-signin");
  if (!holder) return;                       // not on the login page
  if (!window.google || !google.accounts) {  // GSI script still loading
    return setTimeout(initGoogleSignIn, 150);
  }
  google.accounts.id.initialize({ client_id: GOOGLE_CLIENT_ID, callback: handleCredential });
  google.accounts.id.renderButton(holder, { theme: "outline", size: "large", text: "signin_with", width: 280 });
}

// Used by app.js. Needs a POST /auth/logout endpoint that clears the cookie.
function logout() {
  sessionStorage.removeItem("cropsage_access_token");
  sessionStorage.removeItem("cropsage_user");

  window.location.href = "login.html";
}

initGoogleSignIn();
