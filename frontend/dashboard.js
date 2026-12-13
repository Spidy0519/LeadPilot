(() => {
  const REFRESH_MS = 5000;
  const STATUS_OPTIONS = ["new", "contacted", "enrolled", "closed"];
  const LANGUAGE_OPTIONS = [
    { value: "tanglish", label: "Tanglish" },
    { value: "english", label: "English" },
    { value: "tamil", label: "Tamil" },
  ];

  let adminKey = "";
  let showTopFiveOnly = false;
  let pollTimerId = null;
  const selectedLangById = new Map();

  const authSection = document.getElementById("authSection");
  const dashboardSection = document.getElementById("dashboardSection");
  const authForm = document.getElementById("authForm");
  const adminKeyInput = document.getElementById("adminKeyInput");
  const authError = document.getElementById("authError");
  const dashboardError = document.getElementById("dashboardError");
  const leadsList = document.getElementById("leadsList");
  const toggleQrBtn = document.getElementById("toggleQrBtn");
  const logoutBtn = document.getElementById("logoutBtn");
  const qrPanel = document.getElementById("qrPanel");
  const qrImage = document.getElementById("qrImage");
  const qrFallbackNote = document.getElementById("qrFallbackNote");
  const enquiryUrlText = document.getElementById("enquiryUrlText");
  const copyUrlBtn = document.getElementById("copyUrlBtn");
  const limitToggleBtn = document.getElementById("limitToggleBtn");
  const refreshBtn = document.getElementById("refreshBtn");
  const refreshStatus = document.getElementById("refreshStatus");
  const modelMetaPill = document.getElementById("modelMetaPill");

  function getAdminKey() {
    return adminKey;
  }

  function setAdminKey(key) {
    adminKey = key;
  }

  function clearAdminKey() {
    adminKey = "";
  }

  function showAuthGate(message) {
    stopPolling();
    leadsList.textContent = "";
    dashboardSection.classList.add("hidden");
    toggleQrBtn.classList.add("hidden");
    logoutBtn.classList.add("hidden");
    authSection.classList.remove("hidden");
    if (message) {
      authError.textContent = message;
      authError.classList.remove("hidden");
    } else {
      authError.classList.add("hidden");
    }
  }

  function showDashboard() {
    authError.classList.add("hidden");
    authSection.classList.add("hidden");
    dashboardSection.classList.remove("hidden");
    toggleQrBtn.classList.remove("hidden");
    logoutBtn.classList.remove("hidden");
    setupQrCode();
    loadMetadata();
  }

  function showDashboardError(message) {
    if (!message) {
      dashboardError.classList.add("hidden");
      return;
    }
    dashboardError.textContent = message;
    dashboardError.classList.remove("hidden");
  }

  function setupQrCode() {
    const enquiryUrl = `${window.location.origin}/`;
    enquiryUrlText.textContent = enquiryUrl;
    qrFallbackNote.classList.add("hidden");
    qrImage.classList.remove("hidden");
    qrImage.src = `https://api.qrserver.com/v1/create-qr-code/?size=220x220&data=${encodeURIComponent(enquiryUrl)}`;
    qrImage.onerror = () => {
      qrImage.classList.add("hidden");
      qrFallbackNote.classList.remove("hidden");
    };
  }

  async function loadMetadata() {
    try {
      const resp = await fetch("/api/meta");
      if (!resp.ok) return;
      const meta = await resp.json();
      const auc = meta?.metrics?.roc_auc;
      if (auc !== undefined && auc !== null) {
        modelMetaPill.textContent = `Model ROC-AUC: ${auc}`;
      }
    } catch (_err) {
      // Non-blocking metadata badge
    }
  }

  function formatWhatsAppUrl(phone, message) {
    let digits = String(phone || "").replace(/\D/g, "");
    if (digits.length === 10) {
      digits = `91${digits}`;
    }
    const base = `https://wa.me/${digits}`;
    if (message && message.trim()) {
      return `${base}?text=${encodeURIComponent(message.trim())}`;
    }
    return base;
  }

  function badgeClass(label) {
    const norm = String(label || "").toLowerCase();
    if (norm === "hot") return "badge badge-hot";
    if (norm === "warm") return "badge badge-warm";
    return "badge badge-cold";
  }

  function updateStats(leads) {
    let hot = 0;
    let warm = 0;
    let cold = 0;
    for (const lead of leads) {
      const label = String(lead.label || "").toLowerCase();
      if (label === "hot") hot += 1;
      else if (label === "warm") warm += 1;
      else cold += 1;
    }
    document.getElementById("statTotal").textContent = String(leads.length);
    document.getElementById("statHot").textContent = String(hot);
    document.getElementById("statWarm").textContent = String(warm);
    document.getElementById("statCold").textContent = String(cold);
  }

  async function apiFetch(url, options = {}) {
    const key = getAdminKey();
    const headers = { ...(options.headers || {}), "x-admin-key": key };
    const response = await fetch(url, { ...options, headers });
    if (response.status === 401) {
      clearAdminKey();
      showAuthGate("Invalid or missing admin key. Please sign in again.");
      throw new Error("Unauthorized");
    }
    return response;
  }

  function renderLeads(leads) {
    updateStats(leads);
    leadsList.textContent = "";

    if (!leads.length) {
      const emptyCard = document.createElement("div");
      emptyCard.className = "card";
      emptyCard.textContent = "No enquiries yet. Share the enquiry form or QR code to capture leads.";
      leadsList.appendChild(emptyCard);
      return;
    }

    leads.forEach((lead, index) => {
      const card = document.createElement("article");
      card.className = "lead-card";

      const header = document.createElement("div");
      header.className = "lead-header";

      const left = document.createElement("div");
      const titleRow = document.createElement("div");
      titleRow.className = "lead-title";

      const rank = document.createElement("span");
      rank.className = "lead-rank";
      rank.textContent = `#${index + 1}`;

      const nameEl = document.createElement("span");
      nameEl.className = "lead-name";
      nameEl.textContent = lead.name || "Unnamed Lead";

      titleRow.appendChild(rank);
      titleRow.appendChild(nameEl);

      const metaEl = document.createElement("div");
      metaEl.className = "lead-meta";
      const courseText = lead.course || "Course not specified";
      const occText = lead.occupation || "Unknown";
      const srcText = lead.lead_source || "Unknown";
      metaEl.textContent = `${lead.phone || ""} • ${courseText} • ${occText} • Source: ${srcText}`;

      left.appendChild(titleRow);
      left.appendChild(metaEl);

      const scoreBox = document.createElement("div");
      scoreBox.className = "score-box";

      const scoreNum = document.createElement("span");
      scoreNum.className = "score-number";
      scoreNum.textContent = `${lead.score ?? 0}/100`;

      const badge = document.createElement("span");
      badge.className = badgeClass(lead.label);
      badge.textContent = lead.label || "Cold";

      scoreBox.appendChild(scoreNum);
      scoreBox.appendChild(badge);

      header.appendChild(left);
      header.appendChild(scoreBox);
      card.appendChild(header);

      const reasonsList = document.createElement("ul");
      reasonsList.className = "reasons-list";
      const reasons = Array.isArray(lead.reasons) ? lead.reasons : [];
      for (const reason of reasons) {
        const li = document.createElement("li");
        const dir = reason && reason.direction === "up" ? "up" : "down";
        li.className = `reason-chip reason-${dir}`;
        const arrow = dir === "up" ? "▲ " : "▼ ";
        li.textContent = arrow + (reason && reason.text ? reason.text : String(reason));
        reasonsList.appendChild(li);
      }
      if (reasons.length) {
        card.appendChild(reasonsList);
      }

      const actions = document.createElement("div");
      actions.className = "lead-actions";

      const langSelect = document.createElement("select");
      langSelect.className = "inline-select";
      langSelect.setAttribute("aria-label", "Follow-up language");
      const currentLang = selectedLangById.get(lead.id) || "tanglish";
      for (const opt of LANGUAGE_OPTIONS) {
        const option = document.createElement("option");
        option.value = opt.value;
        option.textContent = opt.label;
        if (opt.value === currentLang) option.selected = true;
        langSelect.appendChild(option);
      }
      langSelect.addEventListener("change", () => {
        selectedLangById.set(lead.id, langSelect.value);
      });

      const genBtn = document.createElement("button");
      genBtn.type = "button";
      genBtn.className = "btn btn-primary btn-sm";
      genBtn.textContent = lead.message ? "Regenerate Follow-up" : "Generate Follow-up";

      const waLink = document.createElement("a");
      waLink.className = "btn btn-whatsapp btn-sm";
      waLink.target = "_blank";
      waLink.rel = "noopener noreferrer";
      waLink.textContent = "Open in WhatsApp";
      waLink.href = formatWhatsAppUrl(lead.phone, lead.message);

      const statusSelect = document.createElement("select");
      statusSelect.className = "inline-select";
      statusSelect.setAttribute("aria-label", "Lead status");
      const currentStatus = (lead.status || "new").toLowerCase();
      for (const statusVal of STATUS_OPTIONS) {
        const option = document.createElement("option");
        option.value = statusVal;
        option.textContent = `Status: ${statusVal}`;
        if (statusVal === currentStatus) option.selected = true;
        statusSelect.appendChild(option);
      }

      const msgBox = document.createElement("div");
      msgBox.className = lead.message ? "message-box" : "message-box hidden";
      msgBox.textContent = lead.message || "";

      genBtn.addEventListener("click", async () => {
        const chosenLang = langSelect.value;
        genBtn.disabled = true;
        genBtn.textContent = "Generating...";
        showDashboardError("");
        try {
          const resp = await apiFetch(
            `/api/leads/${encodeURIComponent(lead.id)}/message?lang=${encodeURIComponent(chosenLang)}`,
            { method: "POST" }
          );
          if (!resp.ok) {
            const err = await resp.json().catch(() => ({}));
            showDashboardError(err.detail || "Failed to generate follow-up message.");
            return;
          }
          const data = await resp.json();
          msgBox.textContent = data.message || "";
          msgBox.classList.remove("hidden");
          waLink.href = formatWhatsAppUrl(lead.phone, data.message);
          genBtn.textContent = "Regenerate Follow-up";
        } catch (err) {
          if (err.message !== "Unauthorized") {
            showDashboardError("Network error while generating follow-up message.");
          }
        } finally {
          genBtn.disabled = false;
        }
      });

      statusSelect.addEventListener("change", async () => {
        const nextStatus = statusSelect.value;
        statusSelect.disabled = true;
        showDashboardError("");
        try {
          const resp = await apiFetch(`/api/leads/${encodeURIComponent(lead.id)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status: nextStatus }),
          });
          if (!resp.ok) {
            const err = await resp.json().catch(() => ({}));
            showDashboardError(err.detail || "Failed to update lead status.");
          }
        } catch (err) {
          if (err.message !== "Unauthorized") {
            showDashboardError("Network error while updating lead status.");
          }
        } finally {
          statusSelect.disabled = false;
        }
      });

      actions.appendChild(langSelect);
      actions.appendChild(genBtn);
      actions.appendChild(waLink);
      actions.appendChild(statusSelect);
      card.appendChild(actions);
      card.appendChild(msgBox);

      leadsList.appendChild(card);
    });
  }

  async function fetchLeads() {
    if (!getAdminKey()) return false;
    const url = showTopFiveOnly ? "/api/leads?limit=5" : "/api/leads";
    try {
      const resp = await apiFetch(url);
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        showDashboardError(err.detail || "Unable to fetch leads.");
        return false;
      }
      const leads = await resp.json();
      leads.sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
      showDashboardError("");
      renderLeads(leads);
      refreshStatus.textContent = `Updated ${new Date().toLocaleTimeString()}`;
      return true;
    } catch (err) {
      if (err.message !== "Unauthorized") {
        showDashboardError("Network error while refreshing leads.");
      }
      return false;
    }
  }

  function startPolling() {
    stopPolling();
    pollTimerId = window.setInterval(() => {
      fetchLeads();
    }, REFRESH_MS);
  }

  function stopPolling() {
    if (pollTimerId !== null) {
      window.clearInterval(pollTimerId);
      pollTimerId = null;
    }
  }

  authForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const key = adminKeyInput.value.trim();
    if (!key) {
      showAuthGate("Please enter the admin key.");
      return;
    }
    setAdminKey(key);
    const ok = await fetchLeads();
    if (ok) {
      adminKeyInput.value = "";
      showDashboard();
      startPolling();
    }
  });

  logoutBtn.addEventListener("click", () => {
    clearAdminKey();
    showAuthGate("");
  });

  toggleQrBtn.addEventListener("click", () => {
    const isHidden = qrPanel.classList.toggle("hidden");
    toggleQrBtn.textContent = isHidden ? "Show QR Code" : "Hide QR Code";
  });

  copyUrlBtn.addEventListener("click", async () => {
    const url = `${window.location.origin}/`;
    try {
      await navigator.clipboard.writeText(url);
      copyUrlBtn.textContent = "Copied!";
      window.setTimeout(() => {
        copyUrlBtn.textContent = "Copy Link";
      }, 1500);
    } catch (_err) {
      copyUrlBtn.textContent = "Copy manually";
    }
  });

  limitToggleBtn.addEventListener("click", () => {
    showTopFiveOnly = !showTopFiveOnly;
    limitToggleBtn.textContent = showTopFiveOnly
      ? "Showing: Top 5"
      : "Showing: All (High → Low)";
    fetchLeads();
  });

  refreshBtn.addEventListener("click", () => {
    fetchLeads();
  });

  // Always require explicit admin key entry when opening the dashboard.
  clearAdminKey();
  showAuthGate("");
})();
