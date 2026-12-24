/* Deck page navigation (Choices as cards).
   Left and right arrow keys and a sideways swipe follow the Back and Next
   links.  After a move, focus goes to the card heading.  Back and Next stay
   plain links, so the page works without this script. */
(function () {
  "use strict";

  var FLAG = "wm-deck-focus";
  var FLAG_MAX_AGE_MS = 10000;
  var SWIPE_MIN_PX = 60;
  var keysBound = false;

  function setFlag() {
    try {
      sessionStorage.setItem(FLAG, String(Date.now()));
    } catch (e) {
      /* Storage is blocked: the move still works, focus just stays put. */
    }
  }

  function takeFlag() {
    var stamp = 0;
    try {
      stamp = Number(sessionStorage.getItem(FLAG)) || 0;
      sessionStorage.removeItem(FLAG);
    } catch (e) {
      return false;
    }
    return stamp > 0 && Date.now() - stamp < FLAG_MAX_AGE_MS;
  }

  function go(link) {
    setFlag();
    window.location.assign(link.href);
  }

  function onKey(e) {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    var target = e.target;
    if (
      target &&
      target.closest &&
      target.closest('input, select, textarea, [contenteditable]:not([contenteditable="false"])')
    ) {
      return;
    }
    var link = document.querySelector(
      e.key === "ArrowLeft" ? "[data-wm-deck-back]" : "[data-wm-deck-next]"
    );
    if (!link) return;
    e.preventDefault();
    go(link);
  }

  function bindSwipe(el) {
    if (el.hasAttribute("data-wm-deck-bound")) return;
    el.setAttribute("data-wm-deck-bound", "1");
    var start = null;
    el.addEventListener("pointerdown", function (e) {
      if (e.pointerType === "mouse" || !e.isPrimary) return;
      start = { x: e.clientX, y: e.clientY, id: e.pointerId };
    });
    el.addEventListener("pointercancel", function () {
      start = null;
    });
    el.addEventListener("pointerup", function (e) {
      if (!start || start.id !== e.pointerId) return;
      var dx = e.clientX - start.x;
      var dy = e.clientY - start.y;
      start = null;
      if (Math.abs(dx) < SWIPE_MIN_PX || Math.abs(dx) <= 1.5 * Math.abs(dy)) return;
      var link = document.querySelector(dx < 0 ? "[data-wm-deck-next]" : "[data-wm-deck-back]");
      if (link) go(link);
    });
  }

  function init(root) {
    root = root && root.querySelectorAll ? root : document;
    root.querySelectorAll("[data-wm-deck-swipe]").forEach(bindSwipe);
    root.querySelectorAll("[data-wm-deck-back], [data-wm-deck-next]").forEach(function (a) {
      if (a.hasAttribute("data-wm-deck-bound")) return;
      a.setAttribute("data-wm-deck-bound", "1");
      a.addEventListener("click", setFlag);
    });
    root.querySelectorAll("form[data-wm-deck-form]").forEach(function (f) {
      if (f.hasAttribute("data-wm-deck-bound")) return;
      f.setAttribute("data-wm-deck-bound", "1");
      f.addEventListener("submit", setFlag);
    });
    if (!keysBound) {
      keysBound = true;
      document.addEventListener("keydown", onKey);
    }
    var heading = root.querySelector("[data-wm-deck-heading]");
    if (heading && takeFlag()) heading.focus();
  }

  var handLoaded = false;

  function loadHand() {
    var col = document.getElementById("deck-hand");
    var layout = document.querySelector("[data-wm-deck-layout]");
    var url = col && col.getAttribute("data-wm-deck-hand-url");
    if (!col || !layout || !url || !window.htmx || !window.matchMedia) return;
    var wide = window.matchMedia("(min-width: 992px)");
    function load() {
      if (handLoaded || !wide.matches) return;
      handLoaded = true;
      window.htmx
        .ajax("GET", url, { target: col, select: ".wm-choices", swap: "innerHTML" })
        .then(function () {
          if (!col.children.length) return;
          col.querySelectorAll("form:not([action])").forEach(function (f) {
            f.setAttribute("action", url);
          });
          layout.setAttribute("data-wm-deck-wide", "1");
        });
    }
    if (wide.matches) load();
    else wide.addEventListener("change", load);
  }

  function start() {
    init(document);
    loadHand();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
  document.addEventListener("htmx:load", function (e) {
    init(e.detail && e.detail.elt);
  });
})();
