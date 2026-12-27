(function () {
  "use strict";

  for (const input of document.querySelectorAll("[data-wm-row-filter]")) {
    const bodies = input.dataset.wmRowFilter.split(" ").map((id) => document.getElementById(id));
    const note = document.createElement("p");
    note.setAttribute("role", "status");
    input.after(note);

    function filter() {
      const query = input.value.trim().toLowerCase();
      let matches = 0;
      for (const body of bodies) {
        if (query && body.hasAttribute("data-wm-phone-limit")) {
          body.setAttribute("data-wm-phone-open", "");
          document.querySelector('[data-wm-phone-more][aria-controls="' + body.id + '"]')?.remove();
        }
        for (const row of body.rows) {
          row.hidden = query !== "" && !row.dataset.wmFilterText?.toLowerCase().includes(query);
          if (!row.hidden) matches++;
        }
      }
      note.textContent = query && !matches ? "No lines match." : "";
    }

    input.addEventListener("input", filter);
    filter();
  }
})();
