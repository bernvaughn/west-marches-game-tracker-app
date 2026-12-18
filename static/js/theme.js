/* Theme (D1). Sets data-bs-theme on <html> before the page paints.
   Loaded in <head> without defer so the page never flashes light.
   Choice: localStorage["wm-theme"] = "light" | "dark"; no key means auto (follow the device). */
(function () {
  var KEY = "wm-theme";
  var root = document.documentElement;
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function stored() {
    try {
      var v = window.localStorage.getItem(KEY);
      return v === "light" || v === "dark" ? v : "auto";
    } catch (e) {
      return "auto";
    }
  }

  function apply(choice) {
    var dark = choice === "dark" || (choice === "auto" && media && media.matches);
    root.setAttribute("data-bs-theme", dark ? "dark" : "light");
  }

  function syncRadios() {
    var choice = stored();
    var radios = document.querySelectorAll('input[name="wm-theme"]');
    for (var i = 0; i < radios.length; i++) {
      radios[i].checked = radios[i].value === choice;
    }
  }

  apply(stored());

  if (media) {
    var onMedia = function () { apply(stored()); };
    if (media.addEventListener) media.addEventListener("change", onMedia);
    else if (media.addListener) media.addListener(onMedia);
  }
  window.addEventListener("storage", function (e) {
    if (e.key === KEY || e.key === null) {
      apply(stored());
      syncRadios();
    }
  });
  window.addEventListener("beforeprint", function () { root.setAttribute("data-bs-theme", "light"); });
  window.addEventListener("afterprint", function () { apply(stored()); });
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (!t || t.name !== "wm-theme") return;
    try {
      if (t.value === "light" || t.value === "dark") window.localStorage.setItem(KEY, t.value);
      else window.localStorage.removeItem(KEY);
    } catch (err) { /* private mode: the choice lasts for this page only */ }
    apply(t.value);
  });
  document.addEventListener("DOMContentLoaded", syncRadios);
})();
