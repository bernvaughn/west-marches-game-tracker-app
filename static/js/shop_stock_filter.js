/* Shop stock filter: search + "I can afford". Page-level script (not in the
   fragment) so it survives htmx:afterSwap when buying swaps #stock.
   Runs once at load and re-applies after every stock fragment swap.
   Idempotent: a window guard stops double registration. */
(function () {
  if (window.shopStockFilterRegistered) return;
  window.shopStockFilterRegistered = true;

  function apply() {
    var stock = document.getElementById("stock");
    if (!stock) return;
    var qInput = document.getElementById("shop-stock-q");
    var affordCb = document.getElementById("shop-stock-afford");
    var q = qInput ? qInput.value.trim().toLowerCase() : "";
    var affordOnly = affordCb ? affordCb.checked : false;
    var rows = stock.querySelectorAll("tr[data-stock-row], li[data-stock-row]");
    var anyVisible = false;
    rows.forEach(function (row) {
      var name = (row.dataset.name || "").toLowerCase();
      var affordable = row.dataset.afford === "1";
      var match = (!q || name.includes(q)) && (!affordOnly || affordable);
      if (match) {
        row.removeAttribute("hidden");
        anyVisible = true;
      } else {
        row.setAttribute("hidden", "");
      }
    });
    // Hide department sections when all their items are hidden (shelves view)
    var departments = stock.querySelectorAll(".wm-shelf-department");
    departments.forEach(function (dept) {
      var deptRows = dept.querySelectorAll("li[data-stock-row]");
      var deptAnyVisible = false;
      deptRows.forEach(function (row) {
        if (!row.hasAttribute("hidden")) deptAnyVisible = true;
      });
      var chip = stock.querySelector('[data-department-chip="' + dept.dataset.department + '"]');
      if (deptAnyVisible) {
        dept.removeAttribute("hidden");
        if (chip) chip.removeAttribute("hidden");
      } else {
        dept.setAttribute("hidden", "");
        if (chip) chip.setAttribute("hidden", "");
      }
    });
    var noMatch = stock.querySelector(".wm-shop-no-matches");
    if (noMatch && noMatch.classList.contains("wm-shop-no-matches")) {
      if (anyVisible) noMatch.setAttribute("hidden", "");
      else noMatch.removeAttribute("hidden");
    }
  }

  document.addEventListener("input", function (e) {
    if (e.target && e.target.id === "shop-stock-q") apply();
  });
  document.addEventListener("change", function (e) {
    if (e.target && e.target.id === "shop-stock-afford") apply();
  });
  document.addEventListener("htmx:afterSwap", function (e) {
    if (e.target && e.target.id === "stock") apply();
  });
  if (document.readyState !== "loading") apply();
  else document.addEventListener("DOMContentLoaded", apply);
})();