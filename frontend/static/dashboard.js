/* dashboard.js - weather, mandi prices and past detections for dashboard.html.
 *
 * Backend contract assumed (agree the exact shape with Trisha):
 *   GET /dashboard?language=en|hi  ->  {"ok": true, "data": {
 *     user: {name, email, picture, preferred_language},
 *     weather: null | {location, as_of: "YYYY-MM-DD", cached: bool,
 *                      forecast: [{date, temp_max, temp_min, rain_chance, wind_kmh}],
 *                      spray_advice, irrigation_advice},
 *     mandi:   null | {commodity, as_of, cached, best_market,
 *                      prices: [{market, price_per_quintal, date}]},
 *     detections: [{id, crop, disease, confidence, low_confidence, created_at}] }}
 *   401 => not signed in. weather/mandi may be null when the source failed and no cache exists.
 */
(function () {
"use strict";
window.__dashboardLoaded = true;            // lets dashboard.html tell if this script ran

const T = {
  en: {
    chat: "Chat", dashboard: "Dashboard", logout: "Sign out",
    title: "Your farm dashboard", hello: "Welcome", subtitle: "Weather, mandi prices and your past leaf checks in one place.",
    weather: "Weather forecast", mandi: "Mandi prices", detections: "Past detections",
    updated: "Updated", saved: "Showing saved data from", rain: "Rain", wind: "Wind",
    spray: "Spraying:", irrigation: "Irrigation:", cropLabel: "Crop:",
    market: "Market", price: "Price (Rs/quintal)", date: "Price date", best: "Best price",
    crop: "Crop", disease: "Disease", confidence: "Confidence", checked: "Checked", low: "Low confidence",
    noWeather: "Weather is not available right now. Please try again later.",
    noMandi: "Mandi prices are not available right now. Please try again later.",
    noDet: "No leaf photos checked yet. Upload one in the chat to see it here.",
    useLoc: "Use my location",
    setBtn: "Set",
    savePin: "Save PIN",
    pinPlaceholder: "PIN code",
    pinInvalid: "Please enter a valid 6-digit PIN code.",
    pinSaved: "PIN saved:",
    calcCue: "Calculate Profit →",
    calcTitle: "Mandi Profit Calculator",
    calcPinPrompt: "Enter your 6-digit PIN code to auto-calculate road distance to this mandi.",
    calcPriceLbl: "Mandi Price (₹/quintal)",
    calcDistLbl: "Estimated Distance (km)",
    calcWeightLbl: "Crop Weight (quintals)",
    calcRateLbl: "Transport Cost (₹/km)",
    calcGrossLbl: "Gross Revenue",
    calcTransLbl: "Total Transport Cost",
    calcNetLbl: "Net Return (Profit)",
    calcEstimating: "Estimating road distance from your PIN code...",
    calcRoutePrefix: "Route:",
    selectState: "Select state",
    selectCity: "Select city",
    detectingLoc: "Detecting location...",
    locNeeded: "Click 'Use my location' above to see weather and mandi prices for your area.",
    locDenied: "Location permission was denied. Please allow location access in your browser.",
    locUnsupported: "Your browser does not support location detection.",
    locSaved: "Location set to",
    loading: "Loading...",
    failed: "Could not load the dashboard. Please try again.",
    statBest: "Best wheat price", statRain: "Rain chance today", statChecks: "Leaf checks", statLow: "low confidence",
  },
  hi: {
    chat: "चैट", dashboard: "डैशबोर्ड", logout: "साइन आउट",
    title: "आपका खेत डैशबोर्ड", hello: "स्वागत है", subtitle: "मौसम, मंडी भाव और आपकी पुरानी पत्ती जाँचें, एक जगह।",
    weather: "मौसम का पूर्वानुमान", mandi: "मंडी भाव", detections: "पिछली जाँचें",
    updated: "अपडेट", saved: "सहेजा हुआ डेटा, तारीख", rain: "बारिश", wind: "हवा",
    spray: "छिड़काव:", irrigation: "सिंचाई:", cropLabel: "फसल:",
    market: "मंडी", price: "भाव (₹/क्विंटल)", date: "भाव की तारीख", best: "सबसे अच्छा भाव",
    crop: "फसल", disease: "रोग", confidence: "भरोसा", checked: "जाँच की तारीख", low: "भरोसा कम",
    noWeather: "अभी मौसम की जानकारी उपलब्ध नहीं है। कृपया बाद में कोशिश करें।",
    noMandi: "अभी मंडी भाव उपलब्ध नहीं हैं। कृपया बाद में कोशिश करें।",
    noDet: "अभी तक कोई पत्ती की फोटो नहीं जाँची गई। चैट में फोटो भेजें।",
    useLoc: "मेरा स्थान पहचानें",
    setBtn: "सेट करें",
    savePin: "PIN सहेजें",
    pinPlaceholder: "पिन कोड",
    pinInvalid: "कृपया सही 6 अंकों का पिन कोड दर्ज करें।",
    pinSaved: "पिन कोड सहेजा गया:",
    calcCue: "लाभ जोड़ें →",
    calcTitle: "मंडी लाभ कैलकुलेटर",
    calcPinPrompt: "मंडी तक की दूरी निकालने के लिए अपना 6 अंकों का पिन कोड दर्ज करें।",
    calcPriceLbl: "मंडी भाव (₹/क्विंटल)",
    calcDistLbl: "अनुमानित दूरी (किमी)",
    calcWeightLbl: "फसल की मात्रा (क्विंटल)",
    calcRateLbl: "परिवहन खर्च (₹/किमी)",
    calcGrossLbl: "कुल बिक्री आय",
    calcTransLbl: "कुल परिवहन खर्च",
    calcNetLbl: "शुद्ध लाभ",
    calcEstimating: "पिन कोड से दूरी निकाली जा रही है...",
    calcRoutePrefix: "रूट:",
    selectState: "राज्य चुनें",
    selectCity: "शहर चुनें",
    detectingLoc: "स्थान पहचाना जा रहा है...",
    locNeeded: "अपने क्षेत्र का मौसम और मंडी भाव देखने के लिए ऊपर 'मेरा स्थान पहचानें' बटन दबाएँ।",
    locDenied: "स्थान की अनुमति अस्वीकार की गई। कृपया ब्राउज़र में लोकेशन चालू करें।",
    locUnsupported: "आपका ब्राउज़र स्थान पहचानने का समर्थन नहीं करता।",
    locSaved: "आपका स्थान:",
    loading: "लोड हो रहा है...",
    failed: "डैशबोर्ड लोड नहीं हो सका। कृपया दोबारा कोशिश करें।",
    statBest: "गेहूँ का सबसे अच्छा भाव", statRain: "आज बारिश की संभावना", statChecks: "पत्ती की जाँचें", statLow: "कम भरोसा",
  },
};

let lang = "en";
try { lang = localStorage.getItem("cropsage_lang") || "en"; } catch (_) {}
let model = null;                       // last /dashboard data
let isLoading = true;
let mandiLoading = false;
let mandiReqId = 0;
let lastCoords = null;                  // {lat, lon} when detected via browser geolocation
let selectedCrop = "Wheat";
let userPincode = "";
try { userPincode = localStorage.getItem("cropsage_pincode") || ""; } catch (_) {}
let savedLocation = null;
try {
  const rawLoc = localStorage.getItem("cropsage_location");
  if (rawLoc) savedLocation = JSON.parse(rawLoc);
  if (!savedLocation) {
    const lsState = localStorage.getItem("cropsage_state") || "";
    const lsCity = localStorage.getItem("cropsage_city") || "";
    if (lsState || lsCity) {
      savedLocation = {
        state: lsState,
        district: lsCity,
        display_name: [lsCity, lsState].filter(Boolean).join(", "),
        lat: null,
        lon: null,
      };
    }
  }
} catch (_) { savedLocation = null; }
if (savedLocation && savedLocation.lat != null && savedLocation.lon != null) {
  lastCoords = { lat: savedLocation.lat, lon: savedLocation.lon };
}

function persistLocation(loc) {
  if (!loc) return;
  savedLocation = {
    state: loc.state || "",
    district: loc.district || loc.city || "",
    display_name: loc.display_name || "",
    lat: loc.lat != null ? loc.lat : (lastCoords ? lastCoords.lat : null),
    lon: loc.lon != null ? loc.lon : (lastCoords ? lastCoords.lon : null),
  };
  try {
    localStorage.setItem("cropsage_location", JSON.stringify(savedLocation));
    if (savedLocation.state) localStorage.setItem("cropsage_state", savedLocation.state);
    if (savedLocation.district) localStorage.setItem("cropsage_city", savedLocation.district);
  } catch (_) {}
}
let activeMandi = null;
let distReqId = 0;

const $ = (id) => document.getElementById(id);
const t = (k) => T[lang][k];
const locale = () => (lang === "hi" ? "hi-IN" : "en-IN");
function setText(id, text) { const el = $(id); if (el) el.textContent = text; }

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function parseDate(d) {                 // "YYYY-MM-DD" or ISO timestamp -> Date (local), or null
  if (!d) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(d);
  const dt = m ? new Date(+m[1], +m[2] - 1, +m[3]) : new Date(d);
  return isNaN(dt) ? null : dt;
}
function fmtDate(d) {
  const dt = parseDate(d);
  return dt ? dt.toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" }) : esc(d || "-");
}
function fmtDay(d) {
  const dt = parseDate(d);
  return dt ? dt.toLocaleDateString(locale(), { weekday: "short", day: "numeric", month: "short" }) : esc(d || "-");
}
function money(n) { return typeof n === "number" ? "₹" + n.toLocaleString(locale()) : esc(n ?? "-"); }

/* ---------- icons ---------- */
const svg = (inner) => `<svg viewBox="0 0 24 24" aria-hidden="true">${inner}</svg>`;
const ICON_SUN = svg('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>');
const ICON_CLOUD = svg('<path d="M7 18a4 4 0 0 1-.5-8A5.5 5.5 0 0 1 17 11a3.5 3.5 0 0 1 .5 7z"/>');
const ICON_RAIN = svg('<path d="M7 15a4 4 0 0 1-.5-8A5.5 5.5 0 0 1 17 8a3.5 3.5 0 0 1 .5 7"/><path d="M8 18l-1 3M12 18l-1 3M16 18l-1 3"/>');
const ICON_LEAF = svg('<path d="M5 19C5 10 10 5 20 4c0 10-5 15-14 15z"/><path d="M5 19c3-5 6-8 10-10"/>');
const ICON_DROP_FILL = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 3C12 3 5 11 5 15a7 7 0 0 0 14 0C19 11 12 3 12 3z"/></svg>';
const ICON_LEAF_FILL = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 21C6 20 3 15 4 8c5 0 8 3 8 9z"/><path d="M12 21c6-1 9-6 8-13-5 0-8 3-8 9z" opacity=".6"/></svg>';
function wxIcon(rain) { return rain >= 50 ? ICON_RAIN : rain >= 20 ? ICON_CLOUD : ICON_SUN; }

/* ---------- renderers ---------- */
function staleNote(src) {
  return src.cached ? `<div class="stale">${esc(t("saved"))} ${fmtDate(src.as_of)}</div>` : "";
}
function heading(iconHtml, text) {
  return `<h2><span class="hico">${iconHtml}</span>${esc(text)}</h2>`;
}

function statTile(icon, val, label) {
  return `<div class="stat"><span class="ico">${icon}</span><div><div class="val">${val}</div><div class="lbl">${label}</div></div></div>`;
}
function renderStats(m) {
  const el = $("stats");
  if (!el) return;
  if (!m) { el.innerHTML = ""; return; }
  const mandi = m.mandi || {};
  const best = (mandi.prices || [])[0];
  const today = ((m.weather || {}).forecast || [])[0];
  const dets = m.detections || [];
  const low = dets.filter((d) => d.low_confidence).length;
  const cropDisp = cropLabelName(selectedCrop);
  const bestLabel = lang === "hi"
    ? `${cropDisp} का सबसे अच्छा भाव`
    : `Best ${cropDisp.toLowerCase()} price`;
  el.innerHTML =
    statTile("&#8377;", mandiLoading ? "..." : (best ? money(best.price_per_quintal) : "-"), best && !mandiLoading ? `${esc(bestLabel)} - ${esc(best.market)}` : esc(bestLabel)) +
    statTile(ICON_DROP_FILL, today ? `${esc(today.rain_chance)}%` : "-", esc(t("statRain"))) +
    statTile(ICON_LEAF_FILL, String(dets.length), low ? `${esc(t("statChecks"))} (${low} ${esc(t("statLow"))})` : esc(t("statChecks")));
}

function renderWeather(w) {
  const el = $("weather-card");
  if (!el) return;
  const title = w && w.location ? `${t("weather")} - ${w.location}` : t("weather");
  if (!w || !(w.forecast || []).length) {
    const msg = isLoading ? t("loading") : (model && model.location_needed ? t("locNeeded") : t("noWeather"));
    el.innerHTML = `${heading(ICON_CLOUD, t("weather"))}<p class="empty-note">${esc(msg)}</p>`;
    return;
  }
  const days = w.forecast.map((f) => `
    <div class="day ${f.rain_chance >= 50 ? "wet" : ""}">
      <div class="dtop"><div class="d">${fmtDay(f.date)}</div><span class="wx">${wxIcon(f.rain_chance)}</span></div>
      <div class="temp">${esc(f.temp_max)}° / ${esc(f.temp_min)}°C</div>
      <div class="meta">${esc(t("rain"))}: ${esc(f.rain_chance)}%</div>
      <div class="meta">${esc(t("wind"))}: ${esc(f.wind_kmh)} km/h</div>
    </div>`).join("");
  el.innerHTML = `
    ${heading(ICON_CLOUD, title)}
    <p class="stamp">${esc(t("updated"))}: ${fmtDate(w.as_of)}</p>
    ${staleNote(w)}
    <div class="days">${days}</div>
    <div class="advice">
      ${w.spray_advice ? `<p><strong>${esc(t("spray"))}</strong>${esc(w.spray_advice)}</p>` : ""}
      ${w.irrigation_advice ? `<p><strong>${esc(t("irrigation"))}</strong>${esc(w.irrigation_advice)}</p>` : ""}
    </div>`;
}

function ensureSkeletonStyles() {
  if (document.getElementById("cropsage-skeleton-css")) return;
  const style = document.createElement("style");
  style.id = "cropsage-skeleton-css";
  style.textContent = `
    @keyframes csShimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
    .cs-skel {
      display: block; height: 14px; border-radius: 7px; margin: 10px 0;
      background: linear-gradient(90deg, #edf2e8 25%, #e1ead9 50%, #edf2e8 75%);
      background-size: 200% 100%; animation: csShimmer 1.3s ease-in-out infinite;
    }
    .cs-skel.sm { width: 42%; height: 12px; }
    .cs-skel.md { width: 70%; }
    .cs-skel.lg { width: 100%; height: 34px; border-radius: 10px; }
  `;
  document.head.appendChild(style);
}

function mandiSkeletonHtml() {
  return `<div aria-busy="true" aria-label="Loading mandi prices">
    <span class="cs-skel sm"></span>
    <span class="cs-skel lg"></span>
    <span class="cs-skel lg"></span>
    <span class="cs-skel lg"></span>
    <span class="cs-skel lg"></span>
  </div>`;
}

function cropLabelName(crop) {
  if (lang === "hi" && window.INDIA_CROPS_HI && window.INDIA_CROPS_HI[crop]) {
    return window.INDIA_CROPS_HI[crop];
  }
  return crop;
}

function cropPickerHtml() {
  const crops = window.INDIA_CROPS || ["Wheat", "Rice", "Potato", "Tomato", "Onion"];
  const opts = crops.map((c) => `<option value="${esc(c)}"${c === selectedCrop ? " selected" : ""}>${esc(cropLabelName(c))}</option>`).join("");
  return `<div style="margin:.4rem 0 .6rem;display:flex;align-items:center;gap:.5rem;flex-wrap:wrap">
    <label for="mandi-crop-select" style="font-size:.86rem;font-weight:600;color:#3a4a35">${esc(t("cropLabel"))}</label>
    <select id="mandi-crop-select" style="padding:.35rem .65rem;border:1px solid #cdd8c6;border-radius:999px;background:#fff;font:inherit;font-size:.86rem"${mandiLoading ? " disabled" : ""}>${opts}</select>
  </div>`;
}

function bindCropPicker() {
  const sel = $("mandi-crop-select");
  if (!sel) return;
  sel.addEventListener("change", () => {
    selectedCrop = sel.value || "Wheat";
    loadMandiOnly();
  });
}

async function loadMandiOnly() {
  if (!hasActiveLocation()) {
    mandiLoading = false;
    renderMandi(null);
    return;
  }
  const reqId = ++mandiReqId;
  mandiLoading = true;
  renderMandi(null);

  try {
    let url = "/dashboard/mandi?crop=" + encodeURIComponent(selectedCrop);
    if (model && model.location) {
      if (model.location.state) url += "&state=" + encodeURIComponent(model.location.state);
      if (model.location.district) url += "&district=" + encodeURIComponent(model.location.district);
    }
    const res = await fetch(url, { credentials: "same-origin" });
    if (res.status === 401) { window.location.href = "login.html"; return; }
    const body = await res.json().catch(() => ({}));
    if (reqId !== mandiReqId) return; // stale response from an earlier crop selection
    if (!res.ok || body.ok === false) throw new Error(body.error || t("failed"));
    if (!model) model = { weather: null, mandi: null, detections: [] };
    model.mandi = body.data ? body.data.mandi : null;
    model.location_needed = body.data ? !!body.data.location_needed : model.location_needed;
  } catch (_) {
    if (reqId !== mandiReqId) return;
    if (model) model.mandi = null;
  } finally {
    if (reqId === mandiReqId) {
      mandiLoading = false;
      renderStats(model);
      renderMandi(model && model.mandi);
    }
  }
}

function hasActiveLocation() {
  return Boolean(
    model &&
    !model.location_needed &&
    model.location &&
    (model.location.state || model.location.district)
  );
}

function renderMandi(m) {
  const el = $("mandi-card");
  if (!el) return;
  ensureSkeletonStyles();
  const rupee = "&#8377;";
  if (isLoading) {
    el.innerHTML = `${heading(rupee, t("mandi"))}${mandiSkeletonHtml()}`;
    return;
  }
  if (!hasActiveLocation()) {
    el.innerHTML = `${heading(rupee, t("mandi"))}<p class="empty-note">${esc(t("locNeeded"))}</p>`;
    return;
  }
  if (mandiLoading) {
    el.innerHTML = `${heading(rupee, `${t("mandi")} - ${selectedCrop}`)}${cropPickerHtml()}${mandiSkeletonHtml()}`;
    bindCropPicker();
    return;
  }
  if (!m || !(m.prices || []).length) {
    el.innerHTML = `${heading(rupee, `${t("mandi")} - ${selectedCrop}`)}${cropPickerHtml()}<p class="empty-note">${esc(t("noMandi"))}</p>`;
    bindCropPicker();
    return;
  }
  const vals = m.prices.map((p) => p.price_per_quintal).filter((n) => typeof n === "number");
  const max = Math.max(...vals), min = Math.min(...vals);
  const pct = (v) => (vals.length > 1 && max > min ? 35 + 65 * ((v - min) / (max - min)) : 100);
  const rows = m.prices.map((p, idx) => {
    const isBest = idx === 0 && p.market === m.best_market;
    const priceNum = typeof p.price_per_quintal === "number" ? p.price_per_quintal : 0;
    return `
    <tr class="mandi-row-click ${isBest ? "best" : ""}" data-mandi="${esc(p.market)}" data-price="${priceNum}" data-crop="${esc(m.commodity || selectedCrop)}" data-date="${esc(p.date || "")}" role="button" tabindex="0">
      <td>${esc(p.market)}${isBest ? ` <span class="pill">${esc(t("best"))}</span>` : ""} <span class="calc-cue">${esc(t("calcCue"))}</span></td>
      <td>${money(p.price_per_quintal)}</td>
      <td class="barcell"><span class="bar" style="width:${pct(p.price_per_quintal).toFixed(0)}%"></span></td>
      <td>${fmtDate(p.date)}</td>
    </tr>`;
  }).join("");
  el.innerHTML = `
    ${heading(rupee, m.commodity ? `${t("mandi")} - ${cropLabelName(m.commodity)}` : t("mandi"))}
    ${cropPickerHtml()}
    <p class="stamp">${esc(t("updated"))}: ${fmtDate(m.as_of)}</p>
    ${staleNote(m)}
    <div class="table-wrap"><table>
      <thead><tr><th>${esc(t("market"))}</th><th>${esc(t("price"))}</th><th></th><th>${esc(t("date"))}</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div>`;
  bindCropPicker();
  el.querySelectorAll(".mandi-row-click").forEach((tr) => {
    const open = () => openProfitCalculator({
      market: tr.dataset.mandi,
      price: parseFloat(tr.dataset.price) || 0,
      crop: tr.dataset.crop || selectedCrop,
      district: (model && model.location && model.location.district) || "",
    });
    tr.addEventListener("click", open);
    tr.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); }
    });
  });
}

function renderDetections(list) {
  const el = $("detections-card");
  if (!el) return;
  if (!list || !list.length) {
    el.innerHTML = `${heading(ICON_LEAF, t("detections"))}<p class="empty-note">${esc(isLoading ? t("loading") : t("noDet"))}</p>`;
    return;
  }
  const rows = list.map((d) => {
    const has = typeof d.confidence === "number";
    const pct = has ? Math.round(d.confidence * 100) : null;
    return `<tr>
      <td>${esc(d.crop || "-")}</td>
      <td>${esc(d.disease || "-")}</td>
      <td>${has ? `<span class="mini ${d.low_confidence ? "low" : ""}"><span style="width:${pct}%"></span></span>` : ""}<span class="pill ${d.low_confidence ? "low" : ""}">${has ? pct + "%" : "-"}</span>${d.low_confidence ? " " + esc(t("low")) : ""}</td>
      <td>${fmtDate(d.created_at)}</td>
    </tr>`;
  }).join("");
  el.innerHTML = `
    ${heading(ICON_LEAF, t("detections"))}
    <div class="table-wrap"><table>
      <thead><tr><th>${esc(t("crop"))}</th><th>${esc(t("disease"))}</th><th>${esc(t("confidence"))}</th><th>${esc(t("checked"))}</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div>`;
}

function renderAll() {
  document.documentElement.lang = lang;
  setText("nav-chat-label", t("chat"));
  setText("nav-dash-label", t("dashboard"));
  setText("logout-label", t("logout"));
  setText("use-location-label", t("useLoc"));
  setText("manual-city-btn", t("setBtn"));
  setText("pin-save-btn", t("savePin"));
  const pinIn = $("pin-input"); if (pinIn) pinIn.placeholder = t("pinPlaceholder");
  setText("calc-title", t("calcTitle"));
  setText("calc-pin-msg", t("calcPinPrompt"));
  setText("calc-price-lbl", t("calcPriceLbl"));
  setText("calc-dist-lbl", t("calcDistLbl"));
  setText("calc-weight-lbl", t("calcWeightLbl"));
  setText("calc-rate-lbl", t("calcRateLbl"));
  setText("calc-gross-lbl", t("calcGrossLbl"));
  setText("calc-trans-lbl", t("calcTransLbl"));
  setText("calc-net-lbl", t("calcNetLbl"));
  refreshLocationLabels();
  setText("title", t("title"));
  if (model && model.location && model.location.display_name) {
    setText("location-status", `${t("locSaved")} ${formatLocationDisplay(model.location)}`);
  }
  syncLocationDropdowns();
  const name = model && model.user && model.user.name ? ` - ${t("hello")}, ${model.user.name}` : "";
  setText("subtitle", t("subtitle") + name);
  document.querySelectorAll(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  renderStats(model);
  renderWeather(model && model.weather);
  renderMandi(model && model.mandi);
  renderDetections(model && model.detections);
}

/* ---------- data ---------- */
async function load() {
  isLoading = true;
  renderAll();
  try {
    let url = "/dashboard?language=" + encodeURIComponent(lang) + "&crop=" + encodeURIComponent(selectedCrop);
    if (lastCoords) {
      url += "&lat=" + encodeURIComponent(lastCoords.lat) + "&lon=" + encodeURIComponent(lastCoords.lon);
    } else if (savedLocation) {
      if (savedLocation.district) url += "&location=" + encodeURIComponent(savedLocation.district);
      if (savedLocation.state) url += "&state=" + encodeURIComponent(savedLocation.state);
    }
    const res = await fetch(url, { credentials: "same-origin" });
    if (res.status === 401) { window.location.href = "login.html"; return; }
    const body = await res.json().catch(() => ({}));
    if (!res.ok || body.ok === false) throw new Error(body.error || t("failed"));
    model = body.data;
    if (model && !model.location_needed && model.location && (model.location.state || model.location.district)) {
      persistLocation(model.location);
    }
  } catch (e) {
    isLoading = false;
    model = { weather: null, mandi: null, detections: [] };
    renderAll();
    setText("subtitle", e.message || t("failed"));
    return;
  }
  isLoading = false;
  renderAll();
}

function detectLocation() {
  if (!navigator.geolocation) {
    setText("location-status", t("locUnsupported"));
    return;
  }
  const btn = $("use-location-btn");
  if (btn) btn.disabled = true;
  setText("use-location-label", t("detectingLoc"));
  setText("location-status", t("detectingLoc"));

  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      const lat = pos.coords.latitude;
      const lon = pos.coords.longitude;
      lastCoords = { lat, lon };
      try {
        const res = await fetch("/dashboard/location", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ lat, lon }),
        });
        const body = await res.json().catch(() => ({}));
        if (res.ok && body.ok && body.data) {
          persistLocation({ ...body.data, lat, lon });
          if (body.data.display_name) {
            setText("location-status", `${t("locSaved")} ${formatLocationDisplay(body.data)}`);
          }
        }
      } catch (_) {}
      if (btn) btn.disabled = false;
      setText("use-location-label", t("useLoc"));
      load();
    },
    () => {
      if (btn) btn.disabled = false;
      setText("use-location-label", t("useLoc"));
      setText("location-status", t("locDenied"));
    },
    { enableHighAccuracy: true, timeout: 10000 }
  );
}

function doLogout() {
  if (typeof window.logout === "function") return window.logout();          // from auth.js
  fetch("/auth/logout", { method: "POST", credentials: "same-origin" }).catch(() => {}).then(() => { window.location.href = "login.html"; });
}

function stateLabelName(st) {
  if (lang === "hi" && window.INDIA_STATES_HI && window.INDIA_STATES_HI[st]) {
    return window.INDIA_STATES_HI[st];
  }
  return st;
}

function cityLabelName(city) {
  if (lang === "hi" && window.INDIA_CITIES_HI && window.INDIA_CITIES_HI[city]) {
    return window.INDIA_CITIES_HI[city];
  }
  return city;
}

function formatLocationDisplay(loc) {
  if (!loc) return "";
  if (lang === "hi") {
    const parts = [];
    if (loc.district) parts.push(cityLabelName(loc.district));
    if (loc.state) parts.push(stateLabelName(loc.state));
    if (parts.length) return parts.join(", ");
  }
  return loc.display_name || "";
}

function refreshLocationLabels() {
  const stSel = $("select-state");
  if (stSel) {
    Array.from(stSel.options).forEach((opt) => {
      opt.textContent = opt.value ? stateLabelName(opt.value) : t("selectState");
    });
  }
  const ctSel = $("select-city");
  if (ctSel) {
    Array.from(ctSel.options).forEach((opt) => {
      opt.textContent = opt.value ? cityLabelName(opt.value) : t("selectCity");
    });
  }
}

function populateStates() {
  const stateSel = $("select-state");
  const citySel = $("select-city");
  const data = window.INDIA_LOCATIONS || {};
  if (!stateSel || !citySel) return;

  Object.keys(data).sort().forEach((st) => {
    const opt = document.createElement("option");
    opt.value = st;
    opt.textContent = stateLabelName(st);
    stateSel.appendChild(opt);
  });

  stateSel.addEventListener("change", () => {
    populateCities(stateSel.value, "");
  });
}

function populateCities(stateName, selectedCity) {
  const citySel = $("select-city");
  if (!citySel) return;
  const cities = (window.INDIA_LOCATIONS || {})[stateName] || [];
  citySel.innerHTML = `<option value="">${esc(t("selectCity"))}</option>`;
  cities.forEach((city) => {
    const opt = document.createElement("option");
    opt.value = city;
    opt.textContent = cityLabelName(city);
    if (selectedCity && city.toLowerCase() === selectedCity.toLowerCase()) opt.selected = true;
    citySel.appendChild(opt);
  });
  citySel.disabled = cities.length === 0;
}

function syncLocationDropdowns() {
  const loc = (model && model.location && model.location.state) ? model.location : savedLocation;
  if (!loc) return;
  const stateSel = $("select-state");
  if (!stateSel || !loc.state) return;
  const st = loc.state;
  if ((window.INDIA_LOCATIONS || {})[st]) {
    stateSel.value = st;
    populateCities(st, loc.district || loc.city || "");
  }
}

function savePincode(raw) {
  const pin = String(raw || "").trim();
  if (!/^\d{6}$/.test(pin)) {
    setText("location-status", t("pinInvalid"));
    return false;
  }
  userPincode = pin;
  try { localStorage.setItem("cropsage_pincode", pin); } catch (_) {}
  if ($("pin-input")) $("pin-input").value = pin;
  if ($("calc-pin-input")) $("calc-pin-input").value = pin;
  setText("location-status", `${t("pinSaved")} ${pin}`);
  return true;
}

function updateProfitTotals() {
  const price = parseFloat($("calc-price").value) || 0;
  const dist = Math.max(0, parseFloat($("calc-distance").value) || 0);
  const weight = Math.max(0, parseFloat($("calc-weight").value) || 0);
  const rate = Math.max(0, parseFloat($("calc-rate").value) || 0);

  const gross = Math.round(price * weight * 100) / 100;
  const transport = Math.round(dist * rate * 100) / 100;
  const net = Math.round((gross - transport) * 100) / 100;

  setText("calc-gross", money(gross));
  setText("calc-trans", money(transport));
  const netEl = $("calc-net");
  const wrap = $("calc-net-wrap");
  if (netEl) netEl.textContent = (net < 0 ? "-₹" + Math.abs(net).toLocaleString(locale()) : money(net));
  if (wrap) {
    wrap.classList.toggle("pos", net >= 0);
    wrap.classList.toggle("neg", net < 0);
  }
}

async function fetchDistanceForActiveMandi() {
  if (!activeMandi) return;
  const noteEl = $("calc-dist-note");
  const promptEl = $("calc-pin-prompt");
  if (!/^\d{6}$/.test(userPincode)) {
    if (promptEl) promptEl.classList.remove("hidden");
    if (noteEl) { noteEl.className = "calc-note"; noteEl.textContent = ""; }
    return;
  }
  if (promptEl) promptEl.classList.add("hidden");
  if (noteEl) { noteEl.className = "calc-note"; noteEl.textContent = t("calcEstimating"); }

  const myReq = ++distReqId;
  try {
    const url =
      "/dashboard/distance?pincode=" + encodeURIComponent(userPincode) +
      "&mandi=" + encodeURIComponent(activeMandi.market) +
      "&district=" + encodeURIComponent(activeMandi.district || "");
    const res = await fetch(url, { credentials: "same-origin" });
    const body = await res.json().catch(() => ({}));
    if (myReq !== distReqId) return;
    if (body.ok && typeof body.distance_km === "number") {
      $("calc-distance").value = String(body.distance_km);
      if (noteEl) {
        noteEl.className = "calc-note";
        noteEl.textContent = `${t("calcRoutePrefix")} ${body.origin || userPincode} → ${body.destination || activeMandi.market} (×1.25 road factor)`;
      }
    } else {
      if (noteEl) {
        noteEl.className = "calc-note err";
        noteEl.textContent = body.error || "Could not estimate distance automatically; please enter km manually.";
      }
    }
  } catch (_) {
    if (myReq !== distReqId) return;
    if (noteEl) {
      noteEl.className = "calc-note err";
      noteEl.textContent = "Could not estimate distance automatically; please enter km manually.";
    }
  }
  updateProfitTotals();
}

function openProfitCalculator(info) {
  activeMandi = info;
  setText("calc-mandi-name", info.market);
  setText("calc-crop-label", `${t("cropLabel")} ${cropLabelName(info.crop)}`);
  $("calc-price").value = info.price;
  $("calc-distance").value = "0";
  if ($("calc-weight") && !$("calc-weight").value) $("calc-weight").value = "10";
  if ($("calc-rate") && !$("calc-rate").value) $("calc-rate").value = "18";

  const drawer = $("calc-drawer");
  const backdrop = $("calc-backdrop");
  if (drawer) { drawer.classList.add("open"); drawer.setAttribute("aria-hidden", "false"); }
  if (backdrop) { backdrop.classList.add("open"); backdrop.setAttribute("aria-hidden", "false"); }

  updateProfitTotals();
  fetchDistanceForActiveMandi();
}

function closeProfitCalculator() {
  const drawer = $("calc-drawer");
  const backdrop = $("calc-backdrop");
  if (drawer) { drawer.classList.remove("open"); drawer.setAttribute("aria-hidden", "true"); }
  if (backdrop) { backdrop.classList.remove("open"); backdrop.setAttribute("aria-hidden", "true"); }
}

function init() {
  $("logout").addEventListener("click", doLogout);
  populateStates();
  syncLocationDropdowns();
  if ($("pin-input") && userPincode) $("pin-input").value = userPincode;
  const pinForm = $("pin-form");
  if (pinForm) {
    pinForm.addEventListener("submit", (e) => {
      e.preventDefault();
      if (savePincode($("pin-input").value) && activeMandi) {
        fetchDistanceForActiveMandi();
      }
    });
  }
  const calcPinSave = $("calc-pin-save");
  if (calcPinSave) {
    calcPinSave.addEventListener("click", () => {
      if (savePincode($("calc-pin-input").value)) {
        fetchDistanceForActiveMandi();
      }
    });
  }
  ["calc-distance", "calc-weight", "calc-rate"].forEach((id) => {
    const el = $(id);
    if (el) el.addEventListener("input", updateProfitTotals);
  });
  if ($("calc-close")) $("calc-close").addEventListener("click", closeProfitCalculator);
  if ($("calc-backdrop")) $("calc-backdrop").addEventListener("click", closeProfitCalculator);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeProfitCalculator();
  });
  const locBtn = $("use-location-btn");
  if (locBtn) locBtn.addEventListener("click", detectLocation);
  const manualForm = $("manual-location-form");
  if (manualForm) {
    manualForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const state = ($("select-state").value || "").trim();
      const city = ($("select-city").value || "").trim();
      if (!state || !city) return;
      persistLocation({ state, district: city, display_name: `${city}, ${state}` });
      try {
        localStorage.setItem("cropsage_state", state);
        localStorage.setItem("cropsage_city", city);
      } catch (_) {}
      const btn = $("manual-city-btn");
      if (btn) btn.disabled = true;
      setText("location-status", t("detectingLoc"));
      try {
        const res = await fetch("/dashboard/location", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ state, city }),
        });
        const body = await res.json().catch(() => ({}));
        if (res.ok && body.ok && body.data) {
          lastCoords = body.data.lat != null && body.data.lon != null
            ? { lat: body.data.lat, lon: body.data.lon }
            : null;
          persistLocation(body.data);
          setText("location-status", `${t("locSaved")} ${formatLocationDisplay(body.data)}`);
        }
      } catch (_) {}
      if (btn) btn.disabled = false;
      load();
    });
  }
  document.querySelectorAll(".lang button").forEach((b) =>
    b.addEventListener("click", () => {
      lang = b.dataset.lang;
      try { localStorage.setItem("cropsage_lang", lang); } catch (_) {}
      load();                                          // refetch so advice text comes back in the new language
    }));
  load();
}

// start now if the page is already parsed (e.g. when this file was loaded by the fallback), else wait
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
})();
