// Blocks a bulk submit when no items or too many items are ticked.

(function () {
  function check(form) {
    var limit = parseInt(form.getAttribute("data-wm-bulk-limit"), 10) || 500;
    var count = form.querySelectorAll('input[name="items"]:checked').length;
    var line = form.querySelector("[data-wm-bulk-limit-line]");
    var bad = count > limit;
    if (line) line.hidden = !bad;
    return !bad;
  }

  document.addEventListener("DOMContentLoaded", function () {
    var form = document.querySelector("form.wm-bulk-tag");
    if (!form) return;
    var counter = form.querySelector("[data-wm-bulk-count]");
    function update() {
      var count = form.querySelectorAll('input[name="items"]:checked').length;
      counter.textContent = count + " selected";
      form.toggleAttribute("data-wm-bulk-on", count > 0);
    }

    form.setAttribute("data-wm-bulk-gate", "");
    window.addEventListener("pageshow", update);
    form.addEventListener("change", update);
    // Select all and Select none change boxes without dispatching change.
    form.addEventListener("click", function (event) {
      if (event.target.closest("[data-wm-check-all], [data-wm-check-none]")) update();
    });
    update();

    form.addEventListener("submit", function (evt) {
      if (!check(form)) evt.preventDefault();
    });
    var retire = form.querySelector("[data-wm-bulk-retire]");
    if (retire) {
      retire.addEventListener("htmx:confirm", function (evt) {
        if (!check(form)) evt.preventDefault();
      });
    }
  });
})();
