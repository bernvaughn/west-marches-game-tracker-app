/* Character sheet, Inventory tab: the Junk fold opens and closes the junk rows.
   The handler sits on document, so it keeps working after the in-place refresh. */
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
})();
