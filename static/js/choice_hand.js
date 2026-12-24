(function () {
  "use strict";

  // Stacks: open one group at a time, search every group, and keep the Picked line current.
  // Returns a function that rebuilds the Picked line, or null when the page has no stacks.
  function initStacks(form, inputs) {
    var search = form.querySelector("[data-stack-search]");
    if (!search) return null;
    var field = search.querySelector("input");
    var bar = form.querySelector("[data-stack-bar]");
    var groups = Array.prototype.slice.call(form.querySelectorAll("[data-stack-group]"));
    var cards = Array.prototype.slice.call(form.querySelectorAll("[data-stack-card]"));
    var buttons = bar ? Array.prototype.slice.call(bar.querySelectorAll(".wm-option-stack")) : [];
    var found = document.getElementById("stack-found");
    var empty = form.querySelector("[data-stack-empty]");
    var line = document.getElementById("stack-picked");
    var fieldset = form.querySelector("fieldset");
    var openId = null;

    function openStack(id) {
      openId = id;
      groups.forEach(function (g) { g.hidden = groups.length > 1 && g.id !== id; });
      buttons.forEach(function (b) {
        b.setAttribute("aria-expanded", b.getAttribute("aria-controls") === id ? "true" : "false");
      });
    }

    function rebuildPicked() {
      Array.prototype.slice.call(line.querySelectorAll(".wm-badge")).forEach(function (n) {
        n.remove();
      });
      inputs.forEach(function (i) {
        if (!i.checked) return;
        var chip = document.createElement("span");
        chip.className = "wm-badge wm-badge--success";
        chip.textContent = i.closest("[data-stack-card]").dataset.name;
        line.appendChild(chip);
      });
    }

    function runSearch() {
      var query = field.value.trim().toLowerCase();
      if (!query) {
        cards.forEach(function (c) { c.hidden = false; });
        fieldset.classList.remove("wm-stacks-searching");
        found.textContent = "";
        empty.hidden = true;
        if (groups.length > 1) openStack(openId);
        else groups.forEach(function (g) { g.hidden = false; });
        return;
      }
      var count = 0;
      cards.forEach(function (c) {
        var match = c.dataset.search.indexOf(query) !== -1;
        c.hidden = !match;
        if (match) count += 1;
      });
      groups.forEach(function (g) {
        g.hidden = !g.querySelector("[data-stack-card]:not([hidden])");
      });
      buttons.forEach(function (b) { b.setAttribute("aria-expanded", "false"); });
      fieldset.classList.add("wm-stacks-searching");
      found.textContent = count ? count + " found" : "Nothing found";
      empty.hidden = count !== 0;
    }

    search.hidden = false;
    if (bar) bar.hidden = false;
    fieldset.classList.add("wm-stacks-ready");
    if (groups.length > 1) {
      var first = groups.filter(function (g) { return g.querySelector("input:checked"); })[0];
      openStack((first || groups[0]).id);
      buttons.forEach(function (b) {
        b.addEventListener("click", function () {
          var id = b.getAttribute("aria-controls");
          if (field.value.trim()) {
            field.value = "";
            runSearch();
          }
          if (id !== openId || b.getAttribute("aria-expanded") !== "true") openStack(id);
        });
      });
    }
    field.addEventListener("input", runSearch);
    field.addEventListener("change", function (event) { event.stopPropagation(); });
    field.addEventListener("keydown", function (event) {
      if (event.key === "Enter") event.preventDefault();
    });
    return rebuildPicked;
  }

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

    var picked = initStacks(form, inputs);
    form.addEventListener("change", function () {
      update();
      if (picked) picked();
    });
    if (multiple) {
      form.addEventListener("keydown", function (event) {
        var target = event.target;
        if (!target || target.type !== "checkbox") return;
        var step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
        if (!step) return;
        var open = inputs.filter(function (i) {
          return !i.disabled && i.offsetParent !== null;
        });
        var at = open.indexOf(target);
        if (at < 0) return;
        event.preventDefault();
        open[(at + step + open.length) % open.length].focus();
      });
    }
    update();

    var sending = false;
    var released = false;

    function reset() {
      sending = false;
      released = false;
      inputs.forEach(function (i) {
        var card = i.closest(".wm-option-card");
        if (card) card.classList.remove("wm-option-card--sent");
      });
    }

    form.addEventListener("submit", function (evt) {
      if (released) return;
      if (sending) {
        evt.preventDefault();
        return;
      }
      var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      var checked = inputs.filter(function (i) { return i.checked; });
      if (still || !checked.length || !form.requestSubmit) return;
      evt.preventDefault();
      sending = true;
      var submitter = evt.submitter || button;
      var cards = checked.map(function (i) { return i.closest(".wm-option-card"); });
      cards.forEach(function (c) { if (c) c.classList.add("wm-option-card--sent"); });
      var done = false;
      function go() {
        if (done) return;
        done = true;
        if (!form.checkValidity()) {
          reset();
          form.reportValidity();
          return;
        }
        released = true;
        form.requestSubmit(submitter);
      }
      var face = cards[0] && cards[0].querySelector(".wm-option-card__face");
      if (face) face.addEventListener("animationend", go, { once: true });
      window.setTimeout(go, 500);
    });

    window.addEventListener("pageshow", function (evt) {
      if (evt.persisted) reset();
    });
  }

  document.addEventListener("DOMContentLoaded", init);
  document.addEventListener("htmx:load", init);
  if (document.readyState !== "loading") init();
})();
