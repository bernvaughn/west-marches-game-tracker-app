// The "About the characters who played" fold: Show more for long text, and follow the Played ticks.
(function () {
  const fold = document.querySelector("[data-about-played]");
  if (!fold) return;

  const texts = new ResizeObserver((entries) => {
    for (const {target} of entries) {
      const button = target.nextElementSibling;
      if (button.getAttribute("aria-expanded") === "false") {
        button.hidden = target.scrollHeight <= target.clientHeight;
      }
    }
  });
  for (const button of fold.querySelectorAll("[data-wm-show-more]")) {
    const text = document.getElementById(button.getAttribute("aria-controls"));
    text.classList.add("is-clamped");
    texts.observe(text);
    button.addEventListener("click", () => {
      const expanded = !text.classList.toggle("is-clamped");
      button.setAttribute("aria-expanded", String(expanded));
      button.textContent = expanded ? "Show less" : "Show more";
    });
  }

  function refresh() {
    fold.hidden = !fold.querySelector("[data-about-entry][data-about-filled]:not([hidden])");
  }

  document.addEventListener("change", (event) => {
    const box = event.target;
    if (!(box instanceof HTMLInputElement) || box.type !== "checkbox") return;
    if (!box.name.endsWith("-played")) return;
    const row = box.closest("[data-wrapup-row]");
    if (!row) return;
    const entry = fold.querySelector(`[data-about-entry="${row.dataset.wrapupRow}"]`);
    if (!entry) return;
    entry.hidden = !box.checked;
    refresh();
  });
})();
