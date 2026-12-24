(function () {
  "use strict";

  function init() {
    var form = document.getElementById("hand-form");
    if (!form || form.dataset.handReady) return;
    form.dataset.handReady = "1";
    var limit = parseInt(form.dataset.pickCount, 10) || 1;
    var button = form.querySelector("[data-hand-submit]");
    var inputs = Array.prototype.slice.call(
      form.querySelectorAll(".wm-option-card__input")
    );
    var multiple = inputs.length > 0 && inputs[0].type === "checkbox";

    function update() {
      var count = inputs.filter(function (i) { return i.checked; }).length;
      var left = limit - count;
      if (multiple) {
        inputs.forEach(function (i) { i.disabled = left <= 0 && !i.checked; });
      }
      if (count === 0) {
        button.textContent = "Pick a card";
        button.disabled = true;
      } else {
        button.disabled = false;
        button.textContent = left > 0 ? "Pick " + left + " more" : "Confirm";
      }
    }

    form.addEventListener("change", update);
    if (multiple) {
      form.addEventListener("keydown", function (event) {
        var target = event.target;
        if (!target || target.type !== "checkbox") return;
        var step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
        if (!step) return;
        var open = inputs.filter(function (i) { return !i.disabled; });
        var at = open.indexOf(target);
        if (at < 0) return;
        event.preventDefault();
        open[(at + step + open.length) % open.length].focus();
      });
    }
    update();
  }

  document.addEventListener("DOMContentLoaded", init);
  document.addEventListener("htmx:load", init);
  if (document.readyState !== "loading") init();
})();
