// Blocks a bulk tag submit when too many items are ticked.

(function () {
  document.addEventListener("DOMContentLoaded", function () {
    var form = document.querySelector("form.wm-bulk-tag");
    if (!form) return;
    form.addEventListener("submit", function (evt) {
      var limit = parseInt(form.getAttribute("data-wm-bulk-limit"), 10) || 500;
      var count = form.querySelectorAll('input[name="items"]:checked').length;
      var line = form.querySelector("[data-wm-bulk-limit-line]");
      if (count > limit) {
        evt.preventDefault();
        if (line) line.hidden = false;
      } else if (line) {
        line.hidden = true;
      }
    });
  });
})();
