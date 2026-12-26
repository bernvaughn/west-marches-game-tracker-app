(function () {
  "use strict";

  document.addEventListener("click", function (event) {
    var chip = event.target.closest("[data-wm-filter]");
    if (!chip) return;
    var bar = chip.closest("[data-wm-filter-target]");
    var target = bar && document.querySelector(bar.dataset.wmFilterTarget);
    if (!target) return;
    var key = chip.dataset.wmFilter;
    bar.querySelectorAll("[data-wm-filter]").forEach(function (other) {
      other.setAttribute("aria-pressed", other === chip ? "true" : "false");
    });
    target.querySelectorAll("[data-wm-filter-keys]").forEach(function (item) {
      var keys = item.dataset.wmFilterKeys.split(" ");
      item.hidden = key !== "all" && keys.indexOf(key) === -1;
    });
    target.dispatchEvent(new CustomEvent("wm:filtered", { bubbles: true }));
  });
})();
