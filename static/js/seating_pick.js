(() => {
  function filter(table) {
    const query = table.querySelector("input[type=search]").value.trim().toLowerCase();
    let matches = 0;
    for (const row of table.querySelectorAll("[data-wm-seat-text]")) {
      const match = row.dataset.wmSeatText.toLowerCase().includes(query);
      if (match) matches++;
      row.hidden = !match && !row.querySelector("input").checked;
    }
    table.querySelector("[role=status]").hidden = !query || matches > 0;
  }

  function refresh(form) {
    const seats = new Map();
    for (const input of form.querySelectorAll("[data-wm-table] input:checked")) {
      seats.set(input.value, input.closest("[data-wm-table]").dataset.wmTable);
    }
    for (const table of form.querySelectorAll("[data-wm-table]")) {
      table.querySelector("[data-wm-search]").hidden = false;
      for (const row of table.querySelectorAll("[data-wm-seat-text]")) {
        const input = row.querySelector("input");
        const seat = seats.get(input.value);
        row.querySelector("[data-wm-other]").textContent = seat && !input.checked ? "At " + seat : "";
      }
      filter(table);
    }
  }

  function init() {
    const form = document.getElementById("seating-form");
    if (!form || form.dataset.ready) return;
    form.dataset.ready = "true";
    form.addEventListener("input", event => {
      if (event.target.type === "search") filter(event.target.closest("[data-wm-table]"));
    });
    form.addEventListener("keydown", event => {
      if (event.target.type === "search" && event.key === "Enter") event.preventDefault();
    });
    form.addEventListener("change", event => {
      const input = event.target;
      if (!input.matches("[data-wm-table] input[type=checkbox]")) return;
      if (input.checked) {
        for (const other of form.querySelectorAll("[data-wm-table] input:checked")) {
          if (other !== input && other.value === input.value) other.checked = false;
        }
      }
      refresh(form);
    });
    refresh(form);
  }

  document.addEventListener("htmx:afterSwap", init);
  init();
})();
