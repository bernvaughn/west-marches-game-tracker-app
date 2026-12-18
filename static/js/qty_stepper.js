// Plus and minus buttons for components/qty_stepper.html.
(function () {
  document.addEventListener("click", function (e) {
    var button = e.target.closest("[data-wm-stepper] [data-wm-step]");
    if (!button) return;
    var input = button.closest("[data-wm-stepper]").querySelector("input[type=number]");
    if (!input) return;
    var min = input.hasAttribute("min") ? parseInt(input.min, 10) : 1;
    var current = parseInt(input.value, 10);
    if (isNaN(current)) current = min;
    var next = Math.max(min, current + parseInt(button.dataset.wmStep, 10));
    if (input.hasAttribute("max")) next = Math.min(next, parseInt(input.max, 10));
    if (next === current && String(next) === input.value) return;
    input.value = String(next);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
})();
