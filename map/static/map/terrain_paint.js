(function () {
  var svg = document.querySelector("[data-paint-map]");
  if (!svg) return;
  var boxes = {};
  document.querySelectorAll('input[name="tile"]').forEach(function (box) {
    boxes[box.value] = box;
  });
  var count = document.querySelector("[data-paint-count]");
  var clear = document.querySelector("[data-paint-clear]");
  var hexes = svg.querySelectorAll("[data-tile]");

  function sync() {
    var n = 0;
    hexes.forEach(function (hex) {
      var box = boxes[hex.getAttribute("data-tile")];
      var on = !!(box && box.checked);
      if (on) n += 1;
      hex.setAttribute("stroke", on ? "#2b2622" : "#6b625a");
      hex.setAttribute("stroke-width", on ? "3" : "1");
      hex.setAttribute("aria-checked", on ? "true" : "false");
    });
    if (count) count.textContent = n + (n === 1 ? " tile selected" : " tiles selected");
  }

  function toggle(hex) {
    var box = boxes[hex.getAttribute("data-tile")];
    if (!box) return;
    box.checked = !box.checked;
    sync();
  }

  hexes.forEach(function (hex) {
    hex.addEventListener("click", function () { toggle(hex); });
    hex.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        toggle(hex);
      }
    });
  });
  Object.keys(boxes).forEach(function (key) {
    boxes[key].addEventListener("change", sync);
  });
  if (clear) {
    clear.hidden = false;
    clear.addEventListener("click", function () {
      Object.keys(boxes).forEach(function (key) { boxes[key].checked = false; });
      sync();
    });
  }
  sync();
})();
