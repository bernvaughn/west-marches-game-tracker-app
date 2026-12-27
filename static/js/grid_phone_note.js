// Keep the grid open across saves and filter changes in this tab.
(function () {
  var note = document.querySelector("[data-wm-grid-note]");
  var proceed = note.querySelector("[data-wm-grid-continue]");
  var grid = document.querySelector(".wm-grid-body");
  var key = "wm-grid-continue";
  try {
    if (sessionStorage.getItem(key)) {
      note.hidden = true;
      return;
    }
  } catch {
    // Storage may be disabled. The button still works for this visit.
  }
  grid.setAttribute("data-wm-grid-gate", "");
  proceed.hidden = false;
  proceed.addEventListener("click", function () {
    note.hidden = true;
    grid.removeAttribute("data-wm-grid-gate");
    document.getElementById("id_q").focus();
    try {
      sessionStorage.setItem(key, "1");
    } catch {
      // Ask again on the next visit.
    }
  });
})();
