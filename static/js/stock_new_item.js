// Adds an item created in the modal to the stock form's item picker and selects it.
document.body.addEventListener("itemCreated", (evt) => {
  const { id, name } = evt.detail;
  // Find the picker that holds the item hidden input.
  const picker = document.querySelector(
    '[data-item-picker] input[type="hidden"][name="item"]'
  );
  if (!picker) return;
  const root = picker.closest("[data-item-picker]");
  if (!root) return;
  // Dispatch a pick event so item_picker.js shows the new item as chosen.
  root.dispatchEvent(
    new CustomEvent("wm:item-picker-pick", { detail: { pk: id, name }, bubbles: true })
  );
});
