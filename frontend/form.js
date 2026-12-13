(() => {
  const TAB_COPY = {
    overview: {
      title: "Focused Batches:",
      body: "Small-group classes with weekly mock tests, doubt-clearing sessions, and 1-on-1 study plans.",
    },
    courses: {
      title: "Flexible Timings:",
      body: "Weekday morning, evening, and weekend batches tailored for students and working professionals.",
    },
    support: {
      title: "Counsellor Guidance:",
      body: "Get a quick syllabus walkthrough and personalised batch recommendation before you enrol.",
    },
  };

  function initEngagementTracking() {
    if (!sessionStorage.getItem("leadpilot_session_start")) {
      sessionStorage.setItem("leadpilot_session_start", String(Date.now()));
    }

    if (!sessionStorage.getItem("leadpilot_visit_counted")) {
      const prevVisits = Number(localStorage.getItem("leadpilot_total_visits") || "0");
      localStorage.setItem("leadpilot_total_visits", String(prevVisits + 1));
      sessionStorage.setItem("leadpilot_visit_counted", "1");
    }

    const prevPageViews = Number(sessionStorage.getItem("leadpilot_page_views") || "0");
    sessionStorage.setItem("leadpilot_page_views", String(prevPageViews + 1));
  }

  function incrementPageViews() {
    const views = Number(sessionStorage.getItem("leadpilot_page_views") || "1");
    sessionStorage.setItem("leadpilot_page_views", String(views + 1));
  }

  function getEngagementMetrics() {
    const startMs = Number(sessionStorage.getItem("leadpilot_session_start") || Date.now());
    const timeSpent = Math.max(1, Math.round((Date.now() - startMs) / 1000));
    const totalVisits = Math.max(1, Number(localStorage.getItem("leadpilot_total_visits") || "1"));
    const pageViews = Math.max(1, Number(sessionStorage.getItem("leadpilot_page_views") || "1"));
    return {
      total_visits: totalVisits,
      time_spent: timeSpent,
      pages_per_visit: Number((pageViews / totalVisits).toFixed(2)),
    };
  }

  function renderTabPanel(tabKey) {
    const panel = document.getElementById("tabPanel");
    const copy = TAB_COPY[tabKey] || TAB_COPY.overview;
    panel.textContent = "";
    const strong = document.createElement("strong");
    strong.textContent = copy.title + " ";
    panel.appendChild(strong);
    panel.appendChild(document.createTextNode(copy.body));
  }

  function showError(message) {
    const errBox = document.getElementById("formError");
    const okBox = document.getElementById("formSuccess");
    okBox.classList.add("hidden");
    errBox.textContent = message;
    errBox.classList.remove("hidden");
  }

  function showSuccess(name) {
    const errBox = document.getElementById("formError");
    const okBox = document.getElementById("formSuccess");
    errBox.classList.add("hidden");
    okBox.textContent = `Thank you, ${name}! Your enquiry has been received. Our admission counsellor will reach out shortly.`;
    okBox.classList.remove("hidden");
  }

  function isValidPhone(rawPhone) {
    const compact = rawPhone.trim().replace(/[\s\-()]+/g, "");
    return /^\+?\d{10,15}$/.test(compact);
  }

  initEngagementTracking();

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      renderTabPanel(btn.dataset.tab);
      incrementPageViews();
    });
  });

  const form = document.getElementById("enquiryForm");
  const submitBtn = document.getElementById("submitBtn");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const name = document.getElementById("name").value.trim();
    const phone = document.getElementById("phone").value.trim();
    const course = document.getElementById("course").value;
    const occupation = document.getElementById("occupation").value;
    const leadSource = document.getElementById("lead_source").value;
    const consent = document.getElementById("consent").checked;

    if (!name) {
      showError("Please enter your full name.");
      return;
    }
    if (!isValidPhone(phone)) {
      showError("Please enter a valid 10 to 15 digit phone number.");
      return;
    }
    if (!consent) {
      showError("Please check the consent box so our counsellor can contact you.");
      return;
    }

    const metrics = getEngagementMetrics();
    const payload = {
      name,
      phone,
      course,
      occupation,
      lead_source: leadSource,
      total_visits: metrics.total_visits,
      time_spent: metrics.time_spent,
      pages_per_visit: metrics.pages_per_visit,
      consent,
    };

    submitBtn.disabled = true;
    submitBtn.textContent = "Submitting...";

    try {
      const response = await fetch("/api/leads", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        const detail = Array.isArray(errData.detail)
          ? errData.detail.map((item) => item.msg).join(" ")
          : errData.detail || "Unable to submit enquiry. Please check your details.";
        showError(detail);
        return;
      }

      form.reset();
      showSuccess(name);
    } catch (_err) {
      showError("Network error while submitting your enquiry. Please try again.");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Submit Enquiry";
    }
  });
})();
