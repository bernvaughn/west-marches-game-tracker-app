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
    var affordable = affordCb ? affordCb.checked : false;
    
    // Get all stock row elements (both tr and li)
    var rows = stock.querySelectorAll("[data-stock-row]");
    
    // Track which department sections have visible rows
    var sectionHasVisible = new Map();
    
    rows.forEach(function (row) {
      var name = (row.dataset.name || "").toLowerCase();
      var affordable = row.dataset.afford === "1";
      var match = (!q || name.includes(q)) && (!affordOnly || affordable);
      
      if (match) {
        row.removeAttribute("hidden");
        anyVisible = true;
        
        // Find the parent department section, if any
        var parentSection = row.closest(".wm-shelf-department");
        if (parentSection) {
          var sectionId = parentSection.id || parentSection.dataset.department;
          if (!sectionHasVisible.has(sectionId)) {
            sectionHasVisible.set(sectionId, true);
          }
        }
      } else {
        row.setAttribute("hidden", "");
      }
    });
    
    // Hide department sections where all rows are hidden
    sectionHasVisible.forEach(function (hasVisible, sectionId) {
      var section = stock.querySelector(".wm-shelf-department[data-department=" + sectionId + "], #" + sectionId);
      if (section) {
        var rowsInSection = section.querySelectorAll("[data-stock-row]");
        var allHidden = true;
        rowsInSection.forEach(function (row) {
          if (!row.hasAttribute("hidden")) {
            allHidden = false;
            break;
          }
        });
        if (allHidden) {
          section.setAttribute("hidden", "");
        } else {
          section.removeAttribute("hidden");
        }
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