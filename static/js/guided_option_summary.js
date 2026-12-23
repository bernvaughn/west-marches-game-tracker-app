document.addEventListener("DOMContentLoaded", function () {
  var data = document.getElementById("guided-option-summaries");
  if (!data) return;
  var map = JSON.parse(data.textContent);
  document.querySelectorAll("[data-option-summary]").forEach(function (line) {
    var id = line.getAttribute("data-option-summary");
    var select = document.getElementById(id);
    if (!select) return;
    var lines = map[id] || {};
    function update() {
      line.textContent = Object.prototype.hasOwnProperty.call(lines, select.value)
        ? lines[select.value]
        : "";
    }
    select.addEventListener("change", update);
    update();
  });
});
