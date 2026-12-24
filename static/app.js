// Plain UI helpers only: template filler and Chart.js renderer for precomputed data (no formulas).
document.addEventListener("click", (event) => {
  const btn = event.target.closest("[data-template-key]");
  if (!btn) return;

  const rps = JSON.parse(btn.dataset.rps);
  const templateInput = document.getElementById("template-input");
  if (templateInput) {
    templateInput.value = btn.dataset.templateKey;
  }

  rps.forEach((value, hour) => {
    const input = document.getElementById(`rps-${hour}`);
    if (input) input.value = String(value);
  });

  document.querySelectorAll("[data-template-key]").forEach((el) => {
    el.classList.toggle("active", el === btn);
  });
});

function formatHourList(hours) {
  return hours.length ? hours.join(", ") : "None";
}

function initSimulatorChart() {
  const dataEl = document.getElementById("simulations-data");
  const canvas = document.getElementById("scaling-chart");
  const selector = document.getElementById("sim-selector");
  if (!dataEl || !canvas || !selector || typeof Chart === "undefined") return;

  const simulations = JSON.parse(dataEl.textContent);
  const wasteEl = document.getElementById("sim-waste");
  const savedEl = document.getElementById("sim-saved");
  const breachEl = document.getElementById("sim-breaches");
  const overloadedEl = document.getElementById("sim-overloaded");

  const makePointColors = (sim) =>
    sim.hours.map((h) => (sim.breach_hours.includes(h) ? "#b91c1c" : "#0f766e"));
  const makePointRadii = (sim) =>
    sim.hours.map((h) => (sim.breach_hours.includes(h) ? 6 : 2));

  const initial = simulations[selector.value];
  const chart = new Chart(canvas, {
    type: "line",
    data: {
      labels: initial.hours.map((h) => `${String(h).padStart(2, "0")}:00`),
      datasets: [
        {
          label: "Instances needed",
          data: initial.need,
          borderColor: "#111514",
          backgroundColor: "rgba(110, 240, 28, 0.18)",
          borderWidth: 2,
          stepped: true,
          fill: true,
          pointRadius: 2,
        },
        {
          label: "Serving capacity (1h lag)",
          data: initial.serving,
          borderColor: "#0d8a72",
          borderWidth: 2,
          borderDash: [5, 4],
          stepped: true,
          fill: false,
          pointBackgroundColor: makePointColors(initial),
          pointBorderColor: makePointColors(initial),
          pointRadius: makePointRadii(initial),
        },
        {
          label: "Fixed peak provisioning",
          data: initial.fixed,
          borderColor: "#7c8b85",
          borderWidth: 2,
          borderDash: [2, 4],
          fill: false,
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: {
        y: {
          beginAtZero: true,
          ticks: { precision: 0 },
          title: { display: true, text: "Instances" },
        },
        x: {
          title: { display: true, text: "Hour of day" },
        },
      },
      plugins: {
        legend: { position: "bottom" },
        tooltip: {
          callbacks: {
            afterBody: (items) => {
              const sim = simulations[selector.value];
              const hour = items[0].dataIndex;
              if (sim.overloaded_hours.includes(hour)) {
                return "Status: SLA breach & overloaded";
              }
              if (sim.breach_hours.includes(hour)) {
                return "Status: SLA breach (serving < need)";
              }
              return "";
            },
          },
        },
      },
    },
  });

  selector.addEventListener("change", () => {
    const sim = simulations[selector.value];
    if (!sim) return;

    wasteEl.textContent = sim.waste_pct;
    savedEl.textContent = sim.money_saved;
    breachEl.textContent = formatHourList(sim.breach_hours);
    breachEl.classList.toggle("text-danger", sim.breach_hours.length > 0);
    overloadedEl.textContent = formatHourList(sim.overloaded_hours);
    overloadedEl.classList.toggle("text-danger", sim.overloaded_hours.length > 0);

    chart.data.datasets[0].data = sim.need;
    chart.data.datasets[1].data = sim.serving;
    chart.data.datasets[1].pointBackgroundColor = makePointColors(sim);
    chart.data.datasets[1].pointBorderColor = makePointColors(sim);
    chart.data.datasets[1].pointRadius = makePointRadii(sim);
    chart.data.datasets[2].data = sim.fixed;
    chart.update();
  });
}

document.addEventListener("click", (event) => {
  const copyBtn = event.target.closest("[data-copy-target]");
  if (!copyBtn) return;
  const target = document.getElementById(copyBtn.dataset.copyTarget);
  if (!target) return;
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(target.value).then(() => {
      const prev = copyBtn.textContent;
      copyBtn.textContent = "Copied!";
      setTimeout(() => { copyBtn.textContent = prev; }, 1500);
    });
  } else {
    target.select();
  }
});

document.addEventListener("click", (event) => {
  if (event.target.closest("[data-print-report]")) {
    window.print();
  }
});

function initBreakEvenChart() {
  const dataEl = document.getElementById("breakeven-data");
  const canvas = document.getElementById("breakeven-chart");
  if (!dataEl || !canvas || typeof Chart === "undefined") return;

  const be = JSON.parse(dataEl.textContent);
  const crossMonth = be.break_even_month;

  new Chart(canvas, {
    type: "line",
    data: {
      labels: be.months.map((m) => `M${m}`),
      datasets: [
        {
          label: "On-premise cumulative cost",
          data: be.on_prem_cumulative,
          borderColor: "#111514",
          borderWidth: 2,
          fill: false,
          pointRadius: be.months.map((m) => (m === crossMonth ? 6 : 2)),
          pointBackgroundColor: be.months.map((m) => (m === crossMonth ? "#b91c1c" : "#111514")),
        },
        {
          label: `${be.cloud_label} cumulative cost`,
          data: be.cloud_cumulative,
          borderColor: "#0d8a72",
          borderWidth: 2,
          fill: false,
          pointRadius: be.months.map((m) => (m === crossMonth ? 6 : 2)),
          pointBackgroundColor: be.months.map((m) => (m === crossMonth ? "#b91c1c" : "#0d8a72")),
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: {
        y: {
          beginAtZero: true,
          title: { display: true, text: "Cumulative cost (₹)" },
        },
        x: {
          title: { display: true, text: "Month" },
        },
      },
      plugins: {
        legend: { position: "bottom" },
        tooltip: {
          callbacks: {
            label: (ctx) => `${ctx.dataset.label}: ₹${Number(ctx.parsed.y).toLocaleString("en-IN")}`,
            afterBody: (items) => {
              const month = be.months[items[0].dataIndex];
              return month === crossMonth ? "Break-even point (on-prem cheaper)" : "";
            },
          },
        },
      },
    },
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initSimulatorChart();
  initBreakEvenChart();
});
