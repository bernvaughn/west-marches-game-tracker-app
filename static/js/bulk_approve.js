// Counts tick boxes, enforces the limit line, and enables/disables the Approve and Reject buttons.

(function () {
  function setDisabled(btns, value) {
    for (var i = 0; i < btns.length; i++) btns[i].disabled = value;
  }

  function update(form) {
    var limit = parseInt(form.getAttribute("data-wm-bulk-limit"), 10) || 50;
    var boxes = form.querySelectorAll('input[name="change_ids"]:checked');
    var count = boxes.length;
    var btns = form.querySelectorAll("[data-wm-bulk-action]");
    var line = form.querySelector('[data-wm-bulk-limit-line]');

    if (count === 0) {
      setDisabled(btns, true);
      if (line) line.hidden = true;
    } else if (count > limit) {
      setDisabled(btns, true);
      if (line) line.hidden = false;
    } else {
      setDisabled(btns, false);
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