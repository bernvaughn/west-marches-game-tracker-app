/* Street editor: drag club shops to reorder them, add/remove blank lots. */
(function () {
  var form = document.getElementById("street-editor-form");
  var grid = document.getElementById("street-editor-grid");
  var orderInput = document.getElementById("shop-order-input");
  var gapInputs = document.getElementById("gap-inputs");
  var gapPanel = document.getElementById("street-gap-controls");
  var statusEl = document.getElementById("gap-status");
  var fillerTemplate = document.getElementById("street-filler-template");

  if (!form || !grid || !orderInput || !gapInputs || !gapPanel || !statusEl || !fillerTemplate) return;

  // Config from form data attributes
  var minGap = parseInt(form.dataset.minGap, 10) || 0;
  var maxGap = parseInt(form.dataset.maxGap, 10) || 2;
  var stallGap = parseInt(form.dataset.stallGap, 10) || 1;
  var perRow = parseInt(form.dataset.perRow, 10) || 8;
  var clubSlug = form.dataset.clubSlug || "";
  var controlsDisabled = maxGap === 0 || minGap === maxGap;

  // State: arrays parallel by slot index
  var order = [];   // shop IDs in visual order
  var gaps = [];    // gap before each shop
  var openFlags = []; // is_open for each shop
  var shopNames = {}; // shop_id -> name
  var shopColors = {}; // shop_id -> color
  var shopBuildings = {}; // shop_id -> building key
  var shopSymbols = {}; // shop_id -> symbol
var shopHrefs = {}; // shop_id -> href from server-rendered link

  // Filler building keys cycle (same as server: (i*7+3) % n)
  var fillerKeys = [];
  var fillerNodes = fillerTemplate.content.querySelectorAll("[data-lot='filler']");
  fillerNodes.forEach(function (node) {
    var link = node.querySelector(".wm-street-link");
    if (link) {
      var building = link.querySelector(".wm-building");
      if (building) {
        var cls = Array.from(building.classList).find(function (c) {
          return c.startsWith("wm-building--");
        });
        if (cls) {
          fillerKeys.push(cls.replace("wm-building--", ""));
        }
      }
    }
  });
  if (fillerKeys.length === 0) {
    fillerKeys = ["inn", "smithy", "tower", "stall", "tent", "apothecary", "general_store", "guild_hall", "chapel", "stable"];
  }

  // Stalls from initial render
  var stalls = [];
  var stallNodes = grid.querySelectorAll("[data-lot='stall']");
  stallNodes.forEach(function (node) {
    stalls.push({ node: node.cloneNode(true) });
  });

  // Initialize state from DOM
  function readStateFromDOM() {
    order = [];
    gaps = [];
    openFlags = [];
    shopNames = {};
    shopColors = {};
    shopBuildings = {};
    shopSymbols = {};

    var rows = gapPanel.querySelectorAll(".wm-gap-row");
    rows.forEach(function (row, idx) {
      var shopId = row.dataset.shopId;
      var gapVal = parseInt(row.querySelector(".wm-gap-count").textContent, 10);
      var isOpen = row.dataset.isOpen === "1";
      var name = row.dataset.shopName;

      order.push(shopId);
      gaps.push(isNaN(gapVal) ? 0 : gapVal);
      openFlags.push(isOpen);
      shopNames[shopId] = name;
    });

    // Also read from grid for colors, buildings, symbols, hrefs
    var shopLots = grid.querySelectorAll("[data-lot='shop']");
    shopLots.forEach(function (lot) {
      var shopId = lot.dataset.shopId;
      var colorCls = Array.from(lot.classList).find(function (c) {
        return c.startsWith("wm-shop-card--");
      });
      if (colorCls) shopColors[shopId] = colorCls.replace("wm-shop-card--", "");
      var building = lot.querySelector(".wm-building");
      if (building) {
        var bCls = Array.from(building.classList).find(function (c) {
          return c.startsWith("wm-building--");
        });
        if (bCls) shopBuildings[shopId] = bCls.replace("wm-building--", "");
      }
      var symbol = lot.querySelector(".wm-street-symbol");
      if (symbol) shopSymbols[shopId] = symbol.textContent;
      var link = lot.querySelector("a.wm-street-link");
      if (link) shopHrefs[shopId] = link.getAttribute("href");
    });
  }

  // Clamp a gap value for a given slot index
  function clampGap(gap, idx) {
    if (idx === 0) {
      return Math.max(0, Math.min(gap, maxGap));
    }
    return Math.max(minGap, Math.min(gap, maxGap));
  }

  // Render the grid from state
  function renderGrid() {
    grid.innerHTML = "";
    var items = []; // each: {type: 'shop'|'stall'|'filler', ...}

    // Shops with their gaps
    order.forEach(function (shopId, idx) {
      var gap = gaps[idx];
      for (var g = 0; g < gap; g++) {
        items.push({ type: "filler", index: items.length });
      }
      items.push({
        type: "shop",
        shopId: shopId,
        name: shopNames[shopId],
        color: shopColors[shopId] || "parchment",
        building: shopBuildings[shopId] || "general_store",
        symbol: shopSymbols[shopId] || "",
        isOpen: openFlags[idx],
      });
    });

    // Stall gap
    if (stalls.length && order.length) {
      for (var g = 0; g < Math.max(stallGap, minGap); g++) {
        items.push({ type: "filler", index: items.length });
      }
    }

    // Stalls with min_gap between them
    stalls.forEach(function (stall, i) {
      if (i > 0) {
        for (var g = 0; g < minGap; g++) {
          items.push({ type: "filler", index: items.length });
        }
      }
      items.push({ type: "stall", node: stall.node.cloneNode(true) });
    });

    // Pad to full rows
    var size = Math.ceil(items.length / perRow) * perRow;
    while (items.length < size) {
      items.push({ type: "filler", index: items.length });
    }

    // Build DOM
    var docFrag = document.createDocumentFragment();
    items.forEach(function (item, i) {
      var li;
      if (item.type === "shop") {
        li = document.createElement("li");
        li.className = "wm-street-lot wm-shop-card--" + item.color;
        if (!item.isOpen) li.classList.add("wm-street-lot--closed");
        li.dataset.lot = "shop";
        li.dataset.shopId = item.shopId;
        li.dataset.open = item.isOpen ? "1" : "0";
        li.draggable = true;

        var a = document.createElement("a");
        a.className = "wm-street-link";
        a.href = shopHrefs[item.shopId] || ("/" + clubSlug + "/shops/" + item.shopId + "/");

        var building = document.createElement("span");
        building.className = "wm-building wm-building--" + item.building;
        building.setAttribute("aria-hidden", "true");
        a.appendChild(building);

        var sign = document.createElement("span");
        sign.className = "wm-street-sign";
        if (item.symbol) {
          var sym = document.createElement("span");
          sym.className = "wm-street-symbol";
          sym.setAttribute("aria-hidden", "true");
          sym.textContent = item.symbol;
          sign.appendChild(sym);
        }
        var name = document.createElement("span");
        name.className = "wm-street-name";
        name.textContent = item.name;
        sign.appendChild(name);
        a.appendChild(sign);

        li.appendChild(a);
      } else if (item.type === "stall") {
        li = item.node;
      } else {
        // filler
        var key = fillerKeys[(i * 7 + 3) % fillerKeys.length];
        li = document.createElement("li");
        li.className = "wm-street-lot wm-street-lot--filler";
        li.dataset.lot = "filler";
        li.setAttribute("aria-hidden", "true");
        li.setAttribute("role", "presentation");
        var link = document.createElement("div");
        link.className = "wm-street-link";
        var building = document.createElement("span");
        building.className = "wm-building wm-building--" + key;
        building.setAttribute("aria-hidden", "true");
        link.appendChild(building);
        li.appendChild(link);
      }
      docFrag.appendChild(li);
    });
    grid.appendChild(docFrag);
  }

  // Render gap panel from state
  function renderGapPanel() {
    gapPanel.innerHTML = "";
    order.forEach(function (shopId, idx) {
      var gap = gaps[idx];
      var isOpen = openFlags[idx];
      var name = shopNames[shopId];

      var li = document.createElement("li");
      li.className = "wm-gap-row d-flex align-items-center flex-wrap gap-2 mb-2";
      li.dataset.shopId = shopId;
      li.dataset.shopName = name;
      li.dataset.isOpen = isOpen ? "1" : "0";

      var span = document.createElement("span");
      span.className = "wm-gap-name fw-medium flex-grow-1 min-width-150";
      span.textContent = name;
      if (!isOpen) {
        var badge = document.createElement("span");
        badge.className = "badge bg-secondary ms-2";
        badge.textContent = "Closed";
        span.appendChild(badge);
      }
      li.appendChild(span);

      var minusBtn = document.createElement("button");
      minusBtn.type = "button";
      minusBtn.className = "btn btn-outline-secondary wm-gap-btn wm-gap-minus";
      minusBtn.dataset.action = "decrease";
      minusBtn.setAttribute("aria-label", "Remove a blank lot before " + name);
      minusBtn.innerHTML = '<svg class="bi" aria-hidden="true"><use xlink:href="#dash-lg"></use></svg>';
      if (controlsDisabled || gap <= (idx === 0 ? 0 : minGap)) {
        minusBtn.disabled = true;
      }
      li.appendChild(minusBtn);

      var output = document.createElement("output");
      output.className = "wm-gap-count text-center fw-bold";
      output.style.minWidth = "3rem";
      output.setAttribute("aria-live", "polite");
      output.textContent = gap;
      li.appendChild(output);

      var plusBtn = document.createElement("button");
      plusBtn.type = "button";
      plusBtn.className = "btn btn-outline-secondary wm-gap-btn wm-gap-plus";
      plusBtn.dataset.action = "increase";
      plusBtn.setAttribute("aria-label", "Add a blank lot before " + name);
      plusBtn.innerHTML = '<svg class="bi" aria-hidden="true"><use xlink:href="#plus-lg"></use></svg>';
      if (controlsDisabled || gap >= maxGap) {
        plusBtn.disabled = true;
      }
      li.appendChild(plusBtn);

      gapPanel.appendChild(li);
    });

    if (order.length === 0) {
      var li = document.createElement("li");
      li.className = "text-muted text-center py-3";
      li.textContent = "No club shops yet.";
      gapPanel.appendChild(li);
    }
  }

  // Sync hidden inputs for form submit
  function syncHiddenInputs() {
    orderInput.value = order.join(",");
    gapInputs.innerHTML = "";
    order.forEach(function (shopId, idx) {
      var input = document.createElement("input");
      input.type = "hidden";
      input.name = "gap_" + shopId;
      input.value = gaps[idx];
      gapInputs.appendChild(input);
    });
  }

  // Update button states
  function updateButtonStates() {
    var rows = gapPanel.querySelectorAll(".wm-gap-row");
    rows.forEach(function (row, idx) {
      var gap = gaps[idx];
      var minusBtn = row.querySelector(".wm-gap-minus");
      var plusBtn = row.querySelector(".wm-gap-plus");
      if (minusBtn) minusBtn.disabled = controlsDisabled || gap <= (idx === 0 ? 0 : minGap);
      if (plusBtn) plusBtn.disabled = controlsDisabled || gap >= maxGap;
    });
  }

  // Announce change to screen readers
  function announce(message) {
    statusEl.textContent = message;
    // Clear after a moment so repeated announcements work
    setTimeout(function () { statusEl.textContent = ""; }, 1000);
  }

  // Handle plus/minus buttons
  gapPanel.addEventListener("click", function (evt) {
    var btn = evt.target.closest(".wm-gap-btn");
    if (!btn) return;
    var row = btn.closest(".wm-gap-row");
    if (!row) return;
    var shopId = row.dataset.shopId;
    var idx = order.indexOf(shopId);
    if (idx === -1) return;

    var currentGap = gaps[idx];
    var newGap = currentGap;
    if (btn.dataset.action === "increase") {
      newGap = currentGap + 1;
    } else if (btn.dataset.action === "decrease") {
      newGap = currentGap - 1;
    }
    newGap = clampGap(newGap, idx);
    if (newGap !== currentGap) {
      gaps[idx] = newGap;
      renderGrid();
      renderGapPanel();
      syncHiddenInputs();
      updateButtonStates();
      announce(nameForShop(shopId) + " now has " + newGap + " blank lot" + (newGap !== 1 ? "s" : "") + " before it");
    }
  });

  function nameForShop(shopId) {
    return shopNames[shopId] || shopId;
  }

  // Drag and drop (only reorders shops, keeps gaps with their slots)
  var dragged = null;
  var draggedIdx = -1;

  grid.addEventListener("dragstart", function (evt) {
    var lot = evt.target.closest("[data-lot='shop']");
    if (!lot) {
      evt.preventDefault();
      return;
    }
    dragged = lot;
    draggedIdx = Array.from(grid.querySelectorAll("[data-lot='shop']")).indexOf(lot);
    lot.classList.add("wm-dragging");
    evt.dataTransfer.effectAllowed = "move";
    evt.dataTransfer.setData("text/plain", lot.dataset.shopId);
  });

  grid.addEventListener("dragend", function () {
    if (dragged) {
      dragged.classList.remove("wm-dragging");
    }
    dragged = null;
    draggedIdx = -1;
  });

  grid.addEventListener("dragover", function (evt) {
    evt.preventDefault();
    var over = evt.target.closest(".wm-street-lot");
    if (!over || over === dragged || over.dataset.lot !== "shop") {
      return;
    }
    var rect = over.getBoundingClientRect();
    var after = evt.clientY - rect.top > rect.height / 2;
    grid.insertBefore(dragged, after ? over.nextSibling : over);
  });

  grid.addEventListener("drop", function (evt) {
    evt.preventDefault();
    if (!dragged) return;

    // Determine new index
    var shopLots = Array.from(grid.querySelectorAll("[data-lot='shop']"));
    var newIdx = shopLots.indexOf(dragged);
    if (newIdx === -1 || newIdx === draggedIdx) return;

    // Move the shop in order array, keep gaps at their slots
    var movedShopId = order.splice(draggedIdx, 1)[0];
    var movedName = shopNames[movedShopId];
    var movedIsOpen = openFlags.splice(draggedIdx, 1)[0];
    order.splice(newIdx, 0, movedShopId);
    shopNames[movedShopId] = movedName; // redundant but safe
    openFlags.splice(newIdx, 0, movedIsOpen);
    // gaps array stays the same (gaps belong to slots, not shops)

    renderGrid();
    renderGapPanel();
    syncHiddenInputs();
    updateButtonStates();
    announce(movedName + " moved to position " + (newIdx + 1));
  });

  // Form submit: sync hidden inputs
  form.addEventListener("submit", function () {
    syncHiddenInputs();
  });

  // Initialize
  readStateFromDOM();
  renderGrid(); // Re-render to ensure consistency
  renderGapPanel();
  syncHiddenInputs();
  updateButtonStates();
})();
