/* Street editor: drag club places to reorder them, add/remove blank lots. */
(function () {
  var form = document.getElementById("street-editor-form");
  var grid = document.getElementById("street-editor-grid");
  var orderInput = document.getElementById("place-order-input");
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
  var order = [];   // place keys in visual order
  var gaps = [];    // gap before each place
  var openFlags = []; // is_open for each place
  var placeNames = {}; // place_key -> name
  var placeColors = {}; // place_key -> color
  placeBuildings = {}; // place_key -> building key
  placeSymbols = {}; // place_key -> symbol
  placeHrefs = {}; // place_key -> href from server-rendered link
  placeKinds = {}; // place_key -> kind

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
    placeNames = {};
    placeColors = {};
    placeBuildings = {};
    placeSymbols = {};
    placeHrefs = {};
    placeKinds = {};

    // Read gap panel rows
    var rows = gapPanel.querySelectorAll(".wm-gap-row");
    rows.forEach(function (row, idx) {
      var placeKey = row.dataset.placeKey;
      var gapVal = parseInt(row.querySelector(".wm-gap-count").textContent, 10);
      var isOpen = row.dataset.isOpen === "1";
      var nameEl = row.querySelector(".wm-gap-name");
      var name = nameEl ? nameEl.textContent.trim() : "";

      order.push(placeKey);
      gaps.push(isNaN(gapVal) ? 0 : gapVal);
      openFlags.push(isOpen);
      placeNames[placeKey] = name;
    });

    // Also read from grid for colors, buildings, symbols, hrefs, kinds
    var placeLots = grid.querySelectorAll("[data-lot='place']");
    placeLots.forEach(function (lot) {
      var placeKey = lot.dataset.placeKey;
      var kind = lot.dataset.placeKind;
      placeKinds[placeKey] = kind;
      var colorCls = Array.from(lot.classList).find(function (c) {
        return c.startsWith("wm-shop-card--") || c.startsWith("wm-place-card--");
      });
      if (colorCls) {
        var baseClass = colorCls.replace("wm-", "").replace("--", "");
        placeColors[placeKey] = baseClass;
      }

      var building = lot.querySelector(".wm-building");
      if (building) {
        var bCls = Array.from(building.classList).find(function (c) {
          return c.startsWith("wm-building--");
        });
        if (bCls) placeBuildings[placeKey] = bCls.replace("wm-building--", "");
      }

      var symbol = lot.querySelector(".wm-street-symbol");
      if (symbol) placeSymbols[placeKey] = symbol.textContent;

      var link = lot.querySelector("a.wm-street-link");
      if (link) placeHrefs[placeKey] = link.getAttribute("href");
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
    var items = []; // each: {type: 'place'|'stall'|'filler', ...}

    // Places with their gaps
    order.forEach(function (placeKey, idx) {
      var gap = gaps[idx];
      for (var g = 0; g < gap; g++) {
        items.push({ type: "filler", index: items.length });
      }
      items.push({
        type: "place",
        placeKey: placeKey,
        name: placeNames[placeKey],
        color: placeColors[placeKey] || "parchment",
        building: placeBuildings[placeKey] || "general_store",
        symbol: placeSymbols[placeKey] || "",
        kind: placeKinds[placeKey] || "shop",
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
      if (item.type === "place") {
        li = document.createElement("li");
        li.className = "wm-street-lot wm-place-card--" + item.color;
        if (!item.isOpen) li.classList.add("wm-street-lot--closed");
        li.dataset.lot = "place";
        li.dataset.placeKey = item.placeKey;
        li.dataset.placeKind = item.kind;
        li.dataset.open = item.isOpen ? "1" : "0";
        li.draggable = true;

        var a = document.createElement("a");
        a.className = "wm-street-link";
        a.href = placeHrefs[item.placeKey] || ("/" + clubSlug + "/places/" + item.placeKey + "/");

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

  // Re-order the server-rendered gap panel rows to match `order`.
  function syncGapPanelOrder() {
    var rowsById = {};
    var rows = gapPanel.querySelectorAll(".wm-gap-row");
    rows.forEach(function (row) {
      rowsById[row.dataset.placeKey] = row;
    });
    order.forEach(function (placeKey) {
      var row = rowsById[placeKey];
      if (row) gapPanel.appendChild(row);
    });
    // Update every row's count/disabled states from its slot index
    order.forEach(function (placeKey, idx) {
      updateGapRowById(placeKey, idx);
    });
  }

  // Update a single gap row's count and disabled states by place key.
  function updateGapRowById(placeKey, idx) {
    var row = gapPanel.querySelector(".wm-gap-row[data-place-key='" + placeKey + "']");
    if (!row) return;
    var gap = gaps[idx];
    var output = row.querySelector(".wm-gap-count");
    if (output) output.textContent = gap;
    var minusBtn = row.querySelector(".wm-gap-minus");
    var plusBtn = row.querySelector(".wm-gap-plus");
    if (minusBtn) minusBtn.disabled = controlsDisabled || gap <= (idx === 0 ? 0 : minGap);
    if (plusBtn) plusBtn.disabled = controlsDisabled || gap >= maxGap;
  }

  // Sync hidden inputs for form submit
  function syncHiddenInputs() {
    orderInput.value = order.join(",");
    gapInputs.innerHTML = "";
    order.forEach(function (placeKey, idx) {
      var input = document.createElement("input");
      input.type = "hidden";
      input.name = "gap_" + placeKey;
      input.value = gaps[idx];
      gapInputs.appendChild(input);
    });
  }

  // Announce change to screen readers
  function announce(message) {
    statusEl.textContent = message;
    setTimeout(function () { statusEl.textContent = ""; }, 1000);
  }

  function nameForPlace(placeKey) {
    return placeNames[placeKey] || placeKey;
  }

  // Handle plus/minus buttons
  gapPanel.addEventListener("click", function (evt) {
    var btn = evt.target.closest(".wm-gap-btn");
    if (!btn) return;
    var row = btn.closest(".wm-gap-row");
    if (!row) return;
    var placeKey = row.dataset.placeKey;
    var idx = order.indexOf(placeKey);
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
      syncGapPanelOrder();
      syncHiddenInputs();
      announce(nameForPlace(placeKey) + " now has " + newGap + " blank lot" + (newGap !== 1 ? "s" : "") + " before it");
    }
    btn.focus();
  });

  // Drag and drop (reorders all places, keeps gaps with their slots)
  var dragged = null;
  var draggedIdx = -1;
  var dropped = false;

  grid.addEventListener("dragstart", function (evt) {
    var lot = evt.target.closest("[data-lot]");
    if (!lot) {
      evt.preventDefault();
      return;
    }
    dragged = lot;
    draggedIdx = Array.from(grid.querySelectorAll("[data-lot]")).indexOf(lot);
    dropped = false;
    lot.classList.add("wm-dragging");
    evt.dataTransfer.effectAllowed = "move";
    evt.dataTransfer.setData("text/plain", lot.dataset.placeKey);
  });

  grid.addEventListener("dragend", function () {
    if (dragged) {
      dragged.classList.remove("wm-dragging");
    }
    if (!dropped) {
      renderGrid();
      syncGapPanelOrder();
    }
    dragged = null;
    draggedIdx = -1;
    dropped = false;
  });

  grid.addEventListener("dragover", function (evt) {
    evt.preventDefault();
    var over = evt.target.closest("[data-lot]");
    if (!over || over === dragged || over.dataset.lot !== "place") {
      return;
    }
    var rect = over.getBoundingClientRect();
    var after = evt.clientY - rect.top > rect.height / 2;
    grid.insertBefore(dragged, after ? over.nextSibling : over);
  });

  grid.addEventListener("drop", function (evt) {
    evt.preventDefault();
    if (!dragged) return;
    dropped = true;

    var placeLots = Array.from(grid.querySelectorAll("[data-lot='place']"));
    var newIdx = placeLots.indexOf(dragged);
    if (newIdx === -1 || newIdx === draggedIdx) return;

    // Move the place in order array, keep gaps at their slots
    var movedPlaceKey = order.splice(draggedIdx, 1)[0];
    var movedName = placeNames[movedPlaceKey];
    var movedIsOpen = openFlags.splice(draggedIdx, 1)[0];
    order.splice(newIdx, 0, movedPlaceKey);
    placeNames[movedPlaceKey] = movedName;
    openFlags.splice(newIdx, 0, movedIsOpen);
    // gaps array stays the same (gaps belong to slots, not places)

    renderGrid();
    syncGapPanelOrder();
    syncHiddenInputs();
    announce(movedName + " moved to position " + (newIdx + 1));
  });

  // Form submit: sync hidden inputs
  form.addEventListener("submit", function () {
    syncHiddenInputs();
  });

  // Initialize
  readStateFromDOM();
  renderGrid(); // Re-render to ensure consistency
  syncHiddenInputs();
})();
