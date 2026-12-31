/* Table roster: save each row in place, sort in place. Page-level script.
   Without this script the forms and the sort link still work as plain pages. */
(function () {
  var table = document.querySelector("[data-wm-roster]");
  if (!table || table.hasAttribute("data-wm-roster-live")) return;
  table.setAttribute("data-wm-roster-live", "");
  var body = table.tBodies[0];
  var chains = {};

  var all = document.querySelector("[data-wm-roster-about-all]");
  var about = "[data-wm-roster-about]";

  function expand(button, open) {
    var notes = document.getElementById(button.getAttribute("aria-controls"));
    button.hidden = false;
    button.setAttribute("aria-expanded", String(open));
    notes.classList.toggle("wm-roster-collapsed", !open);
  }

  function updateAll() {
    var closed = body.querySelector(about + '[aria-expanded="false"]');
    all.textContent = closed ? "Open all" : "Close all";
  }

  if (all) {
    body.querySelectorAll(about).forEach(function (button) {
      expand(button, false);
    });
    all.hidden = false;
    all.addEventListener("click", function () {
      var open = !!body.querySelector(about + '[aria-expanded="false"]');
      body.querySelectorAll(about).forEach(function (button) {
        expand(button, open);
      });
      updateAll();
    });
    body.addEventListener("click", function (event) {
      var button = event.target.closest(about);
      if (!button) return;
      expand(button, button.getAttribute("aria-expanded") === "false");
      updateAll();
    });
  }

  function num(value) {
    return value === "" || value === undefined ? null : parseInt(value, 10);
  }

  function sortKey(row) {
    var d = row.dataset;
    var name = (d.name || "").toLowerCase();
    var roll = num(d.roll);
    if (roll === null) return [d.guest ? 2 : 1, 0, 0, name, d.key];
    var bonus = num(d.bonus);
    return [0, -roll, -(bonus === null ? -999 : bonus), name, d.key];
  }

  function compare(a, b) {
    var ka = sortKey(a);
    var kb = sortKey(b);
    for (var i = 0; i < ka.length; i++) {
      if (ka[i] < kb[i]) return -1;
      if (ka[i] > kb[i]) return 1;
    }
    return 0;
  }

  function sortRows() {
    Array.from(body.querySelectorAll("tr[data-key]")).sort(compare).forEach(function (row) {
      body.appendChild(row);
      var notes = document.getElementById("about-" + row.dataset.key);
      if (notes) body.appendChild(notes);
    });
  }

  function parseRow(text) {
    var doc = new DOMParser().parseFromString("<table><tbody>" + text + "</tbody></table>", "text/html");
    return doc.querySelector("tr");
  }

  function showError(form, text) {
    var cell = form.closest("td, th");
    var box = cell.querySelector(".wm-roster-error");
    if (!box) {
      box = document.createElement("div");
      box.className = "wm-roster-error";
      box.setAttribute("role", "alert");
      cell.appendChild(box);
    }
    box.textContent = text;
  }

  function clearError(form) {
    var box = form.closest("td, th").querySelector(".wm-roster-error");
    if (box) box.remove();
  }

  function swap(oldRow, newRow) {
    var active = document.activeElement;
    var carried = null;
    if (active && oldRow.contains(active) && active.matches("input[type=text], input[type=number], input:not([type])")) {
      var k = active.getAttribute("data-wm-focus-key");
      if (k && active.value !== active.defaultValue) carried = { key: k, value: active.value };
    }
    var details = oldRow.querySelector("details");
    var wasOpen = details && details.open;
    var button = newRow.querySelector(about);
    var notes = document.getElementById("about-" + oldRow.dataset.key);
    if (button && notes) {
      expand(button, !notes.classList.contains("wm-roster-collapsed"));
    } else if (notes) {
      notes.remove();
    }
    oldRow.replaceWith(newRow);
    if (active && active.matches(about) && button) button.focus();
    if (wasOpen) newRow.querySelector("details").open = true;
    if (carried) {
      var el = newRow.querySelector('[data-wm-focus-key="' + CSS.escape(carried.key) + '"]');
      if (el) el.value = carried.value;
    }
    if (table.getAttribute("data-sort")) sortRows();
    newRow.dispatchEvent(new CustomEvent("htmx:afterSwap", { bubbles: true, detail: { target: newRow } }));
  }

  function save(form, submitter) {
    var data = new FormData(form, submitter || undefined);
    var row = form.closest("tr");
    var key = row.dataset.key;
    var url = form.getAttribute("action");
    var run = function () {
      return fetch(url, {
        method: "POST",
        body: data,
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin",
      })
        .then(function (resp) {
          return resp.text().then(function (text) {
            if (!resp.ok) {
              showError(form, resp.status === 400 && text ? text : "Could not save. Try again.");
              return;
            }
            var current = document.getElementById("row-" + key) || row;
            swap(current, parseRow(text));
          });
        })
        .catch(function () {
          showError(form, "Could not save. Check your connection and try again.");
        });
    };
    chains[key] = (chains[key] || Promise.resolve()).then(run);
  }

  table.addEventListener("submit", function (evt) {
    evt.preventDefault();
    var form = evt.target;
    clearError(form);
    save(form, evt.submitter);
  });

  table.addEventListener("change", function (evt) {
    var el = evt.target;
    var form = el.form;
    if (!form || el.type === "hidden") return;
    form.requestSubmit(form.querySelector(".wm-roster-save") || undefined);
  });

  var link = document.querySelector("[data-wm-roster-sort]");
  if (link) {
    link.addEventListener("click", function (evt) {
      if (evt.metaKey || evt.ctrlKey || evt.shiftKey) return;
      evt.preventDefault();
      table.setAttribute("data-sort", "1");
      sortRows();
      if (window.history && history.replaceState) history.replaceState(null, "", link.getAttribute("href"));
      link.textContent = "Sort by name";
      link.setAttribute("href", link.getAttribute("data-unsorted-url"));
      link.removeAttribute("data-wm-roster-sort");
      link.replaceWith(link.cloneNode(true));
    });
  }
})();
