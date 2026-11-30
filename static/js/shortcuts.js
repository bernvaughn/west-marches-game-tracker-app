/* Keyboard shortcuts (Contract).
   One registry in accounts/keyboard_shortcuts.py feeds both this file and the
   help popup.  shortcuts.js reads the resolved list from a data attribute
   on a hidden div in base.html (avoids inline script for CSP).  Match on
   e.key (typed letter), not e.code, so ? (Shift+/) opens the help popup
   and / opens the command palette.  Ctrl+K / Cmd+K opens the command
   palette directly (standard convention).  The help modal is shown with
   Bootstrap's JS API so that Escape, focus trap, backdrop and close buttons
   all work correctly.
*/
document.addEventListener("DOMContentLoaded", function () {
  // Read the resolved shortcut list from the data attribute in base.html.
  const dataEl = document.getElementById("wm-keyboard-shortcuts-data");
  const shortcuts = dataEl ? JSON.parse(dataEl.dataset.shortcuts) : [];

  // Build two maps: bare keys (no modifier) and aliases (with Ctrl/Cmd).
  const bareKeyMap = new Map();
  const aliasMap = new Map();
  for (const sc of shortcuts) {
    for (const key of sc.keys) {
      bareKeyMap.set(key.toLowerCase(), sc);
    }
    if (sc.aliases) {
      for (const alias of sc.aliases) {
        aliasMap.set(alias.toLowerCase(), sc);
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
      const modal = bootstrap.Modal.getOrCreateInstance(el);
      modal.show();
    },
  };

  // Check if element is an input-like element
  function isInputElement(el) {
    if (!el) return false;
    const tag = el.tagName.toLowerCase();
    if (
      tag === "input" ||
      tag === "textarea" ||
      tag === "select" ||
      el.isContentEditable ||
      el.closest('[contenteditable="true"]') !== null
    ) {
      return true;
    }
    // role=combobox|textbox|searchbox means the element is an input field
    const role = el.getAttribute("role");
    if (role && /^(combobox|textbox|searchbox)$/.test(role)) {
      return true;
    }
    // Inside a modal/dialog text field
    if (el.closest("[role=dialog], .modal") && (tag === "input" || tag === "textarea")) {
      return true;
    }
    return false;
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

    // Escape: Bootstrap handles closing the help modal.  Do nothing here so
    // Bootstrap's own dismiss handler fires.
    if (e.key === "Escape") return;

    // With modifier: only mod+aliases fire (e.g. Ctrl+K -> command palette)
    if (e.metaKey || e.ctrlKey) {
      const shortcut = aliasMap.get(e.key.toLowerCase());
      if (shortcut) {
        const handler = HANDLERS[shortcut.action];
        if (handler) handler(shortcut, e);
      }
      return;
    }

    // Bare key: skip while the help popup is open.
    if (document.getElementById("wm-keyboard-help")?.classList.contains("show")) return;

    // Bare key: guard against IME composition and keys already handled by another listener.
    if (e.isComposing || e.defaultPrevented) return;

    // Bare key: must not be in an input
    if (inInput) return;

    const shortcut = bareKeyMap.get(e.key.toLowerCase());
    if (!shortcut) return;

    const handler = HANDLERS[shortcut.action];
    if (handler) handler(shortcut, e);
  });

  // Modal focus management: remember opener, hide j/k rows when no list items,
  // refocus opener on close.  Focus the close button on open for accessibility.
  const helpModalEl = document.getElementById("wm-keyboard-help");
  if (helpModalEl) {
    helpModalEl.addEventListener("show.bs.modal", function (evt) {
      lastFocusedElement = evt.relatedTarget || document.activeElement || document.body;
      const items = getFocusableItems();
      const rows = helpModalEl.querySelectorAll("[data-wm-needs-list]");
      rows.forEach(row => {
        row.style.display = items.length === 0 ? "none" : "";
      });
    });

    helpModalEl.addEventListener("shown.bs.modal", function () {
      // Focus the close button for accessibility (focus trap entry point).
      const closeBtn = helpModalEl.querySelector('[data-bs-dismiss="modal"], .btn-close');
      if (closeBtn) closeBtn.focus();
    });

    helpModalEl.addEventListener("hidden.bs.modal", function () {
      if (lastFocusedElement) {
        lastFocusedElement.focus();
        lastFocusedElement = null;
      }
    });
  }

  // Export for testing
  window.wmShortcuts = {
    shortcuts,
    handlers: HANDLERS,
  };
});
