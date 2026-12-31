/* app.js - chat + leaf photo upload for index.html.
 *
 * Backend contract (agree the exact shapes with Trisha / Vaibhav):
 *   every response: {"ok": bool, "data": ..., "error": str|null}
 *   GET  /history  -> data: {detections: [...], recommendations: [...]}   (401 => not signed in)
 *   POST /chat     JSON {message, language}                -> data: REPLY
 *   POST /upload   multipart {file, message, language}     -> data: REPLY
 *   REPLY = {reply: str, detection?: {crop, disease, confidence, low_confidence}, sources?: [{title, url}]}
 *
 * The HTML already contains English labels, so the page is readable even if this script fails.
 * This script only swaps labels when the language changes, and skips any element that is missing.
 */
const MAX_BYTES = 5 * 1024 * 1024;           // 5 MB (the server enforces its own limit too)
const ALLOWED_TYPES = ["image/jpeg", "image/png"];
const LOW_CONFIDENCE = 0.70;

const T = {
  en: {
    logout: "Sign out", chat: "Chat", dashboard: "Dashboard", attach: "Add leaf photo", send: "Send", remove: "Remove",
    placeholder: "Ask about your crop, weather, or prices...",
    hint: "JPG or PNG, up to 5 MB. Press Enter to send, Shift+Enter for a new line.",
    chip: "Personalized farming",
    emptyTitle: "Start with a leaf photo or a question",
    emptyText: "Add a clear photo of one tomato or potato leaf, or ask about spraying, irrigation or mandi prices.",
    sug1t: "Check a leaf photo", sug1d: "Upload a clear photo of one leaf",
    sug2t: "Spraying advice", sug2d: "Is it a good day to spray?", sug2q: "Is it a good day to spray?",
    sug3t: "Mandi prices", sug3d: "Compare wheat prices nearby", sug3q: "What is the wheat price in nearby mandis?",
    thinking: "Checking...", confidence: "Confidence",
    lowWarn: "Low confidence. Please show this to a local agriculture expert before treating.",
    sources: "Sources", badType: "Please choose a JPG or PNG photo.",
    tooBig: "That photo is over 5 MB. Please choose a smaller one.",
    failed: "Something went wrong. Please try again.", photoSent: "Leaf photo",
  },
  hi: {
    logout: "साइन आउट", chat: "चैट", dashboard: "डैशबोर्ड", attach: "पत्ती की फोटो जोड़ें", send: "भेजें", remove: "हटाएँ",
    placeholder: "अपनी फसल, मौसम या भाव के बारे में पूछें...",
    hint: "JPG या PNG, अधिकतम 5 MB। भेजने के लिए Enter दबाएँ।",
    chip: "व्यक्तिगत खेती",
    emptyTitle: "पत्ती की फोटो या सवाल से शुरू करें",
    emptyText: "टमाटर या आलू की एक पत्ती की साफ फोटो जोड़ें, या छिड़काव, सिंचाई या मंडी भाव के बारे में पूछें।",
    sug1t: "पत्ती की फोटो जाँचें", sug1d: "एक पत्ती की साफ फोटो भेजें",
    sug2t: "छिड़काव की सलाह", sug2d: "क्या आज छिड़काव ठीक रहेगा?", sug2q: "क्या आज छिड़काव करना ठीक रहेगा?",
    sug3t: "मंडी भाव", sug3d: "आसपास गेहूँ के भाव की तुलना", sug3q: "आसपास की मंडियों में गेहूँ का भाव क्या है?",
    thinking: "जाँच हो रही है...", confidence: "भरोसा",
    lowWarn: "भरोसा कम है। उपचार से पहले कृपया स्थानीय कृषि विशेषज्ञ को दिखाएँ।",
    sources: "स्रोत", badType: "कृपया JPG या PNG फोटो चुनें।",
    tooBig: "फोटो 5 MB से बड़ी है। कृपया छोटी फोटो चुनें।",
    failed: "कुछ गड़बड़ हुई। कृपया दोबारा कोशिश करें।", photoSent: "पत्ती की फोटो",
  },
};

let lang = localStorage.getItem("cropsage_lang") || "en";
let pendingFile = null;
let busy = false;

const $ = (id) => document.getElementById(id);
const t = (k) => T[lang][k];
function setText(id, text) { const el = $(id); if (el) el.textContent = text; }   // safe if the element is missing

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function safeUrl(u) { return /^https?:\/\//i.test(u || "") ? u : "#"; }

/* ---------- language / labels ---------- */
function applyLang() {
  document.documentElement.lang = lang;
  const labels = {
    "logout-label": "logout", "nav-chat-label": "chat", "nav-dash-label": "dashboard", "attach-label": "attach",
    "send-label": "send", "remove-file": "remove", hint: "hint", "empty-chip": "chip", "empty-title": "emptyTitle",
    "empty-text": "emptyText", "sug1-t": "sug1t", "sug1-d": "sug1d", "sug2-t": "sug2t", "sug2-d": "sug2d",
    "sug3-t": "sug3t", "sug3-d": "sug3d",
  };
  Object.entries(labels).forEach(([id, key]) => setText(id, t(key)));
  const input = $("input"); if (input) input.placeholder = t("placeholder");
  document.querySelectorAll(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
}

/* ---------- rendering ---------- */
function hideEmpty() { const e = $("empty"); if (e) e.classList.add("hidden"); }
function scrollDown() { const c = $("chat"); if (c) c.scrollTop = c.scrollHeight; }

function addUserMessage(text, imgUrl) {
  hideEmpty();
  const div = document.createElement("div");
  div.className = "msg user";
  div.innerHTML = (imgUrl ? `<img class="thumb" src="${imgUrl}" alt="${esc(t("photoSent"))}">` : "") + esc(text);
  $("messages").appendChild(div);
  scrollDown();
}

function detectionHtml(d) {
  if (!d) return "";

  const conf = typeof d.confidence === "number" ? d.confidence : null;
  const low = d.low_confidence ?? (conf !== null && conf < LOW_CONFIDENCE);
  const pct = conf !== null ? Math.round(conf * 100) : null;
  const label = [d.crop, d.disease].filter(Boolean).join(" - ");

  const detectionId = Number(d.detection_id);
  const imageUrl = Number.isInteger(detectionId) && detectionId > 0
    ? `/detection/${detectionId}/image`
    : null;

  return `<div class="detect">
    ${imageUrl ? `
      <img
        class="detection-history-image"
        data-image-url="${imageUrl}"
        alt="Uploaded crop image"
        style="display:block;width:100%;max-width:260px;height:160px;object-fit:cover;border-radius:10px;margin-bottom:12px;"
      >
    ` : ""}
    <div class="name">${esc(label)}</div>
    ${pct !== null ? `<div class="meter ${low ? "low" : ""}"><span style="width:${pct}%"></span></div>
    <div>${esc(t("confidence"))}: ${pct}%</div>` : ""}
    ${low ? `<div class="warn">${esc(t("lowWarn"))}</div>` : ""}
  </div>`;
}

async function loadDetectionImages(container) {
  const token = sessionStorage.getItem("cropsage_access_token");

  if (!token) return;

  const images = container.querySelectorAll(".detection-history-image");

  for (const img of images) {
    try {
      const response = await fetch(img.dataset.imageUrl, {
        headers: {
          Authorization: `Bearer ${token}`
        }
      });

      if (!response.ok) {
        throw new Error(`Image request failed: ${response.status}`);
      }

      const blob = await response.blob();
      img.src = URL.createObjectURL(blob);

    } catch (error) {
      console.error("Could not load detection image:", error);
      img.alt = "Image unavailable";
      img.style.display = "none";
    }
  }
}

function sourcesHtml(list) {
  if (!list || !list.length) return "";
  return `<div class="sources"><strong>${esc(t("sources"))}</strong>` +
    list.map((s) => `<a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener noreferrer">${esc(s.title || s.url)}</a>`).join("") +
    `</div>`;
}

function addTyping() {
  const div = document.createElement("div");
  div.className = "msg bot typing";
  div.textContent = "CropSage is thinking...";
  $("messages").appendChild(div);

  scrollDown();
  return div;
}

function addBotMessage(data, { error = false } = {}) {
  hideEmpty();

  const div = document.createElement("div");
  div.className = "msg bot" + (error ? " error" : "");

  const msg = typeof data === "string"
    ? { reply: data }
    : (data || {});

  const reply = msg.reply || msg.answer || msg.message || t("failed");

  let renderedReply;

  if (window.marked && window.DOMPurify) {
    const html = window.marked.parse(String(reply));
    renderedReply = window.DOMPurify.sanitize(html);
  } else {
    renderedReply = esc(reply);
  }

  div.innerHTML = error
    ? esc(reply)
    : detectionHtml(msg.detection)
      + renderedReply
      + sourcesHtml(msg.sources);

    $("messages").appendChild(div);

    loadDetectionImages(div);

    scrollDown();

    return div;
}

/* ---------- file selection ---------- */
function setFile(file) {
  if (file) {
    if (!ALLOWED_TYPES.includes(file.type)) return addBotMessage(t("badType"), { error: true });
    if (file.size > MAX_BYTES) return addBotMessage(t("tooBig"), { error: true });
  }
  if (pendingFile) URL.revokeObjectURL($("preview-img").src);
  pendingFile = file || null;
  $("preview").classList.toggle("hidden", !pendingFile);
  if (pendingFile) {
    $("preview-img").src = URL.createObjectURL(pendingFile);
    $("preview-name").textContent = pendingFile.name;
  } else {
    $("file").value = "";
  }
}

/* ---------- API ---------- */
async function api(path, options = {}) {
  const token = sessionStorage.getItem("cropsage_access_token");
  if (!token) {
    window.location.href = "login.html";
    throw new Error("unauthorised");
  }

  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);

  const res = await fetch(path, { ...options, headers });
  if (res.status === 401) {
    sessionStorage.removeItem("cropsage_access_token");
    sessionStorage.removeItem("cropsage_user");
    window.location.href = "login.html";
    throw new Error("unauthorised");
  }

  const body = await res.json().catch(() => ({}));
  if (!res.ok || body.ok === false) {
    throw new Error(body.detail || body.error || t("failed"));
  }
  return body.data ?? body;
}

async function send(forcedText) {
  if (busy) return;
  const text = (typeof forcedText === "string" ? forcedText : $("input").value).trim();
  if (!text && !pendingFile) return;

  busy = true; $("send").disabled = true;
  const file = pendingFile;
  const imgUrl = file ? URL.createObjectURL(file) : null;
  addUserMessage(text || t("photoSent"), imgUrl);
  $("input").value = ""; autoGrow();
  setFile(null);
  const typing = addTyping();
  let detectionId = null;
    try {
    if (file) {
      const form = new FormData();
      form.append("image", file);

      const upload = await api("/detection/upload", {
        method: "POST",
        body: form
      });

      detectionId = upload.detection_id;
      const prediction = upload.disease_prediction;

      addBotMessage({
      reply: "Photo uploaded and prediction completed.",
      detection: prediction ? {
        detection_id: upload.detection_id,
        crop: prediction.crop,
        disease: prediction.disease,
        confidence: prediction.confidence,
        low_confidence: prediction.is_uncertain
      } : null
    });
    }

    if (text) {
      const data = await api("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: text,
          language: lang,
	  detection_id: detectionId
        })
      });

      addBotMessage({
        reply: data.answer || data.message || "No response available yet."
      });
    }
  } catch (e) {
    if (e.message !== "unauthorised") {
      addBotMessage(e.message || t("failed"), { error: true });
    }
  } finally {
    typing.remove();
    busy = false;
    $("send").disabled = false;
    $("input").focus();
  }
}

/* ---------- history ---------- */
async function loadHistory() {
  try {
    const chats = await api("/chat/history");

    for (const chat of [...chats].reverse()) {
      addUserMessage(chat.question);
      if (chat.answer) {
        addBotMessage({ reply: chat.answer });
      }
    }

    const detections = await api("/detection/history");
    for (const d of [...detections].reverse()) {
      // Skip older records without a prediction
      if (!d.crop_name || !d.disease_name ||
          d.confidence == null) {
        continue;
      }

      const confidence = Number(d.confidence);

      if (!Number.isFinite(confidence)) {
        continue;
      }

      addBotMessage({
        reply: "Previous disease prediction",
        detection: {
          detection_id: d.detection_id,
          crop: d.crop_name,
          disease: d.disease_name,
          confidence: confidence,
          low_confidence: confidence < LOW_CONFIDENCE,
          image_url: `/detection/${d.detection_id}/image`
        }
      });
    }
  } catch (e) {
    if (e.message !== "unauthorised") {
      console.error("Could not load detection history:", e);
    }
  }
}


function autoGrow() {
  const el = $("input");
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 140) + "px";
}

/* ---------- init ---------- */
document.addEventListener("DOMContentLoaded", () => {
  applyLang();
  $("logout").addEventListener("click", logout);               // from auth.js
  $("attach").addEventListener("click", () => $("file").click());
  $("file").addEventListener("change", (e) => setFile(e.target.files[0]));
  $("remove-file").addEventListener("click", () => setFile(null));
  $("send").addEventListener("click", () => send());
  $("input").addEventListener("input", autoGrow);
  $("input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
  });
  document.querySelectorAll(".lang button").forEach((b) =>
    b.addEventListener("click", () => {
      lang = b.dataset.lang;
      localStorage.setItem("cropsage_lang", lang);
      applyLang();
    }));

  // suggestion cards on the empty screen
  document.querySelectorAll(".suggest button").forEach((b) =>
    b.addEventListener("click", () => {
      if (b.dataset.act === "photo") $("file").click();
      else if (b.dataset.act === "spray") send(t("sug2q"));
      else if (b.dataset.act === "price") send(t("sug3q"));
    }));

  // drag a photo anywhere on the chat to attach it
  const chat = $("chat");
  ["dragenter", "dragover"].forEach((ev) => chat.addEventListener(ev, (e) => { e.preventDefault(); chat.classList.add("drag"); }));
  ["dragleave", "drop"].forEach((ev) => chat.addEventListener(ev, (e) => { e.preventDefault(); chat.classList.remove("drag"); }));
  chat.addEventListener("drop", (e) => { const f = e.dataTransfer && e.dataTransfer.files[0]; if (f) setFile(f); });

  loadHistory();
});
