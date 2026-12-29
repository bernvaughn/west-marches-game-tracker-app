(() => {
  const setup = () => {
  const form = document.getElementById("seating-form");
  if (!form) return;

  const status = document.getElementById("seating-status");
  for (const table of form.querySelectorAll("[data-seating-table]")) {
    const came = form.querySelector(`[data-seating-came][data-char="${table.dataset.char}"]`);
    table.addEventListener("change", () => {
      if (table.value && !came.checked) {
        came.checked = true;
        status.textContent = `${table.dataset.name} marked present.`;
      }
    });
    came.addEventListener("change", () => {
      status.textContent = "";
      if (!came.checked && table.value) {
        table.value = "";
        status.textContent = `${table.dataset.name} marked absent. Table cleared.`;
      }
    });
  }
  };
  setup();
  document.addEventListener("htmx:afterSwap", setup);
})();
