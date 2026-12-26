/* Character sheet, Inventory tab: the Junk fold opens and closes the junk rows, and the
   filter chips show only the matching rows. The handlers sit on document, so they keep
   working after the in-place refresh. */
(function () {
  "use strict";

  document.addEventListener("click", function (event) {
    const toggle = event.target.closest("[data-wm-inv-fold]");
    if (!toggle) return;
    const body = document.getElementById(toggle.getAttribute("aria-controls"));
    if (!body) return;
    const open = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    body.classList.toggle("is-open", open);
  });

  function matches(row, filter) {
    if (filter === "all") return true;
    if (filter === "magic") return row.dataset.invMagic === "1";
    if (filter === "for_sale") return row.dataset.invForSale === "1";
    return row.dataset.invGroup === filter;
  }

  document.addEventListener("click", function (event) {
    const chip = event.target.closest("[data-inv-filter]");
    if (!chip) return;
    const box = chip.closest("#sheet-inventory");
    if (!box) return;
    const filter = chip.dataset.invFilter;
    box.querySelectorAll("[data-inv-filter]").forEach(function (c) {
      c.setAttribute("aria-pressed", c === chip ? "true" : "false");
    });
    let shown = 0;
    box.querySelectorAll("tbody[data-inv-group-body]").forEach(function (body) {
      let visible = 0;
      body.querySelectorAll("tr:not(.wm-inv-group-head)").forEach(function (row) {
        const on = matches(row, filter);
        row.classList.toggle("wm-inv-off", !on);
        if (on) visible += 1;
      });
      body.classList.toggle("wm-inv-off", visible === 0);
      shown += visible;
      if (body.dataset.invGroupBody === "junk") {
        const head = box.querySelector("[data-inv-junk-head]");
        const toggle = box.querySelector("[data-wm-inv-fold]");
        if (head) head.classList.toggle("wm-inv-off", filter !== "all" && visible === 0);
        if (filter !== "all" && visible > 0) {
          body.classList.add("is-open");
          if (toggle) toggle.setAttribute("aria-expanded", "true");
        }
      }
    });
    const none = box.querySelector("[data-inv-none]");
    if (none) none.hidden = shown > 0;
  });
})();
