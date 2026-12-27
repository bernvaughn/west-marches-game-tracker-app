(function () {
  var LIMIT = 12;
  var tagFields = ["tags", "tags_added", "tags_removed", "require_all", "require_any", "require_none"];
  function init(root) {
    (root || document).querySelectorAll("div.wm-check-list--chips").forEach(function (list) {
      if (list.hasAttribute("data-tag-filter-ready")) return;
      var checkbox = list.querySelector('input[type="checkbox"]');
      if (!checkbox || !tagFields.includes(checkbox.name)) return;
      list.setAttribute("data-tag-filter-ready", "");
      var options = Array.prototype.slice.call(list.children);
      if (options.length <= LIMIT) return;
      var box = document.createElement("input");
      box.type = "search";
      box.className = "form-control mb-2";
      box.placeholder = "Filter tags";
      var legend = checkbox.name !== "tags" && list.parentElement.querySelector(":scope > legend");
      var label = legend ? "Filter tags: " + legend.textContent.trim() : "Filter tags";
      box.setAttribute("aria-label", label);
      box.autocomplete = "off";
      if (list.id) box.setAttribute("aria-controls", list.id);
      var empty = document.createElement("p");
      empty.className = "form-text";
      empty.setAttribute("aria-live", "polite");
      empty.hidden = true;
      empty.textContent = "No tags match.";
      list.parentNode.insertBefore(box, list);
      list.parentNode.insertBefore(empty, list.nextSibling);
      box.addEventListener("input", function () {
        var q = box.value.trim().toLowerCase();
        var shown = 0;
        options.forEach(function (opt) {
          var cb = opt.querySelector("input");
          var match = !q || opt.textContent.toLowerCase().indexOf(q) !== -1 || (cb && cb.checked);
          opt.hidden = !match;
          if (match) shown += 1;
        });
        empty.hidden = shown > 0;
      });
      box.addEventListener("keydown", function (e) {
        if (e.key === "Enter") e.preventDefault();
      });
    });
  }
  if (window.wmTagChipsInit) {
    window.wmTagChipsInit(document);
    return;
  }
  window.wmTagChipsInit = init;
  document.addEventListener("DOMContentLoaded", function () {
    init(document);
  });
  document.addEventListener("htmx:afterSettle", function () {
    init(document);
  });
  if (document.readyState !== "loading") init(document);
})();
