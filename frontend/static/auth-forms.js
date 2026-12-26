/* auth-forms.js - email + password sign in (login.html) and sign up (signup.html).
 * POSTs JSON to /auth/login and /auth/signup. The server replies by setting an HTTP-only session
 * cookie, so nothing is stored in JavaScript. Google Sign-In stays in auth.js and is not touched here. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };

  function showError(id, msg) { var el = $(id); if (el) el.textContent = msg || ""; }

  function postJSON(url, body) {
    return fetch(url, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok || data.ok === false) {
          var detail = typeof data.detail === "string" ? data.detail : (Array.isArray(data.detail) ? "Please check the details you entered." : "");
          throw new Error(data.error || detail || "Something went wrong. Please try again.");
        }
        return data;
      });
    }, function () {
      throw new Error(window.location.protocol === "file:"
        ? "Open this page through the server (http://localhost:8000/login.html), not by double-clicking the file."
        : "Cannot reach the CropSage server. Make sure it is running, then try again.");
    });
  }

  function busy(btn, on, label) {
    if (!btn) return;
    if (on) { btn.dataset.label = btn.textContent; btn.textContent = label; btn.disabled = true; }
    else { btn.textContent = btn.dataset.label || btn.textContent; btn.disabled = false; }
  }

  var login = $("login-form");
  if (login) login.addEventListener("submit", function (e) {
    e.preventDefault();
    var email = $("login-email").value.trim(), password = $("login-password").value;
    if (!email || !password) return showError("login-form-error", "Please enter your email and password.");
    showError("login-form-error", "");
    var btn = $("login-submit"); busy(btn, true, "Signing in...");
    postJSON("/auth/login", { email: email, password: password })
      .then(function () { window.location.href = "index.html"; })
      .catch(function (err) { showError("login-form-error", err.message); busy(btn, false); });
  });

  var signup = $("signup-form");
  if (signup) signup.addEventListener("submit", function (e) {
    e.preventDefault();
    var name = $("signup-name").value.trim(), email = $("signup-email").value.trim();
    var password = $("signup-password").value, confirm = $("signup-confirm").value;
    if (!name || !email || !password) return showError("signup-error", "Please fill in your name, email and password.");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return showError("signup-error", "Please enter a valid email address.");
    if (password.length < 8) return showError("signup-error", "Password must be at least 8 characters.");
    if (password !== confirm) return showError("signup-error", "The two passwords do not match.");
    showError("signup-error", "");
    var btn = $("signup-submit"); busy(btn, true, "Creating account...");
    postJSON("/auth/signup", { full_name: name, name: name, email: email, password: password })
      .then(function () { window.location.href = "index.html"; })
      .catch(function (err) { showError("signup-error", err.message); busy(btn, false); });
  });
})();
