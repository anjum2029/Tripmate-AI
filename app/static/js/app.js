(() => {
  "use strict";

  const AGENT_STEPS = [
    "Input Agent: Extracting & validating your travel requirements...",
    "Flight Agent: Checking AviationStack for available flight schedules...",
    "Hotel Agent: Researching accommodations via Tavily Search...",
    "Itinerary Agent: Crafting your personalized day-by-day schedule...",
    "Budget Agent: Estimating categorized trip expenses...",
    "Recommendation Agent: Compiling your final TripMate AI plan..."
  ];

  // Set default departure/return dates on homepage
  const depInput = document.getElementById("departure_date");
  const retInput = document.getElementById("return_date");
  if (depInput && retInput && !depInput.value) {
    const today = new Date();
    const dep = new Date(today.getTime() + 14 * 86400000);
    const ret = new Date(today.getTime() + 18 * 86400000);
    depInput.value = dep.toISOString().split("T")[0];
    retInput.value = ret.toISOString().split("T")[0];
  }

  // Quick-fill destination cards
  document.querySelectorAll(".tm-quick-dest").forEach((card) => {
    card.addEventListener("click", () => {
      const dest = card.getAttribute("data-destination") || "";
      const destField = document.getElementById("destination");
      if (destField) {
        destField.value = dest;
        destField.scrollIntoView({ behavior: "smooth", block: "center" });
        destField.focus();
      }
    });
  });

  // Demo auth modal handler
  const demoAuthForm = document.getElementById("demoAuthForm");
  if (demoAuthForm) {
    demoAuthForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const modalEl = document.getElementById("authModal");
      if (modalEl && window.bootstrap) {
        const modal = window.bootstrap.Modal.getInstance(modalEl);
        if (modal) modal.hide();
      }
    });
  }

  // Load saved trips on homepage
  const tripsContainer = document.getElementById("myTripsContainer");
  async function loadSavedTrips() {
    if (!tripsContainer) return;
    try {
      const res = await fetch("/api/trips");
      if (!res.ok) throw new Error("Failed to load trips");
      const trips = await res.json();
      if (!trips.length) {
        tripsContainer.innerHTML = `
          <div class="col-12">
            <div class="p-4 rounded-4 bg-white border text-center text-muted small">
              No saved trips yet. Submit the form above to generate your first AI travel plan!
            </div>
          </div>`;
        return;
      }
      tripsContainer.innerHTML = trips
        .map(
          (t) => `
          <div class="col-md-6 col-lg-4">
            <div class="tm-card p-3 border shadow-sm h-100 d-flex flex-column justify-content-between">
              <div>
                <div class="d-flex justify-content-between align-items-center mb-2">
                  <span class="badge bg-primary-subtle text-primary">${escapeHtml(t.thread_id)}</span>
                  <small class="text-muted">${t.travelers} guest(s)</small>
                </div>
                <h6 class="fw-bold mb-1">${escapeHtml(t.origin)} → ${escapeHtml(t.destination)}</h6>
                <p class="small text-muted mb-2">${escapeHtml(t.departure_date)} to ${escapeHtml(t.return_date)}</p>
              </div>
              <div class="d-flex justify-content-between align-items-center pt-2 border-top">
                <strong class="small text-primary">${t.budget} ${escapeHtml(t.currency)}</strong>
                <a href="/dashboard/${encodeURIComponent(t.thread_id)}" class="btn btn-sm tm-btn-primary rounded-pill px-3">
                  Open Plan
                </a>
              </div>
            </div>
          </div>`
        )
        .join("");
    } catch (err) {
      tripsContainer.innerHTML = `<div class="col-12 text-danger small">Could not load saved trips.</div>`;
    }
  }

  if (tripsContainer) {
    loadSavedTrips();
    const refreshBtn = document.getElementById("refreshTripsBtn");
    if (refreshBtn) refreshBtn.addEventListener("click", loadSavedTrips);
  }

  // Handle Travel Plan Form submission
  const tripForm = document.getElementById("tripPlanForm");
  if (tripForm) {
    tripForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const alertBox = document.getElementById("tmFormAlert");
      const overlay = document.getElementById("tmLoadingOverlay");
      const stepLabel = document.getElementById("tmLoadingStep");
      const pills = document.querySelectorAll(".tm-agent-pill");

      alertBox.classList.add("d-none");

      const origin = document.getElementById("origin").value.trim();
      const destination = document.getElementById("destination").value.trim();
      const departure_date = document.getElementById("departure_date").value;
      const return_date = document.getElementById("return_date").value;
      const travelers = parseInt(document.getElementById("travelers").value, 10) || 1;
      const budget = parseFloat(document.getElementById("budget").value) || 1500;
      const travel_style = document.getElementById("travel_style").value;
      const prefsRaw = document.getElementById("preferences").value;
      const preferences = prefsRaw
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const additional_requirements = document.getElementById("additional_requirements").value.trim();
      const natural_language_prompt = document.getElementById("natural_language_prompt").value.trim();

      if (!origin || !destination || !departure_date || !return_date) {
        alertBox.textContent = "Please fill in starting location, destination, departure date, and return date.";
        alertBox.classList.remove("d-none");
        return;
      }

      overlay.classList.remove("d-none");
      let stepIdx = 0;
      const timer = setInterval(() => {
        stepIdx = Math.min(stepIdx + 1, AGENT_STEPS.length - 1);
        if (stepLabel) stepLabel.textContent = AGENT_STEPS[stepIdx];
        pills.forEach((p, idx) => p.classList.toggle("active", idx <= stepIdx));
      }, 1500);

      try {
        const resp = await fetch("/api/plan-trip", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            origin,
            destination,
            departure_date,
            return_date,
            travelers,
            budget,
            currency: "USD",
            travel_style,
            preferences,
            additional_requirements,
            natural_language_prompt
          })
        });
        const data = await resp.json();
        if (!resp.ok) {
          throw new Error(data.detail || "Unable to generate travel plan.");
        }
        window.location.href = `/dashboard/${encodeURIComponent(data.thread_id)}`;
      } catch (err) {
        clearInterval(timer);
        overlay.classList.add("d-none");
        alertBox.textContent = err.message || "An error occurred while planning your trip.";
        alertBox.classList.remove("d-none");
      }
    });
  }

  // Dashboard initialization (Map, Budget Chart, Chatbot)
  const planDataEl = document.getElementById("tmPlanData");
  if (planDataEl) {
    const plan = JSON.parse(planDataEl.textContent);

    // 1. Initialize Leaflet Map with markers & Google Maps links
    const mapEl = document.getElementById("tmMap");
    if (mapEl && window.L && plan.map_center) {
      const map = L.map("tmMap").setView([plan.map_center.lat, plan.map_center.lng], 12);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors"
      }).addTo(map);

      (plan.map_markers || []).forEach((m) => {
        const marker = L.marker([m.latitude, m.longitude]).addTo(map);
        marker.bindPopup(
          `<strong>${escapeHtml(m.name)}</strong><br/>` +
            `<span style="text-transform:capitalize;">${escapeHtml(m.category)}</span><br/>` +
            `<a href="${escapeHtml(m.google_maps_url)}" target="_blank" rel="noopener noreferrer">Open in Google Maps</a>`
        );
      });
    }

    // 2. Initialize Budget Doughnut Chart
    const chartEl = document.getElementById("tmBudgetChart");
    if (chartEl && window.Chart && plan.budget) {
      new Chart(chartEl, {
        type: "doughnut",
        data: {
          labels: ["Flights", "Hotels", "Food", "Transport", "Attractions", "Misc"],
          datasets: [
            {
              data: [
                plan.budget.flights,
                plan.budget.accommodation,
                plan.budget.food,
                plan.budget.local_transport,
                plan.budget.attractions,
                plan.budget.miscellaneous
              ],
              backgroundColor: [
                "#2563eb",
                "#7c3aed",
                "#06b6d4",
                "#10b981",
                "#f59e0b",
                "#64748b"
              ],
              borderWidth: 0
            }
          ]
        },
        options: {
          plugins: {
            legend: { position: "bottom", labels: { boxWidth: 12, font: { size: 11 } } }
          },
          cutout: "62%"
        }
      });
    }

    // 3. Chatbot submission
    const chatForm = document.getElementById("tmChatForm");
    const chatInput = document.getElementById("tmChatInput");
    const chatBox = document.getElementById("tmChatMessages");
    const chatSendBtn = document.getElementById("tmChatSendBtn");

    if (chatForm && chatInput && chatBox) {
      chatBox.scrollTop = chatBox.scrollHeight;
      chatForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const message = chatInput.value.trim();
        if (!message) return;

        appendChatBubble("user", message);
        chatInput.value = "";
        chatSendBtn.disabled = true;

        try {
          const resp = await fetch("/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ thread_id: plan.thread_id, message })
          });
          const data = await resp.json();
          if (!resp.ok) throw new Error(data.detail || "Chat error");
          appendChatBubble("ai", data.reply);
        } catch (err) {
          appendChatBubble("ai", `Sorry, I encountered an error: ${err.message}`);
        } finally {
          chatSendBtn.disabled = false;
          chatInput.focus();
        }
      });
    }

    function appendChatBubble(role, text) {
      const div = document.createElement("div");
      div.className = `tm-chat-msg ${role === "user" ? "tm-chat-user" : "tm-chat-ai"}`;
      div.textContent = text;
      chatBox.appendChild(div);
      chatBox.scrollTop = chatBox.scrollHeight;
    }
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }
})();
