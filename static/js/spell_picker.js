/* Choose spells: live tally and search and filters.
   Without this script the page still works: the tally shows the server counts
   and the filter bar stays hidden. Filters only hide cards; they never change
   a tick, and a hidden box still posts. */
(function () {
  if (window.spellPickerRegistered) return;
  window.spellPickerRegistered = true;

  function tally() {
    document.querySelectorAll("[data-tally-field]").forEach(function (item) {
      var name = item.dataset.tallyField;
      var saved = parseInt(item.dataset.saved, 10) || 0;
      var limit = item.dataset.limit === "" ? null : parseInt(item.dataset.limit, 10);
      var ticked = document.querySelectorAll(
        'input[name="' + name + '"][form="spells-pick-form"]:checked'
      ).length;
      var total = saved + ticked;
      item.querySelector("[data-tally-total]").textContent = total;
      var left = item.querySelector("[data-tally-left]");
      if (left && limit !== null) {
        left.textContent =
          total > limit ? total - limit + " too many" : limit - total + " left";
      }
      item.classList.toggle("is-over", limit !== null && total > limit);
      item.querySelector("[data-tally-new]").textContent = ticked ? ", " + ticked + " new" : "";
    });
  }

  function filter() {
    var q = document.getElementById("spell-q");
    var level = document.getElementById("spell-level");
    var school = document.getElementById("spell-school");
    if (!q || !level || !school) return;
    var text = q.value.trim().toLowerCase();
    var shown = 0;
    var all = 0;
    document.querySelectorAll("[data-spell-card]").forEach(function (card) {
      var match =
        (!text || (card.dataset.name || "").indexOf(text) !== -1) &&
        (!level.value || card.dataset.level === level.value) &&
        (!school.value || card.dataset.school === school.value);
      card.hidden = !match;
      all += 1;
      if (match) shown += 1;
    });
    document.querySelectorAll("[data-spell-group]").forEach(function (group) {
      group.hidden = !group.querySelector("[data-spell-card]:not([hidden])");
    });
    document.querySelectorAll("[data-spell-list]").forEach(function (list) {
      var empty = list.querySelector("[data-spell-empty]");
      if (empty) empty.hidden = !!list.querySelector("[data-spell-card]:not([hidden])");
    });
    var count = document.querySelector("[data-spell-count]");
    if (count) count.textContent = "Showing " + shown + " of " + all;
  }

  function init() {
    var bar = document.querySelector("[data-spell-filters]");
    if (bar) {
      bar.hidden = false;
      bar.addEventListener("input", filter);
      bar.addEventListener("change", filter);
      var clear = bar.querySelector("[data-spell-clear]");
      if (clear) {
        clear.addEventListener("click", function () {
          document.getElementById("spell-q").value = "";
          document.getElementById("spell-level").value = "";
          document.getElementById("spell-school").value = "";
          filter();
        });
      }
      filter();
    }
    document.addEventListener("change", function (e) {
      if (e.target && e.target.matches && e.target.matches('input[form="spells-pick-form"]')) {
        tally();
      }
    });
    tally();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
