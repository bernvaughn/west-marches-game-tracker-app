/**
 * shop_departments.js
 *
 * Enhances the departments widget with move up, move down, remove, and add-slot buttons.
 * Does not change what is posted; it only swaps select values and keeps DOM order = post order.
 * A role="status" line announces moves for accessibility.
 */

(function () {
  "use strict";

  const MAX_DEPARTMENTS = 12;

  function initWidget(widget) {
    if (widget.dataset.initialized === "true") return;
    widget.dataset.initialized = "true";

    const slotsContainer = widget.querySelector(".wm-departments");
    if (!slotsContainer) return;

    const statusEl = document.createElement("div");
    statusEl.className = "wm-department-status";
    statusEl.setAttribute("role", "status");
    statusEl.setAttribute("aria-live", "polite");
    statusEl.style.position = "absolute";
    statusEl.style.width = "1px";
    statusEl.style.height = "1px";
    statusEl.style.padding = "0";
    statusEl.style.margin = "-1px";
    statusEl.style.overflow = "hidden";
    statusEl.style.clip = "rect(0, 0, 0, 0)";
    statusEl.style.whiteSpace = "nowrap";
    statusEl.style.border = "0";
    widget.appendChild(statusEl);

    function announce(message) {
      statusEl.textContent = message;
    }

    function getSlots() {
      return Array.from(widget.querySelectorAll(".wm-department-slot"));
    }

    function updateSlotIndices() {
      const slots = getSlots();
      slots.forEach((slot, idx) => {
        slot.dataset.index = idx;
        const label = slot.querySelector(".wm-department-label");
        if (label) {
          label.childNodes[0].textContent = `Department ${idx + 1} `;
        }
        const select = slot.querySelector(".wm-department-select");
        if (select) {
          select.id = `${select.name}_${idx}`;
          select.setAttribute("aria-label", `Department ${idx + 1}`);
        }
        const badge = slot.querySelector(".wm-department-badge");
        if (badge) {
          badge.textContent = idx + 1;
        }
        // Update button aria-labels
        const moveUp = slot.querySelector(".wm-dept-move-up");
        if (moveUp) moveUp.setAttribute("aria-label", `Move department ${idx + 1} up`);
        const moveDown = slot.querySelector(".wm-dept-move-down");
        if (moveDown) moveDown.setAttribute("aria-label", `Move department ${idx + 1} down`);
        const remove = slot.querySelector(".wm-dept-remove");
        if (remove) remove.setAttribute("aria-label", `Remove department ${idx + 1}`);
      });
    }

    function createButtons(slot, index) {
      const btnGroup = document.createElement("div");
      btnGroup.className = "wm-dept-buttons btn-group btn-group-sm ms-2";
      btnGroup.setAttribute("role", "group");
      btnGroup.setAttribute("aria-label", `Department ${index + 1} actions`);

      // Move up
      const moveUp = document.createElement("button");
      moveUp.type = "button";
      moveUp.className = "btn btn-outline-secondary wm-dept-move-up";
      moveUp.setAttribute("aria-label", `Move department ${index + 1} up`);
      moveUp.innerHTML = '<svg class="bi" width="16" height="16"><use href="#chevron-up"/></svg>';
      moveUp.addEventListener("click", () => moveSlot(slot, -1));
      btnGroup.appendChild(moveUp);

      // Move down
      const moveDown = document.createElement("button");
      moveDown.type = "button";
      moveDown.className = "btn btn-outline-secondary wm-dept-move-down";
      moveDown.setAttribute("aria-label", `Move department ${index + 1} down`);
      moveDown.innerHTML = '<svg class="bi" width="16" height="16"><use href="#chevron-down"/></svg>';
      moveDown.addEventListener("click", () => moveSlot(slot, 1));
      btnGroup.appendChild(moveDown);

      // Remove
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "btn btn-outline-danger wm-dept-remove";
      remove.setAttribute("aria-label", `Remove department ${index + 1}`);
      remove.innerHTML = '<svg class="bi" width="16" height="16"><use href="#x-lg"/></svg>';
      remove.addEventListener("click", () => removeSlot(slot));
      btnGroup.appendChild(remove);

      return btnGroup;
    }

    function moveSlot(slot, direction) {
      const slots = getSlots();
      const index = slots.indexOf(slot);
      const newIndex = index + direction;
      if (newIndex < 0 || newIndex >= slots.length) return;

      // Swap the select values (and retired badges)
      const selectA = slot.querySelector(".wm-department-select");
      const selectB = slots[newIndex].querySelector(".wm-department-select");
      const retiredA = slot.querySelector(".wm-department-retired");
      const retiredB = slots[newIndex].querySelector(".wm-department-retired");

      const valueA = selectA.value;
      const valueB = selectB.value;

      selectA.value = valueB;
      selectB.value = valueA;

      // Move retired badge if present
      if (retiredA) retiredA.remove();
      if (retiredB) retiredB.remove();

      const isRetiredA = valueA && Array.from(selectA.options).some(
        opt => opt.value === valueA && opt.text.includes("(retired)")
      );
      const isRetiredB = valueB && Array.from(selectB.options).some(
        opt => opt.value === valueB && opt.text.includes("(retired)")
      );

      if (isRetiredB) {
        const badge = document.createElement("span");
        badge.className = "wm-department-retired";
        badge.setAttribute("aria-live", "polite");
        badge.textContent = "Retired";
        slot.querySelector(".wm-department-label").after(badge);
      }
      if (isRetiredA) {
        const badge = document.createElement("span");
        badge.className = "wm-department-retired";
        badge.setAttribute("aria-live", "polite");
        badge.textContent = "Retired";
        slots[newIndex].querySelector(".wm-department-label").after(badge);
      }

      // Update blank state classes
      updateBlankState(slot);
      updateBlankState(slots[newIndex]);

      updateSlotIndices();
      updateAddButton();
      announce(`Department ${index + 1} moved to position ${newIndex + 1}`);
    }

    function removeSlot(slot) {
      const select = slot.querySelector(".wm-department-select");
      select.value = "";
      const retired = slot.querySelector(".wm-department-retired");
      if (retired) retired.remove();
      updateBlankState(slot);
      updateAddButton();
      const slots = getSlots();
      const index = slots.indexOf(slot);
      announce(`Department ${index + 1} cleared`);
    }

    function updateBlankState(slot) {
      const select = slot.querySelector(".wm-department-select");
      const isBlank = !select.value;
      slot.classList.toggle("wm-department-slot--blank", isBlank);
      const badge = slot.querySelector(".wm-department-badge");
      if (badge) {
        badge.style.display = isBlank ? "none" : "";
      }
    }

    function updateAddButton() {
      const slots = getSlots();
      const addContainer = widget.querySelector(".wm-department-add");
      if (!addContainer) return;

      // Count non-blank slots
      const filledCount = slots.filter(s => s.querySelector(".wm-department-select").value).length;

      // Remove existing add button
      const existingBtn = addContainer.querySelector(".wm-dept-add");
      if (existingBtn) existingBtn.remove();

      // Only show add button if we have room and at least one blank slot at the end
      const lastSlot = slots[slots.length - 1];
      const lastSelect = lastSlot ? lastSlot.querySelector(".wm-department-select") : null;
      const lastIsBlank = !lastSelect || !lastSelect.value;

      if (filledCount < MAX_DEPARTMENTS && lastIsBlank && slots.length < MAX_DEPARTMENTS) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-outline-primary wm-dept-add mt-2";
        btn.innerHTML = '<svg class="bi me-1" width="16" height="16"><use href="#plus-lg"/></svg>Add department';
        btn.addEventListener("click", () => addSlot());
        addContainer.appendChild(btn);
      }
    }

    function addSlot() {
      const slots = getSlots();
      if (slots.length >= MAX_DEPARTMENTS) return;

      const template = slots[0].cloneNode(true);
      const newIndex = slots.length;

      // Clear the select value
      const select = template.querySelector(".wm-department-select");
      select.value = "";
      select.id = `${select.name}_${newIndex}`;
      select.setAttribute("aria-label", `Department ${newIndex + 1}`);

      // Remove retired badge if any
      const retired = template.querySelector(".wm-department-retired");
      if (retired) retired.remove();

      // Update label
      const label = template.querySelector(".wm-department-label");
      label.childNodes[0].textContent = `Department ${newIndex + 1} `;

      // Replace buttons
      const oldButtons = template.querySelector(".wm-dept-buttons");
      if (oldButtons) oldButtons.remove();
      const newButtons = createButtons(template, newIndex);
      label.after(newButtons);

      // Update blank state
      updateBlankState(template);

      // Insert before the add container
      const addContainer = widget.querySelector(".wm-department-add");
      widget.insertBefore(template, addContainer);

      updateSlotIndices();
      updateAddButton();
      announce(`Department ${newIndex + 1} added`);
    }

    // Initialize buttons on existing slots
    const slots = getSlots();
    slots.forEach((slot, idx) => {
      const label = slot.querySelector(".wm-department-label");
      const buttons = createButtons(slot, idx);
      label.after(buttons);
      updateBlankState(slot);
    });

    updateSlotIndices();
    updateAddButton();
  }

  function init() {
    document.querySelectorAll(".wm-departments").forEach(initWidget);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
