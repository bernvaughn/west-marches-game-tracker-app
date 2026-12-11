/**
 * Item Picker - Progressive Enhancement
 *
 * Initializes on DOMContentLoaded. No inline scripts, CSP-safe.
 * Uses htmx for search requests.
 *
 * Selected state: once an item is picked, the row shows a chip with the item's
 * symbol, name and value, plus Change/Remove buttons. The search box stays
 * hidden (single-pick) until the person clicks Change. The server renders the
 * same chip for saved rows, so the chosen item shows on page load too.
 */

(function () {
  "use strict";

  const DEBOUNCE_MS = 200;
  const MAX_RESULTS = 30;

  function iconSpriteUrl() {
    const use = document.querySelector(".wm-icon use");
    if (use) {
      const href = use.getAttribute("href") || "";
      if (href) {
        return href.replace(/#.*$/, "");
      }
    }
    return "/static/vendor/bootstrap-icons-1.11.3/bootstrap-icons.svg";
  }

  function buildSymbol(symbol) {
    const span = document.createElement("span");
    span.className = "wm-item-symbol";
    span.setAttribute("aria-hidden", "true");
    if (symbol) {
      span.textContent = symbol;
    } else {
      span.classList.add("wm-item-symbol-empty");
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("class", "wm-icon");
      svg.setAttribute("focusable", "false");
      const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
      use.setAttribute("href", iconSpriteUrl() + "#box");
      svg.appendChild(use);
      span.appendChild(svg);
    }
    return span;
  }

  function buildChip(pk, name, symbol, value, multi) {
    const chip = document.createElement("div");
    chip.className = "wm-item-picker-chip d-flex align-items-center gap-2 flex-wrap";
    chip.setAttribute("data-item-pk", String(pk));

    chip.appendChild(buildSymbol(symbol));

    const nameEl = document.createElement("span");
    nameEl.className = "fw-medium";
    nameEl.textContent = name;
    chip.appendChild(nameEl);

    const valueEl = document.createElement("span");
    valueEl.className = "wm-item-picker-value";
    const valueText = document.createElement("span");
    valueText.className = "small text-muted";
    valueText.textContent = value;
    valueEl.appendChild(valueText);
    chip.appendChild(valueEl);

    if (!multi) {
      const changeBtn = document.createElement("button");
      changeBtn.type = "button";
      changeBtn.className = "btn btn-sm btn-outline-secondary wm-item-picker-change";
      changeBtn.textContent = "Change";
      changeBtn.setAttribute("aria-label", "Change " + name);
      chip.appendChild(changeBtn);
    }

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "btn btn-sm btn-outline-danger wm-item-picker-remove";
    removeBtn.textContent = "Remove";
    removeBtn.setAttribute("aria-label", "Remove " + name);
    chip.appendChild(removeBtn);

    return chip;
  }

  function buildSelectedBlock(items, multi) {
    const block = document.createElement("div");
    block.className = "wm-item-picker-selected";
    block.setAttribute("aria-live", "polite");
    for (const item of items) {
      block.appendChild(buildChip(item.pk, item.name, item.symbol, item.value, multi));
    }
    return block;
  }

  function init() {
    document.querySelectorAll("[data-item-picker]").forEach(setupPicker);
  }

  function setupPicker(root) {
    if (root.dataset.pickerReady === "true") {
      return;
    }

    const hiddenInput = root.querySelector('input[type="hidden"]');
    const searchInput = root.querySelector('input[type="search"]');
    const resultsContainer = root.querySelector("[role=listbox]");
    const isMulti = root.dataset.multi === "true";

    if (!hiddenInput || !searchInput || !resultsContainer) {
      return;
    }
    root.dataset.pickerReady = "true";

    // Remove noscript fallbacks so they don't become real fields after htmx swap.
    // Without this, the <noscript><select> inside each picker row submits as a
    // real field and Django reads the last (empty) value, losing the picked item.
    root.querySelectorAll("noscript").forEach((n) => n.remove());

    const searchWrapper = searchInput.closest(".wm-item-picker-search");
    let selectedBlock = root.querySelector(".wm-item-picker-selected");

    let selectedIndex = -1;
    let resultButtons = [];
    let debounceTimer = null;

    // Parse current value(s)
    function getSelectedIds() {
      const val = hiddenInput.value.trim();
      if (!val) return [];
      return val.split(",").filter((v) => v).map((v) => parseInt(v, 10));
    }

    function setSelectedIds(ids) {
      hiddenInput.value = ids.join(",");
      hiddenInput.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function addSelectedId(id) {
      const ids = getSelectedIds();
      if (!ids.includes(id)) {
        if (!isMulti) {
          setSelectedIds([id]);
        } else {
          setSelectedIds([...ids, id]);
        }
      }
    }

    function removeSelectedId(id) {
      const ids = getSelectedIds().filter((i) => i !== id);
      setSelectedIds(ids);
    }

    function toggleSelectedId(id) {
      const ids = getSelectedIds();
      if (ids.includes(id)) {
        removeSelectedId(id);
      } else {
        addSelectedId(id);
      }
    }

    function updateResultSelection() {
      const selectedIds = new Set(getSelectedIds());
      resultButtons.forEach((btn) => {
        const itemId = parseInt(btn.dataset.itemId, 10);
        if (selectedIds.has(itemId)) {
          btn.classList.add("selected");
          btn.setAttribute("aria-checked", "true");
        } else {
          btn.classList.remove("selected");
          btn.setAttribute("aria-checked", "false");
        }
      });
    }

    function refreshResultButtons() {
      resultButtons = Array.from(resultsContainer.querySelectorAll(".wm-item-picker-result"));
      resultButtons.forEach((btn) => {
        btn.setAttribute("tabindex", "-1");
      });
      updateResultSelection();
    }

    function showResults() {
      resultsContainer.classList.add("show");
      searchInput.setAttribute("aria-expanded", "true");
    }

    function hideResults() {
      resultsContainer.classList.remove("show");
      searchInput.setAttribute("aria-expanded", "false");
      selectedIndex = -1;
      searchInput.removeAttribute("aria-activedescendant");
    }

    function getOptionId(index) {
      return `${searchInput.id}_opt_${index}`;
    }

    function ensureOptionIds() {
      resultButtons.forEach((btn, i) => {
        if (!btn.id) {
          btn.id = getOptionId(i);
        }
      });
    }

    function highlightIndex(index) {
      resultButtons.forEach((btn, i) => {
        if (i === index) {
          btn.classList.add("active");
          btn.setAttribute("aria-selected", "true");
          btn.scrollIntoView({ block: "nearest" });
        } else {
          btn.classList.remove("active");
          btn.setAttribute("aria-selected", "false");
        }
      });
      selectedIndex = index;
      if (index >= 0) {
        searchInput.setAttribute("aria-activedescendant", resultButtons[index].id);
      } else {
        searchInput.removeAttribute("aria-activedescendant");
      }
    }

    function pickHighlighted() {
      if (selectedIndex >= 0 && selectedIndex < resultButtons.length) {
        const btn = resultButtons[selectedIndex];
        const itemId = parseInt(btn.dataset.itemId, 10);
        if (isMulti) {
          handleMultiPick(btn);
        } else {
          selectPickedItem(btn);
        }
      }
    }

    function selectPickedItem(btn) {
      const pk = parseInt(btn.dataset.itemId, 10);
      const name = btn.dataset.itemName || "";
      const symbol = btn.dataset.itemSymbol || "";
      const value = btn.dataset.itemValue || "";

      // Find the quantity field before hiding the search wrapper.
      // Walk up from the picker root to find a form row containing a quantity field.
      let qtyField = null;
      let ancestor = searchInput.closest(".wm-item-picker");
      while (ancestor && ancestor !== document.body) {
        const candidate = ancestor.querySelector('input[name$="quantity"]');
        if (candidate) {
          qtyField = candidate;
          break;
        }
        ancestor = ancestor.parentElement;
      }

      setSelectedIds([pk]);
      hideResults();
      searchInput.value = "";
      if (isMulti) {
        ensureSelectedBlock();
        selectedBlock.appendChild(buildChip(pk, name, symbol, value, true));
        // Keep focus in the search box for multi-pick.
        searchInput.focus();
      } else {
        // Replace any existing selected block so a Change-then-pick cycle leaves
        // exactly one chip (the new choice), never a stale old chip.
        if (selectedBlock) {
          selectedBlock.remove();
        }
        searchWrapper.hidden = true;
        selectedBlock = buildSelectedBlock([{ pk, name, symbol, value }], false);
        root.insertBefore(selectedBlock, searchWrapper);
        if (qtyField) {
          qtyField.focus();
        } else {
          searchInput.focus();
        }
      }
    }

    function ensureSelectedBlock() {
      if (!selectedBlock) {
        selectedBlock = document.createElement("div");
        selectedBlock.className = "wm-item-picker-selected";
        selectedBlock.setAttribute("aria-live", "polite");
        root.insertBefore(selectedBlock, searchWrapper);
      }
      return selectedBlock;
    }

    function handleMultiPick(btn) {
      const itemId = parseInt(btn.dataset.itemId, 10);
      const before = getSelectedIds();
      toggleSelectedId(itemId);
      updateResultSelection();
      const after = getSelectedIds();
      const added = after.find((id) => !before.includes(id));
      const removed = before.find((id) => !after.includes(id));
      if (added !== undefined) {
        ensureSelectedBlock();
        selectedBlock.appendChild(
          buildChip(
            added,
            btn.dataset.itemName || "",
            btn.dataset.itemSymbol || "",
            btn.dataset.itemValue || "",
            true
          )
        );
      }
      if (removed !== undefined && selectedBlock) {
        const chip = selectedBlock.querySelector('[data-item-pk="' + String(removed) + '"]');
        if (chip) {
          chip.remove();
          if (!selectedBlock.querySelector(".wm-item-picker-chip")) {
            selectedBlock.remove();
            selectedBlock = null;
          }
        }
      }
      // Keep focus in the search box for multi-pick.
      searchInput.focus();
    }

    function handleKeyDown(event) {
      if (!resultsContainer.classList.contains("show")) {
        return;
      }

      switch (event.key) {
        case "ArrowDown":
          event.preventDefault();
          if (selectedIndex < resultButtons.length - 1) {
            highlightIndex(selectedIndex + 1);
          } else if (resultButtons.length > 0) {
            highlightIndex(0);
          }
          break;
        case "ArrowUp":
          event.preventDefault();
          if (selectedIndex > 0) {
            highlightIndex(selectedIndex - 1);
          } else if (resultButtons.length > 0) {
            highlightIndex(resultButtons.length - 1);
          }
          break;
        case "Enter":
          event.preventDefault();
          pickHighlighted();
          break;
        case "Escape":
          hideResults();
          searchInput.focus();
          break;
        case "Tab":
          // Let browser handle tab, but close results
          hideResults();
          break;
        // Space: do not handle. It must type a space in the search box.
      }
    }

    function handleSearchInput() {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        // htmx will handle the request via hx-trigger
        // We just need to show results when they arrive
      }, DEBOUNCE_MS);
    }

    function handleClickOutside(event) {
      if (!root.contains(event.target)) {
        hideResults();
      }
    }

    function handleResultMousedown(event) {
      // Prevent mousedown from blurring the search box when clicking a result.
      event.preventDefault();
    }

    function handleResultClick(event) {
      const btn = event.target.closest(".wm-item-picker-result");
      if (!btn) return;

      if (isMulti) {
        handleMultiPick(btn);
      } else {
        selectPickedItem(btn);
      }
    }

    // Change / Remove buttons on the selected-state chips
    root.addEventListener("click", (event) => {
      const changeBtn = event.target.closest(".wm-item-picker-change");
      if (changeBtn) {
        hideResults();
        searchWrapper.hidden = false;
        searchInput.focus();
        return;
      }
      const removeBtn = event.target.closest(".wm-item-picker-remove");
      if (removeBtn) {
        const chip = removeBtn.closest(".wm-item-picker-chip");
        hideResults();
        if (isMulti) {
          const pk = chip ? parseInt(chip.dataset.itemPk, 10) : NaN;
          if (!Number.isNaN(pk)) {
            removeSelectedId(pk);
          }
          chip?.remove();
          if (selectedBlock && !selectedBlock.querySelector(".wm-item-picker-chip")) {
            selectedBlock.remove();
            selectedBlock = null;
          }
        } else {
          setSelectedIds([]);
          selectedBlock?.remove();
          selectedBlock = null;
          searchWrapper.hidden = false;
        }
        searchInput.focus();
        return;
      }
    });

    // Listen for htmx:afterSwap on results container to update buttons
    resultsContainer.addEventListener("htmx:afterSwap", () => {
      refreshResultButtons();
      ensureOptionIds();
      if (resultButtons.length > 0) {
        showResults();
        // Set initial highlight without moving focus.
        highlightIndex(0);
      } else {
        hideResults();
      }
    });

    // Listen for htmx:beforeSwap to know when new results are coming
    resultsContainer.addEventListener("htmx:beforeSwap", () => {
      selectedIndex = -1;
      searchInput.removeAttribute("aria-activedescendant");
    });

    // Initial button scan
    refreshResultButtons();

    // Event listeners
    searchInput.addEventListener("input", handleSearchInput);
    searchInput.addEventListener("keydown", handleKeyDown);
    searchInput.addEventListener("focus", () => {
      if (resultButtons.length > 0) {
        showResults();
      }
    });
    resultsContainer.addEventListener("mousedown", handleResultMousedown);
    resultsContainer.addEventListener("click", handleResultClick);
    document.addEventListener("click", handleClickOutside);

    // Cleanup on remove (for dynamic content)
    root._itemPickerCleanup = () => {
      document.removeEventListener("click", handleClickOutside);
    };
  }

  // Initialize on DOMContentLoaded
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  // Re-initialize for dynamically added content (htmx)
  document.body.addEventListener("htmx:afterSwap", (event) => {
    if (event.detail.target && event.detail.target.querySelectorAll) {
      event.detail.target.querySelectorAll("[data-item-picker]").forEach(setupPicker);
    }
  });
})();
