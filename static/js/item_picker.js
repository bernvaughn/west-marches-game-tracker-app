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

  function buildChip(pk, name, symbol, value, multi, meta) {
    const chip = document.createElement("div");
    chip.className = "wm-item-picker-chip d-flex align-items-center gap-2 flex-wrap";
    chip.setAttribute("data-item-pk", String(pk));

    chip.appendChild(buildSymbol(symbol));

    const nameEl = document.createElement("span");
    nameEl.className = "fw-medium";
    nameEl.textContent = name;
    chip.appendChild(nameEl);

    if (meta) {
      chip.appendChild(meta.cloneNode(true));
    }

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
      block.appendChild(buildChip(item.pk, item.name, item.symbol, item.value, multi, item.meta));
    }
    return block;
  }

  // Read a result button's data attributes into a plain {pk, name, symbol, value}
  // object, so the enchanted flow's resolve result can reuse the same pick logic.
  function itemFromButton(btn) {
    return {
      pk: parseInt(btn.dataset.itemId, 10),
      name: btn.dataset.itemName || "",
      symbol: btn.dataset.itemSymbol || "",
      value: btn.dataset.itemValue || "",
      meta: btn.querySelector(".wm-item-picker-meta"),
    };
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
    // The noscript block now holds only a message ("Turn on JavaScript to search
    // for items."); chosen items already render as chips outside it.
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
        const item = itemFromButton(resultButtons[selectedIndex]);
        if (isMulti) {
          handleMultiPick(item);
        } else {
          selectPickedItem(item);
        }
      }
    }

    function selectPickedItem(item) {
      const pk = item.pk;
      const name = item.name;
      const symbol = item.symbol;
      const value = item.value;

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
        selectedBlock.appendChild(buildChip(pk, name, symbol, value, true, item.meta));
        // Keep focus in the search box for multi-pick.
        searchInput.focus();
      } else {
        // Replace any existing selected block so a Change-then-pick cycle leaves
        // exactly one chip (the new choice), never a stale old chip.
        if (selectedBlock) {
          selectedBlock.remove();
        }
        searchWrapper.hidden = true;
        selectedBlock = buildSelectedBlock([{ pk, name, symbol, value, meta: item.meta }], false);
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

    function handleMultiPick(item) {
      const itemId = item.pk;
      const before = getSelectedIds();
      toggleSelectedId(itemId);
      updateResultSelection();
      const after = getSelectedIds();
      const added = after.find((id) => !before.includes(id));
      const removed = before.find((id) => !after.includes(id));
      if (added !== undefined) {
        ensureSelectedBlock();
        selectedBlock.appendChild(buildChip(added, item.name, item.symbol, item.value, true, item.meta));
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

      const item = itemFromButton(btn);
      if (isMulti) {
        handleMultiPick(item);
      } else {
        selectPickedItem(item);
      }
    }

    // Fill the hidden input from an enchanted-flow resolve result, like a normal pick.
    function applyResolvedItem(item) {
      if (isMulti) {
        if (!getSelectedIds().includes(item.pk)) {
          addSelectedId(item.pk);
          ensureSelectedBlock();
          selectedBlock.appendChild(buildChip(item.pk, item.name, item.symbol, item.value, true, item.meta));
        }
        searchInput.focus();
      } else {
        selectPickedItem(item);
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

    // Listen for a pick dispatched by another script (e.g. stock_new_item.js)
    // after a new item is created in a modal. detail = {pk, name}.
    root.addEventListener("wm:item-picker-pick", (event) => {
      const { pk, name } = event.detail || {};
      if (!pk) return;
      const item = { pk, name, symbol: "", value: "", meta: undefined };
      if (isMulti) {
        handleMultiPick(item);
      } else {
        selectPickedItem(item);
      }
    });

    // Opt-in enchanted item flow: reveal the button and wire the panel.
    const enchantedOpenBtn = root.querySelector("[data-enchanted-open]");
    const enchantedPanel = root.querySelector("[data-enchanted-panel]");
    if (enchantedOpenBtn && enchantedPanel && root.dataset.enchantmentsUrl) {
      setupEnchantedPicker(root, enchantedOpenBtn, enchantedPanel, {
        isMulti,
        hideResults,
        applyResolvedItem,
      });
      enchantedOpenBtn.hidden = false;
    }

    // Cleanup on remove (for dynamic content)
    root._itemPickerCleanup = () => {
      document.removeEventListener("click", handleClickOutside);
    };
  }

  /**
   * Enchanted item flow inside one picker.
   *
   * Steps: pick an enchantment, search an eligible base, pick the choice when
   * the enchantment has one, then POST resolve. The resolve result is applied
   * through ctx.applyResolvedItem, so the hidden input is filled exactly like a
   * normal pick. All requests are fetch + JSON (no htmx fragments), so no script
   * sits inside a swapped fragment and no hx-swap inheritance applies.
   */
  function setupEnchantedPicker(root, openBtn, panel, ctx) {
    const listUrl = root.dataset.enchantmentsUrl;
    const basesUrlTemplate = root.dataset.enchantmentBasesUrl || "";
    const resolveUrlTemplate = root.dataset.enchantmentResolveUrl || "";
    const rarity = root.dataset.enchantedRarity || "";
    const starting = root.dataset.enchantedStarting === "1";

    const state = {
      enchantment: null,
      base: null,
      choice: "",
      pending: false,
      basesQuery: "",
      basesTimer: null,
    };

    function urlWithPk(template, pk) {
      return template.replace("__PK__", String(pk));
    }

    function getCsrfToken() {
      const input = document.querySelector("input[name=csrfmiddlewaretoken]");
      if (input && input.value) {
        return input.value;
      }
      try {
        const headers = JSON.parse(document.body.getAttribute("hx-headers") || "{}");
        return headers["X-CSRFToken"] || "";
      } catch (e) {
        return "";
      }
    }

    function listParams(extra) {
      const params = new URLSearchParams(extra || {});
      if (rarity) {
        params.set("rarity", rarity);
      }
      if (starting) {
        params.set("starting", "1");
      }
      const qs = params.toString();
      return qs ? "?" + qs : "";
    }

    async function apiGet(url) {
      const resp = await fetch(url, {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      });
      if (!resp.ok) {
        throw new Error("Request failed (" + resp.status + ")");
      }
      return resp.json();
    }

    async function apiPost(url, data) {
      const resp = await fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "X-CSRFToken": getCsrfToken(),
          Accept: "application/json",
          "Content-Type": "application/x-www-form-urlencoded",
        },
        body: new URLSearchParams(data),
      });
      const payload = await resp.json().catch(() => ({}));
      return { status: resp.status, payload };
    }

    function stepsEl() {
      return panel.querySelector("[data-enchanted-steps]");
    }

    function previewEl() {
      return panel.querySelector("[data-enchanted-preview]");
    }

    function showError(message) {
      let el = panel.querySelector("[data-enchanted-error]");
      if (!el) {
        el = document.createElement("div");
        el.className = "alert alert-danger wm-enchanted-error";
        el.setAttribute("role", "alert");
        el.dataset.enchantedError = "1";
        panel.insertBefore(el, panel.firstChild);
      }
      el.textContent = message;
      el.hidden = false;
    }

    function clearError() {
      const el = panel.querySelector("[data-enchanted-error]");
      if (el) {
        el.hidden = true;
        el.textContent = "";
      }
    }

    function clearSteps() {
      const el = stepsEl();
      if (el) {
        el.innerHTML = "";
      }
    }

    function setPreview(text) {
      const el = previewEl();
      if (el) {
        el.textContent = text || "";
      }
    }

    function stepTitle(text) {
      const el = document.createElement("div");
      el.className = "wm-enchanted-step-title fw-medium";
      el.textContent = text;
      return el;
    }

    function optionButton(label, detail) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "wm-enchanted-option";
      const nameEl = document.createElement("span");
      nameEl.className = "fw-medium";
      nameEl.textContent = label;
      btn.appendChild(nameEl);
      if (detail) {
        const detailEl = document.createElement("span");
        detailEl.className = "small text-muted";
        detailEl.textContent = detail;
        btn.appendChild(detailEl);
      }
      return btn;
    }

    function loading(text) {
      const el = document.createElement("div");
      el.className = "small text-muted wm-enchanted-loading";
      el.textContent = text;
      return el;
    }

    function openPanel() {
      panel.hidden = false;
      ctx.hideResults();
      renderSkeleton();
      loadEnchantments();
    }

    function closePanel() {
      panel.hidden = true;
      panel.innerHTML = "";
      state.enchantment = null;
      state.base = null;
      state.choice = "";
      state.pending = false;
      state.basesQuery = "";
    }

    function renderSkeleton() {
      panel.innerHTML = "";
      const head = document.createElement("div");
      head.className = "wm-enchanted-head d-flex align-items-center justify-content-between gap-2";
      const title = document.createElement("strong");
      title.textContent = "Enchanted item";
      head.appendChild(title);
      const cancel = document.createElement("button");
      cancel.type = "button";
      cancel.className = "btn btn-sm btn-outline-secondary";
      cancel.dataset.enchantedCancel = "1";
      cancel.textContent = "Cancel";
      head.appendChild(cancel);
      panel.appendChild(head);

      const error = document.createElement("div");
      error.className = "alert alert-danger wm-enchanted-error";
      error.setAttribute("role", "alert");
      error.dataset.enchantedError = "1";
      error.hidden = true;
      panel.appendChild(error);

      const steps = document.createElement("div");
      steps.className = "wm-enchanted-steps";
      steps.dataset.enchantedSteps = "1";
      panel.appendChild(steps);

      const preview = document.createElement("div");
      preview.className = "wm-enchanted-preview small text-muted";
      preview.dataset.enchantedPreview = "1";
      panel.appendChild(preview);
    }

    async function loadEnchantments() {
      clearError();
      clearSteps();
      setPreview("");
      const steps = stepsEl();
      steps.appendChild(stepTitle("Pick an enchantment"));
      steps.appendChild(loading("Loading…"));
      let data;
      try {
        data = await apiGet(listUrl + listParams());
      } catch (e) {
        steps.innerHTML = "";
        steps.appendChild(stepTitle("Pick an enchantment"));
        showError("Could not load enchantments. Try again.");
        return;
      }
      steps.innerHTML = "";
      steps.appendChild(stepTitle("Pick an enchantment"));
      const enchantments = data.enchantments || [];
      if (enchantments.length === 0) {
        steps.appendChild(loading("No enchantments available for this picker."));
        return;
      }
      for (const ench of enchantments) {
        const detailParts = [];
        if (ench.rarity_label) {
          detailParts.push(ench.rarity_label);
        }
        if (ench.flat_cp) {
          detailParts.push("+" + ench.flat_cp + " cp per unit");
        }
        const btn = optionButton(ench.name_pattern, detailParts.join(" · "));
        btn.dataset.enchPk = String(ench.pk);
        btn.dataset.ench = JSON.stringify(ench);
        steps.appendChild(btn);
      }
    }

    function loadBases() {
      if (!state.enchantment) {
        return;
      }
      clearError();
      clearSteps();
      setPreview("");
      const steps = stepsEl();
      steps.appendChild(stepTitle("Pick a base item for " + state.enchantment.name_pattern));

      const search = document.createElement("input");
      search.type = "search";
      search.className = "form-control form-control-sm wm-enchanted-base-search";
      search.placeholder = "Search base items…";
      search.autocomplete = "off";
      search.value = state.basesQuery;
      search.setAttribute("aria-label", "Search base items");
      steps.appendChild(search);

      const list = document.createElement("div");
      list.className = "wm-enchanted-base-list";
      list.dataset.enchantedBaseList = "1";
      steps.appendChild(list);

      search.addEventListener("input", () => {
        state.basesQuery = search.value;
        clearTimeout(state.basesTimer);
        state.basesTimer = setTimeout(() => fetchBases(), DEBOUNCE_MS);
      });
      search.focus();
      fetchBases();
    }

    async function fetchBases() {
      const list = panel.querySelector("[data-enchanted-base-list]");
      if (!list) {
        return;
      }
      list.innerHTML = "";
      list.appendChild(loading("Loading…"));
      const params = { q: state.basesQuery };
      if (starting) {
        params.starting = "1";
      }
      const qs = new URLSearchParams(params).toString();
      let data;
      try {
        data = await apiGet(urlWithPk(basesUrlTemplate, state.enchantment.pk) + "?" + qs);
      } catch (e) {
        list.innerHTML = "";
        showError("Could not load base items. Try again.");
        return;
      }
      list.innerHTML = "";
      const bases = data.bases || [];
      if (bases.length === 0) {
        list.appendChild(loading("No eligible base items."));
        return;
      }
      for (const base of bases) {
        const btn = optionButton(base.name, base.name_preview + " · " + base.value);
        btn.dataset.basePk = String(base.pk);
        btn.dataset.base = JSON.stringify(base);
        list.appendChild(btn);
      }
    }

    function pickBase(base) {
      state.base = base;
      clearError();
      const rarityText = state.enchantment.rarity_label ? " · " + state.enchantment.rarity_label : "";
      setPreview(base.name_preview + " — " + base.value + rarityText);
      const choices = state.enchantment.choices || [];
      if (choices.length > 0) {
        renderChoices(choices);
      } else {
        state.choice = "";
        resolve();
      }
    }

    function renderChoices(choices) {
      clearSteps();
      const steps = stepsEl();
      const label = state.enchantment.choice_label || "choice";
      steps.appendChild(stepTitle("Pick a " + label + " for " + state.enchantment.name_pattern));
      for (const choice of choices) {
        const btn = optionButton(choice, "");
        btn.dataset.choice = choice;
        steps.appendChild(btn);
      }
    }

    async function resolve() {
      if (state.pending || !state.enchantment || !state.base) {
        return;
      }
      state.pending = true;
      clearError();
      setPreview("Creating " + state.base.name_preview + "…");
      const data = { base: String(state.base.pk), choice: state.choice };
      if (starting) {
        data.starting = "1";
      }
      let result;
      try {
        result = await apiPost(urlWithPk(resolveUrlTemplate, state.enchantment.pk), data);
      } catch (e) {
        state.pending = false;
        showError("Could not create the enchanted item. Try again.");
        return;
      }
      state.pending = false;
      if (result.status === 200 && result.payload.pk) {
        closePanel();
        ctx.applyResolvedItem({
          pk: result.payload.pk,
          name: result.payload.name || "",
          symbol: result.payload.symbol || "",
          value: result.payload.value || "",
        });
        return;
      }
      showError(result.payload.error || "Could not create the enchanted item.");
    }

    openBtn.addEventListener("click", () => {
      if (panel.hidden) {
        openPanel();
      } else {
        closePanel();
      }
    });

    panel.addEventListener("click", (event) => {
      const cancel = event.target.closest("[data-enchanted-cancel]");
      if (cancel) {
        closePanel();
        return;
      }
      if (state.pending) {
        return;
      }
      const enchBtn = event.target.closest("[data-ench-pk]");
      if (enchBtn) {
        state.enchantment = JSON.parse(enchBtn.dataset.ench);
        state.base = null;
        state.choice = "";
        loadBases();
        return;
      }
      const baseBtn = event.target.closest("[data-base-pk]");
      if (baseBtn) {
        pickBase(JSON.parse(baseBtn.dataset.base));
        return;
      }
      const choiceBtn = event.target.closest("[data-choice]");
      if (choiceBtn) {
        state.choice = choiceBtn.dataset.choice;
        resolve();
      }
    });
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
