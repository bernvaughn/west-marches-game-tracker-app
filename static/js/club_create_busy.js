(function () {
  "use strict";
  var zone = document.querySelector("select[data-pick-browser-zone]");
  var form = zone && zone.form;
  if (!form) return;
  // submit_once.js releases its guard after a few seconds. Creating a club
  // takes longer, so this script holds the button until the page changes.
  form.setAttribute("data-no-busy", "");
  var button = form.querySelector('button[type="submit"]');
  if (!button) return;
  var idleText = button.textContent;
  var sent = false;

  form.addEventListener("submit", function (event) {
    if (sent) {
      event.preventDefault();
      return;
    }
    if (event.defaultPrevented) return;
    sent = true;
    button.textContent = "Creating the club…";
    button.setAttribute("aria-busy", "true");
    // Disable on the next tick so the browser still posts the form.
    setTimeout(function () {
      button.disabled = true;
    }, 0);
  });

  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    sent = false;
    button.textContent = idleText;
    button.removeAttribute("aria-busy");
    button.disabled = false;
  });
})();
