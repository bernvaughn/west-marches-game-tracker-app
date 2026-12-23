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

  function controls() {
    return {
      q: document.getElementById("shop-stock-q"),
      afford: document.getElementById("shop-stock-afford"),
    };
  }

  function readAddress() {
    var c = controls();
    var params = new URLSearchParams(location.search);
    if (c.q) c.q.value = params.get("q") || "";
    if (c.afford) c.afford.checked = params.get("afford") === "1";
    apply();
  }

  function withFilter(url) {
    var c = controls();
    if (c.q) {
      var q = c.q.value.trim();
      if (q) url.searchParams.set("q", q);
      else url.searchParams.delete("q");
    }
    if (c.afford) {
      if (c.afford.checked) url.searchParams.set("afford", "1");
      else url.searchParams.delete("afford");
    }
    return url;
  }

  function writeAddress() {
    var url = withFilter(new URL(location.href));
    var sw = document.getElementById("shop-view-switch");
    // An explicit view keeps Back correct if htmx must ask the server for this address.
    if (sw) url.searchParams.set("view", sw.dataset.wmView);
    try {
      history.replaceState(history.state, "", url.pathname + url.search + url.hash);
    } catch (err) {
      /* browsers limit how often the address can change */
    }
  }

  function requestElt(e) {
    var d = e.detail || {};
    return (d.requestConfig && d.requestConfig.elt) || d.elt || null;
  }

  document.addEventListener("input", function (e) {
    if (e.target && e.target.id === "shop-stock-q") {
      apply();
      writeAddress();
    }
  });
  document.addEventListener("change", function (e) {
    if (e.target && e.target.id === "shop-stock-afford") {
      apply();
      writeAddress();
    }
  });
  document.addEventListener("htmx:afterSwap", function (e) {
    if (e.target && e.target.id === "stock") apply();
  });
  document.addEventListener("htmx:beforeHistoryUpdate", function (e) {
    var h = e.detail && e.detail.history;
    var elt = requestElt(e);
    if (!h || h.type !== "push" || !elt || !elt.classList.contains("wm-shelf-view-switch")) return;
    var url = withFilter(new URL(h.path, location.origin));
    h.path = url.pathname + url.search + url.hash;
  });
  document.addEventListener("htmx:configRequest", function (e) {
    var elt = requestElt(e);
    var sw = document.getElementById("shop-view-switch");
    if (!elt || elt.id !== "stock" || !sw) return;
    var p = e.detail.parameters;
    var has = p && (typeof p.has === "function" ? p.has("view") : "view" in p);
    if (has) return;
    if (typeof p.set === "function") p.set("view", sw.dataset.wmView);
    else p.view = sw.dataset.wmView;
  });
  window.addEventListener("popstate", readAddress);
  document.addEventListener("htmx:historyRestore", readAddress);
  function init() {
    readAddress();
  }
  if (document.readyState !== "loading") init();
  else document.addEventListener("DOMContentLoaded", init);
})();
