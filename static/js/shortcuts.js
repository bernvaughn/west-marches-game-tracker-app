/* Keyboard shortcuts (Contract): standard web conventions.
   g = go to (command palette), i = inventory/character, m = map,
   h = home, c = character sheet, j/k = next/prev
*/
document.addEventListener("DOMContentLoaded", function () {
  // Shortcut definitions
  const shortcuts = {
    // Global shortcuts (work everywhere)
    "KeyG": { meta: true, action: "commandPalette" },  // Cmd/Ctrl+G
    "Slash": { meta: false, input: false, action: "commandPalette" },  // / when not in input

    // Navigation shortcuts (when not in input field)
    "KeyH": { meta: false, input: false, action: "nav", url: "/", label: "Home" },
    "KeyI": { meta: false, input: false, action: "nav", url: "/characters/", label: "Characters" },
    "KeyM": { meta: false, input: false, action: "nav", url: "/map/", label: "Map" },
    "KeyC": { meta: false, input: false, action: "nav", url: "/characters/", label: "Character" },
    "KeyQ": { meta: false, input: false, action: "nav", url: "/quests/", label: "Quests" },
    "KeyS": { meta: false, input: false, action: "nav", url: "/shops/", label: "Shops" },
    "KeyT": { meta: false, input: false, action: "nav", url: "/downtime/", label: "Downtime" },

    // Next/prev for lists
    "KeyJ": { meta: false, input: false, action: "nextItem" },
    "KeyK": { meta: false, input: false, action: "prevItem" },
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

  // Get the club slug from the current URL.
  // Real URLs are /c/<slug>/..., not /club/<slug>/...
  function getClubSlug() {
    const match = window.location.pathname.match(/\/c\/([^/]+)/);
    return match ? match[1] : null;
  }

  // Build full URL with club slug.
  // Returns /c/<slug><path> if a club slug is found, otherwise the path unchanged.
  function buildUrl(path) {
    const clubSlug = getClubSlug();
    if (clubSlug && !path.startsWith("http")) {
      return `/c/${clubSlug}${path}`;
    }
    return path;
  }

  // Handle keyboard events
  document.addEventListener("keydown", function (e) {
    // Build key identifier first so we know if this is a meta shortcut.
    let key = e.code;
    if (e.metaKey || e.ctrlKey) {
      key = (e.metaKey ? "Meta+" : "Ctrl+") + key;
    }

    // Check for exact match first
    let shortcut = shortcuts[e.code];

    // Check for meta/ctrl combinations
    if (!shortcut && (e.metaKey || e.ctrlKey)) {
      shortcut = shortcuts[(e.metaKey ? "Meta+" : "Ctrl+") + e.code];
    }

    if (!shortcut) return;

    // Input guard: never fire plain-key shortcuts while focus is in any input
    // field, including type=search boxes inside modals, or when the event is
    // modified/altered in a way that means it isn't a plain keystroke.
    // Meta shortcuts (Ctrl/Cmd+G etc.) are allowed through — they work in
    // inputs and their `input` field is undefined.
    const target = e.target;
    const active = document.activeElement;
    if (
      !(e.metaKey || e.ctrlKey) &&
      (e.altKey ||
        e.isComposing ||
        e.defaultPrevented ||
        isInputElement(target) ||
        isInputElement(active))
    ) {
      return;
    }

    // A shortcut that requires a modifier (Cmd/Ctrl) must not fire on the bare key.
    // Without this, pressing plain "g" in an input field triggers the command
    // palette and swallows the keystroke.
    if (shortcut.meta && !(e.metaKey || e.ctrlKey)) {
      return;
    }

    // A modifier (Cmd/Ctrl) plus a bare-key nav or next/prev shortcut must not
    // also move focus or navigate; leave it to the command palette (Ctrl+K, Ctrl+G).
    if ((e.metaKey || e.ctrlKey) && ["nav", "nextItem", "prevItem"].includes(shortcut.action)) {
      return;
    }

    // Check input restrictions
    if (shortcut.input !== undefined && shortcut.input !== false) {
      return;
    }

    // Prevent default for navigation shortcuts.
    // If there is no club slug (non-club page), do nothing — navigating to a
    // bare path like /shops/ would 404.
    if (shortcut.action === "nav") {
      const clubSlug = getClubSlug();
      if (!clubSlug) {
        return;
      }
      e.preventDefault();
      window.location.href = buildUrl(shortcut.url);
      return;
    }

    if (shortcut.action === "commandPalette") {
      e.preventDefault();
      // Trigger Alpine command palette
      const palette = document.querySelector('[x-data*="wmCommandPalette"]');
      if (palette && palette._x_dataStack) {
        palette._x_dataStack[0].openPalette();
      }
      return;
    }

    if (shortcut.action === "nextItem") {
      e.preventDefault();
      focusNextItem();
      return;
    }

    if (shortcut.action === "prevItem") {
      e.preventDefault();
      focusPrevItem();
      return;
    }
  });

  // Focusable items for j/k navigation
  function getFocusableItems() {
    return Array.from(document.querySelectorAll(
      'a.wm-menu-link, .wm-card a, .table tbody tr td:first-child a, .wm-data-table tbody tr'
    )).filter(el => el.offsetParent !== null); // visible only
  }

  let currentFocusIndex = -1;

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

  // Export for testing
  window.wmShortcuts = {
    getClubSlug,
    buildUrl,
    shortcuts,
  };
});
