// Counts tick boxes, enforces the limit line, and enables/disables the Approve button.

(function () {
  function update(form) {
    var limit = parseInt(form.getAttribute("data-wm-bulk-limit"), 10) || 50;
    var boxes = form.querySelectorAll('input[name="change_ids"]:checked');
    var count = boxes.length;
    var btn = form.querySelector('[hx-post][hx-target="#app-modal .modal-content"]');
    var line = form.querySelector('[data-wm-bulk-limit-line]');

    if (count === 0) {
      if (btn) btn.disabled = true;
      if (line) line.hidden = true;
    } else if (count > limit) {
      if (btn) btn.disabled = true;
      if (line) line.hidden = false;
    } else {
      if (btn) btn.disabled = false;
      if (line) line.hidden = true;
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var form = document.getElementById("wm-bulk-form");
    if (!form) return;

    // Initial state
    update(form);

    // Listen to change and click on the form
    // Click catches Select all / Clear which set checked without change event
    form.addEventListener("change", function () {
      update(form);
    });
    form.addEventListener("click", function () {
      update(form);
    });

    // Back button restores ticks
    window.addEventListener("pageshow", function (evt) {
      if (evt.persisted) {
        update(form);
      }
    });
  });
})();