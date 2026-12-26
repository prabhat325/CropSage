/* tools.js - Direct UI for all CropSage MCP server tools and AI agent nodes. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);

  async function api(path, options = {}) {
    const res = await fetch(path, { credentials: "same-origin", ...options });
    if (res.status === 401) {
      window.location.href = "login.html";
      throw new Error("unauthorised");
    }
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      const detail = typeof body.detail === "string" ? body.detail : "";
      throw new Error(body.error || detail || "Request failed.");
    }
    return body;
  }

  function showOutput(id, content, isError = false) {
    const el = $(id);
    if (!el) return;
    el.classList.remove("hidden", "error");
    if (isError) el.classList.add("error");
    el.textContent = typeof content === "string" ? content : JSON.stringify(content, null, 2);
  }

  function setBusy(btnId, busy, label) {
    const btn = $(btnId);
    if (!btn) return;
    if (busy) {
      btn.dataset.orig = btn.textContent;
      btn.textContent = label || "Running...";
      btn.disabled = true;
    } else {
      btn.textContent = btn.dataset.orig || btn.textContent;
      btn.disabled = false;
    }
  }

  function setupDependentLocation(stateId, cityId, emptyLabel, defaultState, defaultCity) {
    const stateSel = $(stateId);
    const citySel = $(cityId);
    const locData = window.INDIA_LOCATIONS || {};
    if (!stateSel || !citySel) return;

    function fillCities(st, chosen) {
      const list = locData[st] || [];
      citySel.innerHTML = `<option value="">${emptyLabel}</option>`;
      list.forEach((d) => {
        const opt = document.createElement("option");
        opt.value = d;
        opt.textContent = d;
        if (chosen && d === chosen) opt.selected = true;
        citySel.appendChild(opt);
      });
      citySel.disabled = list.length === 0;
    }

    Object.keys(locData).sort().forEach((st) => {
      const opt = document.createElement("option");
      opt.value = st;
      opt.textContent = st;
      if (defaultState && st === defaultState) opt.selected = true;
      stateSel.appendChild(opt);
    });

    if (stateSel.value) fillCities(stateSel.value, defaultCity || "");
    stateSel.addEventListener("change", () => fillCities(stateSel.value, ""));
  }

  function setupCropSelect(cropId) {
    const cropSel = $(cropId);
    if (!cropSel) return;
    const crops = window.INDIA_CROPS || ["Wheat", "Rice", "Potato", "Tomato", "Onion"];
    crops.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c;
      opt.textContent = c;
      if (c === "Wheat") opt.selected = true;
      cropSel.appendChild(opt);
    });
  }

  async function loadCatalog() {
    try {
      const res = await api("/tools/list");
      const holder = $("catalog-badges");
      if (!holder || !res.data) return;
      holder.innerHTML = "";
      (res.data.mcp_tools || []).forEach((tool) => {
        const span = document.createElement("span");
        span.className = "tool-badge " + (tool.ready ? "ok" : "warn");
        span.textContent = tool.name + (tool.ready ? " ✓" : " (model missing)");
        span.title = tool.note || tool.server;
        holder.appendChild(span);
        if (tool.name === "detect_disease") {
          const db = $("disease-badge");
          if (db) {
            db.className = "tool-badge " + (tool.ready ? "ok" : "warn");
            db.textContent = tool.ready ? "detect_disease ✓" : "detect_disease (no model)";
          }
        }
      });
    } catch (_) {
      /* 401 already redirected */
    }
  }

  function bindJsonForm(formId, btnId, outId, endpoint, buildBody, formatOk) {
    const form = $(formId);
    if (!form) return;
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      setBusy(btnId, true, "Running...");
      showOutput(outId, "Calling backend...");
      try {
        const body = buildBody();
        const res = await api(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        if (res.ok === false) {
          showOutput(outId, res.error || JSON.stringify(res, null, 2), true);
        } else {
          showOutput(outId, formatOk ? formatOk(res) : res.data);
        }
      } catch (err) {
        if (err.message !== "unauthorised") showOutput(outId, err.message, true);
      } finally {
        setBusy(btnId, false);
      }
    });
  }

  function init() {
    const logoutBtn = $("logout");
    if (logoutBtn) logoutBtn.addEventListener("click", () => {
      if (typeof window.logout === "function") window.logout();
    });

    const savedLang = localStorage.getItem("cropsage_lang") || "en";
    if ($("agent-lang")) $("agent-lang").value = savedLang;
    document.querySelectorAll(".lang button").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.lang === savedLang));
      b.addEventListener("click", () => {
        localStorage.setItem("cropsage_lang", b.dataset.lang);
        if ($("agent-lang")) $("agent-lang").value = b.dataset.lang;
        document.querySelectorAll(".lang button").forEach((btn) =>
          btn.setAttribute("aria-pressed", String(btn.dataset.lang === b.dataset.lang))
        );
      });
    });

    // Dependent State -> City/District dropdowns & Crop dropdown
    setupDependentLocation("wx-state", "wx-location", "Select city", "Uttar Pradesh", "Gorakhpur");
    setupDependentLocation("mandi-state", "mandi-district", "All districts", "Uttar Pradesh", "");
    setupCropSelect("mandi-crop");

    // 1. AI Agent Runner
    bindJsonForm(
      "form-agent",
      "btn-agent",
      "out-agent",
      "/tools/agent/run",
      () => ({
        step: $("agent-step").value,
        language: $("agent-lang").value,
        crop: $("agent-crop").value.trim() || null,
        location: $("agent-location").value.trim() || null,
        user_query: $("agent-query").value.trim(),
      }),
      (res) => {
        const d = res.data || {};
        const lines = [];
        if (d.intent) lines.push(`Intent: ${d.intent}`);
        if (d.verification) {
          lines.push(`Verified: ${d.verification.passed ? "Yes" : "No"} | Low confidence: ${d.verification.confidence_warning ? "Yes" : "No"}`);
          if (d.verification.verification_notes) lines.push(`Notes: ${d.verification.verification_notes}`);
        }
        if (d.final_response) {
          lines.push("\n--- Final Response ---\n" + d.final_response);
        } else if (d.draft_response) {
          lines.push("\n--- Draft Response ---\n" + d.draft_response);
        }
        lines.push("\n--- Raw Output ---\n" + JSON.stringify(d, null, 2));
        return lines.join("\n");
      }
    );

    // 2. Weather MCP
    bindJsonForm(
      "form-weather",
      "btn-weather",
      "out-weather",
      "/tools/weather",
      () => ({
        location: [$("wx-location").value, $("wx-state").value].filter(Boolean).join(", "),
        days: Number($("wx-days").value) || 3,
      }),
      (res) => {
        const d = res.data || {};
        const lines = [
          `Location: ${d.location || "-"}`,
          `Current: ${d.current_temp_c ?? "-"}°C | Humidity: ${d.current_humidity_pct ?? "-"}% | Wind: ${d.current_wind_kmh ?? "-"} km/h`,
          `From cache: ${d.from_cache ? "Yes" : "No"}`,
          "",
        ];
        (d.forecast || []).forEach((f) => {
          lines.push(`${f.date}: ${f.temp_min_c}°–${f.temp_max_c}°C | Rain ${f.rain_probability_pct}% (${f.rain_mm}mm) | Wind ${f.wind_max_kmh} km/h\n  → ${f.spraying_advice}`);
        });
        return lines.join("\n");
      }
    );

    // 3. Mandi MCP
    bindJsonForm(
      "form-mandi",
      "btn-mandi",
      "out-mandi",
      "/tools/mandi",
      () => ({
        crop: $("mandi-crop").value,
        state: $("mandi-state").value,
        district: $("mandi-district").value,
      }),
      (res) => {
        const d = res.data || {};
        const lines = [
          `${d.crop} in ${d.district || "All"}, ${d.state} (source: ${d.source}, cached: ${d.from_cache ? "Yes" : "No"})`,
          "",
        ];
        (d.markets || []).forEach((m) => {
          lines.push(`• ${m.mandi} (${m.district}): ₹${m.modal_price_inr_per_quintal}/q [min ₹${m.min_price_inr_per_quintal}, max ₹${m.max_price_inr_per_quintal}] — ${m.price_date}`);
        });
        return lines.join("\n");
      }
    );

    // 4. Net Return MCP
    bindJsonForm(
      "form-return",
      "btn-return",
      "out-return",
      "/tools/net-return",
      () => ({
        price: Number($("ret-price").value),
        quantity: Number($("ret-qty").value),
        distance: Number($("ret-dist").value),
        rate: Number($("ret-rate").value),
      }),
      (res) => {
        const d = res.data || {};
        return [
          `Gross Revenue: ₹${d.gross_revenue_inr}`,
          `Transport Cost: ₹${d.transport_cost_inr}`,
          `Net Amount: ₹${d.net_amount_inr}`,
          `Net per Quintal: ₹${d.net_per_quintal_inr}`,
        ].join("\n");
      }
    );

    // 5. Knowledge Advisory MCP
    bindJsonForm(
      "form-advisory",
      "btn-advisory",
      "out-advisory",
      "/tools/advisory",
      () => ({
        crop: $("adv-crop").value.trim(),
        disease: $("adv-disease").value.trim(),
        question: $("adv-question").value.trim(),
      }),
      (res) => {
        const p = ((res.data || {}).passages || [])[0];
        return p ? `${p.text}\n\nSource: ${p.source}` : JSON.stringify(res.data, null, 2);
      }
    );

    // 6. Disease Detection MCP
    const disForm = $("form-disease");
    if (disForm) {
      disForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const file = $("dis-file").files[0];
        if (!file) return;
        setBusy("btn-disease", true, "Analyzing...");
        showOutput("out-disease", "Uploading leaf photo to Disease MCP server...");
        try {
          const fd = new FormData();
          fd.append("file", file);
          const res = await api("/tools/disease", { method: "POST", body: fd });
          if (res.ok === false) {
            showOutput("out-disease", res.error || "Disease detection failed.", true);
          } else {
            showOutput("out-disease", res.data);
          }
        } catch (err) {
          if (err.message !== "unauthorised") showOutput("out-disease", err.message, true);
        } finally {
          setBusy("btn-disease", false);
        }
      });
    }

    loadCatalog();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();

