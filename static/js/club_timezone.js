(function () {
  var browserZone = "";
  try {
    browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  } catch (e) {
    return;
  }
  if (!browserZone) return;

  var select = document.querySelector("select[data-pick-browser-zone]");
  if (select) {
    var note = null;
    var show = function (text) {
      if (!note) {
        note = document.createElement("p");
        note.className = "form-text";
        note.id = "tz-picked";
        select.parentNode.insertBefore(note, select.nextSibling);
      }
      note.textContent = text;
    };
    var label = function () {
      return select.options[select.selectedIndex].text;
    };
    if (!select.value) {
      for (var i = 0; i < select.options.length; i++) {
        if (select.options[i].value === browserZone) {
          select.value = browserZone;
          show("Picked from this device: " + label() + ".");
          break;
        }
      }
    }
    select.addEventListener("change", function () {
      if (select.value) show("Chosen time zone: " + label() + ".");
      else if (note) note.textContent = "";
    });
  }

  var notice = document.getElementById("timezone-notice");
  if (notice && notice.dataset.clubZone !== browserZone) {
    var spot = notice.querySelector("[data-browser-zone]");
    if (spot) spot.textContent = browserZone;
    notice.removeAttribute("hidden");
  }
})();
