(function () {
  "use strict";

  var card = document.querySelector("[data-wm-level-up]");
  if (!card) return;

  // Show once: a reload of this page gives the plain sheet.
  try {
    var url = new URL(window.location.href);
    if (url.searchParams.has("leveled")) {
      url.searchParams.delete("leveled");
      window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
    }
  } catch (e) {
    /* Old browser: leave the URL alone. */
  }

  var button = card.querySelector("[data-wm-level-up-dismiss]");
  if (!button) return;
  button.addEventListener("click", function () {
    var next =
      document.getElementById("sheet-combat") ||
      document.querySelector(".wm-xp-section") ||
      document.querySelector("main h1") ||
      document.querySelector("main");
    card.remove();
    if (next) {
      if (!next.hasAttribute("tabindex")) next.setAttribute("tabindex", "-1");
      next.focus();
    }
  });
})();
