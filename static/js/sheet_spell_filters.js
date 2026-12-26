(function () {
  "use strict";

  function matches(details, filter) {
    if (filter === "all") return true;
    if (filter === "concentration") return details.dataset.concentration === "1";
    if (filter === "ritual") return details.dataset.ritual === "1";
    return "level-" + details.dataset.level === filter;
  }

  function off(el, hide) {
    el.classList.toggle("wm-spell-off", hide);
  }

  document.addEventListener("click", function (event) {
    var chip = event.target.closest("[data-spell-filter]");
    if (!chip) return;
    var panel = chip.closest(".wm-sheet-spells");
    if (!panel) return;
    var filter = chip.dataset.spellFilter;
    panel.querySelectorAll("[data-spell-filter]").forEach(function (other) {
      other.setAttribute("aria-pressed", other === chip ? "true" : "false");
    });
    var any = false;
    panel.querySelectorAll(".wm-sheet-spell-item").forEach(function (item) {
      var details = item.querySelector("details[data-level]");
      var show = !details || matches(details, filter);
      off(item, !show);
      any = any || show;
    });
    panel.querySelectorAll("[data-spell-group]").forEach(function (group) {
      off(group, !group.querySelector(".wm-sheet-spell-item:not(.wm-spell-off)"));
    });
    panel.querySelectorAll(".wm-spell-block").forEach(function (block) {
      var hasGroups = block.querySelector("[data-spell-group]");
      off(block, filter !== "all" && !!hasGroups && !block.querySelector("[data-spell-group]:not(.wm-spell-off)"));
    });
    panel.querySelectorAll("[data-spell-extra]").forEach(function (el) {
      off(el, filter !== "all");
    });
    var none = panel.querySelector("[data-spell-none]");
    if (none) none.hidden = any;
  });
})();
