/* Keyboard shortcuts (Contract).
   One registry in accounts/keyboard_shortcuts.py feeds both this file and the
   help popup.  shortcuts.js reads the resolved list from the json_script
   element that base.html renders.  Match on e.key (typed letter), not e.code,
   so ? (Shift+/) opens the help popup and / opens the command palette.
   Ctrl+K / Cmd+K opens the command palette directly (standard convention).
   The help modal is shown/hidden without Bootstrap's JS API so that Escape
   handling works reliably regardless of focus position.
*/
document.addEventListener("DOMContentLoaded", function () {
  // Read the resolved shortcut list from the json_script block in base.html.
  const script = document.getElementById("wm-keyboard-shortcuts");
  const shortcuts = script ? JSON.parse(script.textContent) : [];

  // Build key -> entry map from `keys` (bare) and `aliases` (mod+x).
  const keyMap = new Map();
  for (const sc of shortcuts) {
    for (const key of sc.keys) {
      keyMap.set(key.toLowerCase(), sc);
    }
    if (sc.aliases) {
      for (const alias of sc.aliases) {
        keyMap.set(alias.toLowerCase(), sc);
      }
    }
  }

  // HANDLERS: one function per action.  shortcuts.js owns all of them.
  const HANDLERS = {
    nav(shortcut, e) {
      e.preventDefault();
      window.location.href = shortcut.url;
    },
    nextItem(shortcut, e) {
      e.preventDefault();
      focusNextItem();
    },
    prevItem(shortcut, e) {
      e.preventDefault();
      focusPrevItem();
    },
    commandPalette(shortcut, e) {
      e.preventDefault();
      const palette = document.querySelector('[x-data*="wmCommandPalette"]');
      if (palette && palette._x_dataStack) {
        palette._x_dataStack[0].openPalette();
      }
    },
    help(shortcut, e) {
      const el = document.getElementById("wm-keyboard-help");
      if (!el) return;
      // Remember the element that had focus so we can return to it on close.
      lastFocusedElement = e.target || document.activeElement || document.body;
      // Show the modal manually (avoid Bootstrap JS so Escape always works).
      el.setAttribute("aria-modal", "true");
      el.setAttribute("role", "dialog");
      el.classList.add("show");
      el.style.display = "block";
      el.removeAttribute("aria-hidden");
      document.body.classList.add("modal-open");
      // Add a backdrop if none exists.
      if (!document.querySelector(".modal-backdrop")) {
        const backdrop = document.createElement("div");
        backdrop.className = "modal-backdrop fade show";
        document.body.appendChild(backdrop);
      }
      // Trap focus inside the modal: focus the close button.
      const closeBtn = el.querySelector('[data-bs-dismiss="modal"], .btn-close');
      if (closeBtn) closeBtn.focus();
    },
  };

  // Open the command palette on Ctrl+K / Cmd+K (not registry-driven; standard).
  function openCommandPalette(e) {
    e.preventDefault();
    const palette = document.querySelector('[x-data*="wmCommandPalette"]');
    if (palette && palette._x_dataStack) {
      palette._x_dataStack[0].openPalette();
    }
  }

  // Check if element is an input-like element
  function isInputElement(el) {
    if (!el) return false;
    const tag = el.tagName.toLowerCase();
    return (
      tag === "input" ||
      tag === "textarea" ||
      tag === "select" ||
      el.isContentEditable ||
      el.closest('[contenteditable="true"]') !== null
    );
  }

  // Focusable items for j/k navigation
  function getFocusableItems() {
    return Array.from(document.querySelectorAll(
      'a.wm-menu-link, .wm-card a, .table tbody tr td:first-child a, .wm-data-table tbody tr'
    )).filter(el => el.checkVisibility
      ? el.checkVisibility({ visibilityProperty: true })
      : el.offsetParent !== null);
  }

  let currentFocusIndex = -1;
  let lastFocusedElement = null;

  function focusNextItem() {
    const items = getFocusableItems();
    if (items.length === 0) return;
    currentFocusIndex = (currentFocusIndex + 1) % items.length;
    items[currentFocusIndex].focus();
    items[currentFocusIndex].scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function focusPrevItem() {
    const items = getFocusableItems();
    if (items.length === 0) return;
    currentFocusIndex = (currentFocusIndex - 1 + items.length) % items.length;
    items[currentFocusIndex].focus();
    items[currentFocusIndex].scrollIntoView({ behavior: "smooth", block: "center" });
  }

  // Reset focus index on click
  document.addEventListener("click", function () {
    currentFocusIndex = -1;
  });

  // Handle keyboard events
  document.addEventListener("keydown", function (e) {
    // Don't trigger shortcuts in input fields
    const inInput = isInputElement(document.activeElement);

    // No Alt key
    if (e.altKey) return;

    // Escape: close the help modal if open (capture phase below handles this).
    if (e.key === "Escape") return;

    // Ctrl+K / Cmd+K: command palette (standard convention, direct)
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      openCommandPalette(e);
      return;
    }

    // Build the key from e.key (lower-case)
    const key = e.key.toLowerCase();

    // With modifier: only mod+aliases fire (e.g. Ctrl+G -> command palette)
    if (e.metaKey || e.ctrlKey) {
      const shortcut = keyMap.get(key);
      if (shortcut && shortcut.aliases && shortcut.aliases.includes(key)) {
        const handler = HANDLERS[shortcut.action];
        if (handler) handler(shortcut, e);
      }
      return;
    }

    // Bare key: must not be in an input
    if (inInput) return;

    const shortcut = keyMap.get(key);
    if (!shortcut) return;

    const handler = HANDLERS[shortcut.action];
    if (handler) handler(shortcut, e);
  });

  // Capture-phase Escape handler: closes the help modal if open.  Runs in
  // capture phase so it fires before Bootstrap's bubble-phase dismiss handler
  // (which calls stopPropagation).  Also refocuses the opener on close.
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    const el = document.getElementById("wm-keyboard-help");
    if (!el || !el.classList.contains("show")) return;
    e.stopImmediatePropagation();
    e.preventDefault();
    el.classList.remove("show");
    el.style.display = "none";
    el.setAttribute("aria-hidden", "true");
    document.body.classList.remove("modal-open");
    const backdrop = document.querySelector(".modal-backdrop");
    if (backdrop) backdrop.remove();
    if (lastFocusedElement) {
      lastFocusedElement.focus();
      lastFocusedElement = null;
    }
  }, true);

  // Export for testing
  window.wmShortcuts = {
    shortcuts,
    handlers: HANDLERS,
  };
});
