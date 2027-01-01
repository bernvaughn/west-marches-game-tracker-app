// Slip class pill: try "Class (Subclass)" and keep it only when the slip keeps its height
// and the pill stays within two lines. Otherwise the class alone (server text) stays.
(function () {
  function fit() {
    // Measure every slip at zoom 1, not at the zoomed screen size the phone
    // preview uses (static/css/print.css). A zoomed slip follows its content
    // height, so a subclass that fits at zoom 1 looks like it does not fit.
    var sheets = document.querySelectorAll(".wm-slip-sheet");
    sheets.forEach(function (sheet) {
      sheet.style.zoom = "1";
    });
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
    sheets.forEach(function (sheet) {
      sheet.style.zoom = "";
    });
  }
  var ready = document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve();
  ready.then(fit);
})();
