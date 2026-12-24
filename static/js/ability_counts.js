(function () {
  "use strict";

  function update(box) {
    var selects = box.querySelectorAll("select");
    var used = {};
    selects.forEach(function (select) {
      if (select.value) used[select.value] = (used[select.value] || 0) + 1;
    });
    selects.forEach(function (select) {
      select.querySelectorAll("option[data-wm-total]").forEach(function (option) {
        var total = parseInt(option.getAttribute("data-wm-total"), 10);
        var left = Math.max(0, total - (used[option.value] || 0));
        option.textContent = option.value + " (" + left + " left)";
        option.disabled = left === 0 && option.value !== select.value;
      });
    });
  }

  function init() {
    document.querySelectorAll("[data-wm-score-counts]").forEach(function (box) {
      box.addEventListener("change", function () {
        update(box);
      });
      update(box);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
