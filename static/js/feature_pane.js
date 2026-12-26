(function () {
  "use strict";

  var wide = window.matchMedia("(min-width: 768px)");

  function show(row) {
    var list = row.closest("#sheet-feature-list");
    var pane = list && list.parentElement.querySelector(".wm-feature-pane");
    if (!pane) return;
    list.querySelectorAll("[aria-current]").forEach(function (el) {
      el.removeAttribute("aria-current");
    });
    row.setAttribute("aria-current", "true");
    var name = row.querySelector(".wm-build-name");
    var body = row.querySelector(".wm-build-body");
    pane.querySelector(".wm-feature-pane-title").textContent = name ? name.textContent : "";
    var target = pane.querySelector("[data-wm-pane-body]");
    target.innerHTML = body ? body.innerHTML : "";
  }

  document.addEventListener("click", function (event) {
    var summary = event.target.closest(".wm-build-summary");
    if (!summary || !wide.matches) return;
    var row = summary.closest("[data-wm-filter-keys]");
    if (!row || !row.closest("#sheet-feature-list")) return;
    event.preventDefault();
    show(row);
  });

  document.addEventListener("wm:filtered", function (event) {
    var list = event.target;
    if (!list.matches || !list.matches("#sheet-feature-list")) return;
    list.querySelectorAll("[data-wm-filter-group]").forEach(function (group) {
      var visible = group.querySelectorAll("[data-wm-filter-keys]:not([hidden])").length;
      group.hidden = visible === 0;
      var count = group.querySelector("[data-wm-group-count]");
      if (count) count.textContent = "(" + visible + ")";
    });
    var current = list.querySelector("[aria-current]");
    if (!current || current.hidden) {
      var first = list.querySelector("[data-wm-filter-keys]:not([hidden])");
      if (first) show(first);
    }
  });
})();
