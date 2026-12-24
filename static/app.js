// Plain UI helper: fill the 24 hourly RPS inputs from a selected template (no formulas).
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
