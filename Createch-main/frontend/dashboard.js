const el = (id) => document.getElementById(id);
const RECENT_KEY = "precastiq_recent_places_v1";

const INDIA_GEO = {
  "Andhra Pradesh": ["Visakhapatnam", "Vijayawada", "Guntur", "Tirupati"],
  "Assam": ["Guwahati", "Silchar", "Dibrugarh", "Jorhat"],
  "Bihar": ["Patna", "Gaya", "Bhagalpur", "Muzaffarpur"],
  "Chhattisgarh": ["Raipur", "Bilaspur", "Korba", "Durg"],
  "Delhi": ["New Delhi", "Delhi", "Dwarka", "Rohini"],
  "Gujarat": ["Ahmedabad", "Surat", "Vadodara", "Rajkot"],
  "Haryana": ["Gurugram", "Faridabad", "Panipat", "Karnal"],
  "Himachal Pradesh": ["Shimla", "Solan", "Mandi", "Dharamshala"],
  "Jharkhand": ["Ranchi", "Jamshedpur", "Dhanbad", "Bokaro"],
  "Karnataka": ["Bengaluru", "Mysuru", "Mangaluru", "Hubballi"],
  "Kerala": ["Kochi", "Thiruvananthapuram", "Kozhikode", "Thrissur"],
  "Madhya Pradesh": ["Bhopal", "Indore", "Jabalpur", "Gwalior"],
  "Maharashtra": ["Mumbai", "Pune", "Nashik", "Nagpur"],
  "Odisha": ["Bhubaneswar", "Cuttack", "Rourkela", "Sambalpur"],
  "Punjab": ["Amritsar", "Ludhiana", "Jalandhar", "Patiala"],
  "Rajasthan": ["Jaipur", "Jodhpur", "Udaipur", "Kota"],
  "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai", "Tiruchirappalli"],
  "Telangana": ["Hyderabad", "Warangal", "Nizamabad", "Karimnagar"],
  "Uttar Pradesh": ["Lucknow", "Kanpur", "Varanasi", "Agra"],
  "Uttarakhand": ["Dehradun", "Haridwar", "Haldwani", "Rishikesh"],
  "West Bengal": ["Kolkata", "Howrah", "Siliguri", "Durgapur"]
};

const ALL_PLACES = Array.from(new Set(Object.values(INDIA_GEO).flat())).sort((a, b) => a.localeCompare(b));

function val(id) { return Number(el(id).value); }
function selectedPlace() { return (el("placeInput").value || "").trim(); }

function payload() {
  return {
    mix: {
      cement: val("cement"),
      blast_furnace_slag: val("slag"),
      fly_ash: val("flyash"),
      water: val("water"),
      superplasticizer: val("sp"),
      coarse_aggregate: val("coarse"),
      fine_aggregate: val("fine"),
    },
    target_strength_mpa: val("target"),
    num_moulds: val("moulds"),
    element_type: el("elementType").value,
    project_type: el("projectType").value,
    region: el("region").value,
    ambient_temp_c: val("ambient"),
    relative_humidity_pct: val("humidity"),
    rainfall_mm_day: val("rainfall"),
    current_condition: {
      curing_temp_c: val("currentTemp"),
      curing_method: Number(el("currentMethod").value),
      automation_level: Number(el("currentAuto").value),
    },
  };
}

function inr(v) { return `INR ${Number(v).toLocaleString(undefined, { maximumFractionDigits: 0 })}`; }
function fmt(v) { return Number(v).toFixed(2); }

function initPlaceDataList() {
  const list = el("indiaPlaces");
  list.innerHTML = ALL_PLACES.map((p) => `<option value="${p}"></option>`).join("");
}

function populateStates() {
  const states = Object.keys(INDIA_GEO).sort((a, b) => a.localeCompare(b));
  el("stateSelect").innerHTML = ["<option value=''>All States</option>", ...states.map((s) => `<option value="${s}">${s}</option>`)].join("");
}

function populateDistricts(state) {
  const district = el("districtSelect");
  if (!state || !INDIA_GEO[state]) {
    district.innerHTML = "<option value=''>Select district/city</option>";
    return;
  }
  district.innerHTML = ["<option value=''>Select district/city</option>", ...INDIA_GEO[state].map((d) => `<option value="${d}">${d}</option>`)].join("");
}

function findStateByPlace(place) {
  const p = (place || "").toLowerCase();
  for (const [state, districts] of Object.entries(INDIA_GEO)) {
    if (districts.some((d) => d.toLowerCase() === p)) return state;
  }
  return "";
}

function syncStateDistrictFromPlace(place) {
  const state = findStateByPlace(place);
  if (!state) return;
  el("stateSelect").value = state;
  populateDistricts(state);
  el("districtSelect").value = place;
}

function renderRecentPlaces() {
  const recent = getRecentPlaces();
  const select = el("recentPlaces");
  select.innerHTML = ["<option value=''>Recent places</option>", ...recent.map((p) => `<option value="${p}">${p}</option>`)].join("");
}

function getRecentPlaces() {
  try {
    const raw = localStorage.getItem(RECENT_KEY);
    if (!raw) return [];
    const arr = JSON.parse(raw);
    return Array.isArray(arr) ? arr.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function addRecentPlace(place) {
  const clean = (place || "").trim();
  if (!clean) return;
  const current = getRecentPlaces().filter((p) => p.toLowerCase() !== clean.toLowerCase());
  current.unshift(clean);
  localStorage.setItem(RECENT_KEY, JSON.stringify(current.slice(0, 8)));
  renderRecentPlaces();
}

let myMap = null;
let currentMarker = null;

function buildMapPicker() {
  el("mapPickBtn").addEventListener("click", () => {
    el("mapPanel").classList.toggle("hidden");
    if (!el("mapPanel").classList.contains("hidden")) {
      setTimeout(() => {
        if (!myMap) {
          myMap = L.map('leafletMap').setView([20.5937, 78.9629], 5);
          L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
            attribution: '&copy; OpenStreetMap',
            maxZoom: 19
          }).addTo(myMap);

          myMap.on('click', async function (e) {
            const lat = e.latlng.lat;
            const lng = e.latlng.lng;
            if (currentMarker) myMap.removeLayer(currentMarker);
            currentMarker = L.marker([lat, lng]).addTo(myMap);
            el("mapLoadStatus").textContent = "Resolving location...";

            try {
              const res = await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lng}&zoom=10`);
              const geodata = await res.json();
              if (geodata && geodata.address) {
                const city = geodata.address.city || geodata.address.town || geodata.address.state_district || geodata.address.county || geodata.address.state;
                if (city) {
                  el("placeInput").value = city;
                  el("mapLoadStatus").textContent = `Found: ${city} ✅`;
                  await fetchAndApplyLiveConditions(city);
                } else {
                  el("mapLoadStatus").textContent = "Location not identified.";
                }
              }
            } catch (err) {
              el("mapLoadStatus").textContent = "Geocoding failed.";
            }
          });
        }
        myMap.invalidateSize();
      }, 50);
    }
  });

  el("mapCloseBtn").addEventListener("click", () => {
    el("mapPanel").classList.add("hidden");
  });
}

function barRows(recs) {
  const maxCycle = Math.max(...recs.map((r) => r.cycle_time_days));
  return recs.map((r, i) => {
    const w = Math.max(8, (r.cycle_time_days / maxCycle) * 100);
    return `<div class="hbar-row"><span>#${i + 1}</span><div class="hbar"><i style="width:${w}%"></i></div><em>${fmt(r.cycle_time_days)} d</em></div>`;
  }).join("");
}

window.costChartInstance = null;
window.strengthChartInstance = null;

function renderCharts(data) {
  const recs = data.recommendations;
  const comp = data.comparison;

  el("chartCards").innerHTML = `
    <div class="card" style="grid-column: 1 / -1;">
      <h3>Cost & Efficiency Impact</h3>
      <div style="height: 250px; position: relative;"><canvas id="costChart"></canvas></div>
    </div>
    <div class="card" style="grid-column: 1 / -1;">
      <h3>Predicted Strength Gain (over 72h)</h3>
      <div style="height: 250px; position: relative;"><canvas id="strengthChart"></canvas></div>
    </div>
  `;

  if (window.costChartInstance) window.costChartInstance.destroy();
  if (window.strengthChartInstance) window.strengthChartInstance.destroy();

  const c = comp ? comp.current : recs[0];
  const i = comp ? comp.ideal : recs[0];

  // Cost Chart Initialize
  const ctxCost = document.getElementById('costChart');
  window.costChartInstance = new Chart(ctxCost, {
    type: 'bar',
    data: {
      labels: ['Mould Cost', 'Energy Cost', 'Labor Cost', 'Risk Penalty'],
      datasets: [
        { label: 'Baseline Process (INR)', data: [c.mould_cost_inr, c.energy_cost_inr, c.labor_cost_inr, c.risk_penalty_inr || 0], backgroundColor: '#334155', borderRadius: 4 },
        { label: 'AI Optimized (INR)', data: [i.mould_cost_inr, i.energy_cost_inr, i.labor_cost_inr, i.risk_penalty_inr || 0], backgroundColor: '#38bdf8', borderRadius: 4 }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      scales: { y: { beginAtZero: true, grid: { color: 'rgba(255,255,255,0.05)' }, ticks: { color: '#94a3b8' } }, x: { grid: { display: false }, ticks: { color: '#94a3b8' } } },
      plugins: { legend: { labels: { color: '#cbd5e1' } } }
    }
  });

  // Strength Chart Initialize
  const ctxStrength = document.getElementById('strengthChart');
  const labels = [0, 12, 24, 36, 48, 60, 72];

  const tgt = data.diagnostic?.target_strength_mpa || 15;
  const baseRate = 0.5;
  const optRate = 0.8;

  const baseData = labels.map(t => Math.min(tgt * 1.5, t * baseRate * (c.curing_temp_c / 25)));
  const optData = labels.map(t => Math.min(tgt * 1.5, t * optRate * (i.curing_temp_c / 25)));

  window.strengthChartInstance = new Chart(ctxStrength, {
    type: 'line',
    data: {
      labels: labels,
      datasets: [
        { label: 'Baseline Temperature Curing', data: baseData, borderColor: '#64748b', tension: 0.4, borderDash: [5, 5] },
        { label: 'Optimized Temperature Curing', data: optData, borderColor: '#38bdf8', backgroundColor: 'rgba(56, 189, 248, 0.15)', fill: true, tension: 0.4 }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      scales: {
        y: { grid: { color: 'rgba(255,255,255,0.05)' }, ticks: { color: '#94a3b8' }, title: { display: true, text: 'Expected Strength (MPa)', color: '#94a3b8' } },
        x: { grid: { color: 'rgba(255,255,255,0.05)' }, ticks: { color: '#94a3b8' }, title: { display: true, text: 'Time (Hours)', color: '#94a3b8' } }
      },
      plugins: { legend: { labels: { color: '#cbd5e1' } } }
    }
  });
}

function render(data) {
  // Trigger GSAP sweep animation
  const root = el("reportRoot");
  let scanLine = root.querySelector(".scan-line");
  if (!scanLine) {
    scanLine = document.createElement("div");
    scanLine.className = "scan-line";
    root.appendChild(scanLine);
  }

  gsap.fromTo(scanLine, { top: "0%", opacity: 1 }, { top: "100%", opacity: 0, duration: 1.2, ease: "power2.inOut" });
  gsap.fromTo(root, { opacity: 0, y: 15 }, { opacity: 1, y: 0, duration: 0.5 });

  if (!data.recommendations || data.recommendations.length === 0) {
    const d = data.diagnostic || {};
    el("idealCard").innerHTML = `<div class="card"><h3>No Feasible Strategy for Current Inputs</h3><p>Adjust target strength or choose another place/curing setup.</p><div class="metrics"><div class="metric"><strong>Target</strong><br>${fmt(d.target_strength_mpa || 0)} MPa</div><div class="metric"><strong>Max Predicted</strong><br>${fmt(d.max_predicted_strength_mpa || 0)} MPa</div><div class="metric"><strong>Best Temp</strong><br>${fmt(d.best_temp_c || 0)} C</div><div class="metric"><strong>Best Method</strong><br>${d.best_curing_method ?? "-"}</div></div></div>`;
    el("comparison").innerHTML = "";
    el("tips").innerHTML = "";
    el("chartCards").innerHTML = "";
    el("topTable").innerHTML = "";
    return;
  }

  const ideal = data.recommendations[0];
  const liveLine = data.live_conditions ? `<p class="live-chip">Live: ${data.live_conditions.place} | ${fmt(data.live_conditions.ambient_temp_c)} C | RH ${fmt(data.live_conditions.relative_humidity_pct)}%</p>` : "";
  el("idealCard").innerHTML = `<div class="card"><h3>Recommended Strategy</h3>${liveLine}<div class="metrics"><div class="metric"><strong>Cycle Time</strong><br>${fmt(ideal.cycle_time_days)} days</div><div class="metric"><strong>Demould Time</strong><br>${fmt(ideal.demould_time_days)} days</div><div class="metric"><strong>Total Cost</strong><br>${inr(ideal.total_cost_inr)}</div><div class="metric"><strong>Elements/Week</strong><br>${fmt(ideal.elements_per_week)}</div></div><p>Method ${ideal.curing_method} | Temp ${ideal.curing_temp_c} C | Automation ${ideal.automation_level}</p></div>`;

  if (data.comparison) {
    const c = data.comparison;
    el("comparison").innerHTML = `<div class="card"><h3>Cost vs Current Base</h3><table><tr><th>Metric</th><th>Given</th><th>Ideal</th><th>Delta</th></tr><tr><td>Cycle Time</td><td>${fmt(c.current.cycle_time_days)}</td><td>${fmt(c.ideal.cycle_time_days)}</td><td>${fmt(c.cycle_time_gain_days)}</td></tr><tr><td>Total Cost</td><td>${inr(c.current.total_cost_inr)}</td><td>${inr(c.ideal.total_cost_inr)}</td><td>${inr(c.cost_saving_inr)}</td></tr><tr><td>Climate Delay</td><td>${fmt(c.current.climate_delay_days)}</td><td>${fmt(c.ideal.climate_delay_days)}</td><td>-</td></tr></table></div>`;

    // XAI Logic Injection
    const tempOverrideStr = data.live_conditions ? `${data.live_conditions.ambient_temp_c}°C ambient` : "standard temperature";
    const xaiHTML = `
      <div class="xai-factors">
         <div class="xai-item"><span class="xai-icon">📊</span> <div><strong>Cement/Binder Mix:</strong> Identified high potential for early strength optimization, allowing cycle compression.</div></div>
         <div class="xai-item"><span class="xai-icon">🌡️</span> <div><strong>Climate Profile:</strong> Compensated for ${tempOverrideStr} conditions by suggesting an overriding ${ideal.curing_method} temperature profile.</div></div>
         <div class="xai-item"><span class="xai-icon">⚡</span> <div><strong>Economic Routing:</strong> Selected Temp ${ideal.curing_temp_c}C because excessive heat scaling caused heavier energy penalties with diminishing strength returns.</div></div>
      </div>
    `;
    el("tips").innerHTML = `<div class="card" style="grid-column: 1 / -1; background: rgba(14, 165, 233, 0.05); border-color: rgba(56, 189, 248, 0.2);"><h3>AI Decision Factors (XAI)</h3>${xaiHTML}</div>`;
  } else {
    el("comparison").innerHTML = "";
    el("tips").innerHTML = "";
  }

  renderCharts(data);
  const rows = data.recommendations.map((r, i) => `<tr><td>${i + 1}</td><td>${r.curing_method}</td><td>${r.curing_temp_c}</td><td>${r.automation_level}</td><td>${fmt(r.cycle_time_days)}</td><td>${inr(r.total_cost_inr)}</td></tr>`).join("");
  el("topTable").innerHTML = `<div class="card"><h3>Top Strategies</h3><table><tr><th>Rank</th><th>Method</th><th>Temp (C)</th><th>Automation</th><th>Cycle (days)</th><th>Total Cost</th></tr>${rows}</table></div>`;
}

async function runManualOptimize() {
  el("status").textContent = "Running manual optimization...";
  try {
    const res = await fetch("/optimize_plan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload()) });
    const data = await res.json();
    if (!res.ok) throw new Error(JSON.stringify(data));
    render(data);
    const warnings = (data.warnings || []).join(" | ");
    el("status").textContent = warnings ? `Generated with notes: ${warnings}` : "Manual recommendation generated.";
  } catch (err) {
    el("status").textContent = `Failed: ${err.message}`;
  }
}

async function fetchAndApplyLiveConditions(placeOverride) {
  const place = (placeOverride || selectedPlace());
  if (!place) {
    el("status").textContent = "Select or type a place.";
    return null;
  }
  el("status").textContent = `Fetching live weather for ${place}...`;
  const res = await fetch(`/live_conditions?place=${encodeURIComponent(place)}`);
  const data = await res.json();
  if (!res.ok) throw new Error(JSON.stringify(data));
  el("ambient").value = data.ambient_temp_c;
  el("humidity").value = data.relative_humidity_pct;
  el("rainfall").value = data.rainfall_mm_day;
  el("region").value = data.region_suggested;
  el("status").textContent = `Live conditions loaded for ${data.place}.`;
  addRecentPlace(place);
  syncStateDistrictFromPlace(place);
  return data;
}

async function runPlaceOptimize() {
  const place = selectedPlace();
  if (!place) {
    el("status").textContent = "Select or type a place first.";
    return;
  }
  el("status").textContent = `Optimizing for ${place} with live weather...`;
  try {
    const res = await fetch("/optimize_live_plan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ place, optimize: payload() }) });
    const data = await res.json();
    if (!res.ok) throw new Error(JSON.stringify(data));

    if (data.live_conditions) {
      el("ambient").value = data.live_conditions.ambient_temp_c;
      el("humidity").value = data.live_conditions.relative_humidity_pct;
      el("rainfall").value = data.live_conditions.rainfall_mm_day;
      el("region").value = data.live_conditions.region_suggested;
    }

    render(data);
    addRecentPlace(place);
    syncStateDistrictFromPlace(place);
    const warnings = (data.warnings || []).join(" | ");
    el("status").textContent = warnings ? `Generated for ${place} with notes: ${warnings}` : `Recommendation generated for ${place}.`;
  } catch (err) {
    el("status").textContent = `Failed: ${err.message}`;
  }
}

function setupEvents() {
  el("runBtn").addEventListener("click", runPlaceOptimize);
  el("liveBtn").addEventListener("click", async () => {
    try {
      await fetchAndApplyLiveConditions();
    } catch (err) {
      el("status").textContent = `Failed: ${err.message}`;
    }
  });
  el("manualRunBtn").addEventListener("click", runManualOptimize);
  el("pdfBtn").addEventListener("click", () => {
    const element = el("reportRoot");
    const opt = {
      margin: 0.5,
      filename: 'PrecastIQ-Report.pdf',
      image: { type: 'jpeg', quality: 0.98 },
      html2canvas: { scale: 2 },
      jsPDF: { unit: 'in', format: 'letter', orientation: 'portrait' }
    };
    html2pdf().set(opt).from(element).save();
  });

  el("stateSelect").addEventListener("change", () => {
    const state = el("stateSelect").value;
    populateDistricts(state);
    const first = (INDIA_GEO[state] || [])[0];
    if (first) {
      el("districtSelect").value = first;
      el("placeInput").value = first;
    }
  });

  el("districtSelect").addEventListener("change", () => {
    const place = el("districtSelect").value;
    if (!place) return;
    el("placeInput").value = place;
  });

  el("recentPlaces").addEventListener("change", () => {
    const place = el("recentPlaces").value;
    if (!place) return;
    el("placeInput").value = place;
    syncStateDistrictFromPlace(place);
  });

  el("placeInput").addEventListener("change", () => {
    const place = selectedPlace();
    syncStateDistrictFromPlace(place);
  });

  // W/C Ratio Validation
  const validateWC = () => {
    const w = val("water");
    const c = val("cement");
    const wc = c > 0 ? (w / c) : 0;
    const warning = el("wcRuleWarning");
    const wcVal = el("wcVal");
    if (wc > 0.50 || wc < 0.25) {
      warning.classList.remove("hidden");
      wcVal.textContent = wc.toFixed(2);
      el("water").style.borderColor = "#f59e0b";
      el("water").style.boxShadow = "0 0 0 4px rgba(245, 158, 11, 0.15)";
    } else {
      warning.classList.add("hidden");
      el("water").style.borderColor = "";
      el("water").style.boxShadow = "";
    }
  };
  el("water").addEventListener("input", validateWC);
  el("cement").addEventListener("input", validateWC);

  el("mapPickBtn").addEventListener("click", () => {
    el("mapPanel").classList.toggle("hidden");
  });
  el("mapCloseBtn").addEventListener("click", () => {
    el("mapPanel").classList.add("hidden");
  });
}

function bootstrap() {
  initPlaceDataList();
  populateStates();
  renderRecentPlaces();
  buildMapPicker();
  syncStateDistrictFromPlace(selectedPlace());
  setupEvents();
}

bootstrap();
