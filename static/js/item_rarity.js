(function () {
  if (window.wmRarityHint) return;
  window.wmRarityHint = true;
  function update(select) {
    var form = select.form;
    if (!form) return;
    var hint = form.querySelector("[data-rarity-hint]");
    if (!hint) return;
    if (!hint._texts) {
      try { hint._texts = JSON.parse(hint.getAttribute("data-rarity-texts") || "{}"); }
      catch (err) { hint._texts = {}; }
    }
    var text = hint._texts[select.value] || hint._texts[""];
    if (text) hint.textContent = text;
  }
  function init() {
    document.querySelectorAll("select[data-rarity-select]").forEach(update);
  }
  document.addEventListener("change", function (e) {
    if (e.target.matches && e.target.matches("select[data-rarity-select]")) update(e.target);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && e.target.matches && e.target.matches("[data-ref-search]")) e.preventDefault();
  });
  document.addEventListener("DOMContentLoaded", init);
  document.body && document.body.addEventListener("htmx:afterSettle", init);
  document.addEventListener("htmx:afterSettle", init);
  init();
})();
