// Slip class pill: try "Class (Subclass)" and keep it only when the slip keeps its height
// and the pill stays within two lines. Otherwise the class alone (server text) stays.
(function () {
  function fit() {
    document.querySelectorAll(".wm-slip").forEach(function (slip) {
      var v = slip.querySelector("[data-wm-slip-full]");
      if (!v) return;
      var pill = v.closest(".wm-pill");
      var plain = v.textContent;
      var h0 = slip.getBoundingClientRect().height;
      var one = pill.getBoundingClientRect().height;
      v.textContent = v.getAttribute("data-wm-slip-full");
      var ok = slip.getBoundingClientRect().height <= h0 + 0.5 &&
        pill.getBoundingClientRect().height <= one * 2 + 0.5;
      if (!ok) v.textContent = plain;
    });
  }
  var ready = document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve();
  ready.then(fit);
})();
