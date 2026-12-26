/* Skills box on a phone: order chips and the "N more skills" control.
   Choice kept in localStorage key "wmSkillOrder". Delegated, so it works on htmx-loaded panels. */
(function () {
  "use strict";
  var KEY = "wmSkillOrder";

  function read() {
    try { return window.localStorage.getItem(KEY); } catch (e) { return null; }
  }
  function write(value) {
    try { window.localStorage.setItem(KEY, value); } catch (e) { /* storage blocked */ }
  }
  function num(li, name) { return parseInt(li.getAttribute(name), 10) || 0; }

  function apply(root, order) {
    var main = root.querySelector("[data-wm-skill-list]");
    var rest = root.querySelector("[data-wm-skill-rest]");
    var more = root.querySelector("[data-wm-skill-more]");
    if (!main) { return; }
    var state = root.wmSkillState;
    if (!state) {
      state = root.wmSkillState = {
        mainRows: Array.prototype.slice.call(main.children),
        restRows: rest ? Array.prototype.slice.call(rest.children) : []
      };
    }
    var all = state.mainRows.concat(state.restRows);
    var radios = root.querySelectorAll("input[type=radio]");
    Array.prototype.forEach.call(radios, function (r) { r.checked = r.value === order; });
    var frag = document.createDocumentFragment();
    if (order === "trained") {
      state.mainRows.forEach(function (li) { frag.appendChild(li); });
      main.appendChild(frag);
      if (rest) {
        state.restRows.forEach(function (li) { frag.appendChild(li); });
        rest.appendChild(frag);
        rest.hidden = true;
      }
      if (more) { more.hidden = false; more.setAttribute("aria-expanded", "false"); }
      return;
    }
    var sorted = all.slice().sort(function (a, b) {
      if (order === "ability") {
        var d = num(a, "data-ability") - num(b, "data-ability");
        if (d) { return d; }
      }
      return num(a, "data-alpha") - num(b, "data-alpha");
    });
    sorted.forEach(function (li) { frag.appendChild(li); });
    main.appendChild(frag);
    if (rest) { rest.hidden = true; }
    if (more) { more.hidden = true; }
  }

  function applyAll(scope) {
    var saved = read();
    if (saved !== "alpha" && saved !== "ability") { return; }
    Array.prototype.forEach.call((scope || document).querySelectorAll("[data-wm-skills]"), function (root) {
      apply(root, saved);
    });
  }

  document.addEventListener("change", function (event) {
    var input = event.target;
    if (!input.matches || !input.matches("[data-wm-skills] input[type=radio]")) { return; }
    var root = input.closest("[data-wm-skills]");
    write(input.value);
    apply(root, input.value);
  });

  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-wm-skill-more]");
    if (!button) { return; }
    var root = button.closest("[data-wm-skills]");
    var rest = root.querySelector("[data-wm-skill-rest]");
    if (!rest) { return; }
    var open = rest.hidden;
    rest.hidden = !open;
    button.setAttribute("aria-expanded", open ? "true" : "false");
  });

  document.addEventListener("DOMContentLoaded", function () { applyAll(document); });
  document.addEventListener("htmx:load", function (event) { applyAll(event.target || document); });
})();
