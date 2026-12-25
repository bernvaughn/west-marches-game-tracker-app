/* Add entry, Add item and Remove on the downtime action form. */
(function () {
  if (window.__downtimeEntriesBound) return;
  window.__downtimeEntriesBound = true;
  var form = document.querySelector("[data-downtime-entries]");
  if (!form) return;

  function prepare(scope) {
    scope.querySelectorAll("[data-remove-row]").forEach(function (b) { b.hidden = false; });
    scope.querySelectorAll("[data-delete-fallback]").forEach(function (b) { b.hidden = true; });
  }

  function mount(container, html) {
    var holder = document.createElement("div");
    holder.innerHTML = html;
    var node = holder.firstElementChild;
    if (!node) return null;
    container.appendChild(node);
    prepare(node);
    if (typeof htmx !== "undefined") htmx.process(node);
    node.dispatchEvent(new CustomEvent("htmx:afterSwap", { bubbles: true, detail: { target: node } }));
    form.dispatchEvent(new Event("input", { bubbles: true }));
    return node;
  }

  function addEntry() {
    var tpl = form.querySelector("[data-entry-template]");
    var list = form.querySelector("[data-entry-list]");
    var total = document.getElementById("id_entries-TOTAL_FORMS");
    if (!tpl || !list || !total) return;
    var index = parseInt(total.value, 10) || 0;
    var row = mount(list, tpl.innerHTML.split("entries-__prefix__").join("entries-" + index));
    if (!row) return;
    total.value = index + 1;
    form.querySelectorAll("details[name='entries']").forEach(function (d) { d.open = d === row; });
    var label = row.querySelector("input[name$='-label']");
    if (label) label.focus();
  }

  function addItem(row) {
    var tpl = row.querySelector("[data-item-template]");
    var list = row.querySelector("[data-item-list]");
    var total = row.querySelector("[name$='-items-TOTAL_FORMS']");
    if (!tpl || !list || !total) return;
    var index = parseInt(total.value, 10) || 0;
    if (mount(list, tpl.innerHTML.split("__prefix__").join(String(index)))) total.value = index + 1;
  }

  function removeRow(btn) {
    var row = btn.closest("[data-item-row]") || btn.closest("[data-entry-row]");
    if (!row) return;
    var del = Array.prototype.find.call(
      row.querySelectorAll("input[type='checkbox'][name$='-DELETE']"),
      function (c) { return c.closest("[data-item-row], [data-entry-row]") === row; }
    );
    if (del) {
      del.checked = true;
      del.dispatchEvent(new Event("change", { bubbles: true }));
    }
    row.hidden = true;
  }

  form.addEventListener("click", function (event) {
    var t = event.target;
    if (!t.closest) return;
    if (t.closest("[data-add-entry]")) return addEntry();
    var add = t.closest("[data-add-item]");
    if (add) return addItem(add.closest("[data-entry-row]"));
    var rm = t.closest("[data-remove-row]");
    if (rm) removeRow(rm);
  });

  form.addEventListener("toggle", function (event) {
    var d = event.target;
    if (!d.matches || !d.matches("details[name='entries']") || !d.open) return;
    form.querySelectorAll("details[name='entries']").forEach(function (o) { if (o !== d) o.open = false; });
  }, true);

  form.addEventListener("invalid", function (event) {
    var d = event.target.closest && event.target.closest("details");
    while (d) {
      if (!d.open) d.open = true;
      d = d.parentElement && d.parentElement.closest("details");
    }
  }, true);

  prepare(form);
})();
