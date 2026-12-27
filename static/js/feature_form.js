/* Feature form: show only the fields that fit the chosen kinds, and open folds that need it. */
(function () {
  "use strict";

  function updateChoice() {
    const select = document.getElementById("id_choice_kind");
    if (!select) return;
    document.querySelectorAll("[data-choice-for]").forEach(function (el) {
      const kinds = el.getAttribute("data-choice-for").split(/\s+/);
      el.hidden = kinds.indexOf(select.value) === -1;
    });
  }

  // data-show-for="field:value" or "field:*" (any non-empty value). Hidden fields still submit.
  function updateShowFor() {
    document.querySelectorAll("[data-show-for]").forEach(function (el) {
      const rule = el.getAttribute("data-show-for").split(":");
      const source = document.getElementById("id_" + rule[0]);
      const own = el.querySelector("select");
      const matches = source && (rule[1] === "*" ? source.value !== "" : source.value === rule[1]);
      const holdsValue = own && own.value !== "";
      el.hidden = !(matches || holdsValue || el.querySelector(".text-danger"));
    });
  }

  function openFoldsAround(target) {
    for (let el = target; el; el = el.parentElement) {
      if (el.tagName === "DETAILS") el.open = true;
    }
  }

  function openHashTarget() {
    if (!location.hash.length) return;
    const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (target) openFoldsAround(target);
  }

  document.addEventListener("DOMContentLoaded", function () {
    const choice = document.getElementById("id_choice_kind");
    if (choice) choice.addEventListener("change", updateChoice);
    document.querySelectorAll("[data-show-for]").forEach(function (el) {
      const name = el.getAttribute("data-show-for").split(":")[0];
      const source = document.getElementById("id_" + name);
      if (source) source.addEventListener("change", updateShowFor);
    });
    updateChoice();
    updateShowFor();
    openHashTarget();
    const error = document.querySelector("form.wm-form .text-danger, form.wm-form .errorlist");
    if (error) {
      openFoldsAround(error);
      error.scrollIntoView({ block: "center" });
    }
  });
  window.addEventListener("hashchange", openHashTarget);
})();
