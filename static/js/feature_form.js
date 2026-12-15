/* Show only the parts of the feature form that match the chosen choice kind. */
(function () {
  "use strict";

  function update() {
    const select = document.getElementById("id_choice_kind");
    if (!select) return;
    document.querySelectorAll("[data-choice-for]").forEach(function (el) {
      const kinds = el.getAttribute("data-choice-for").split(/\s+/);
      el.hidden = kinds.indexOf(select.value) === -1;
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    const select = document.getElementById("id_choice_kind");
    if (!select) return;
    select.addEventListener("change", update);
    update();
  });
})();
