/* Character sheet: each tab other than the open one starts as an empty panel
   (data-wm-lazy-panel) that htmx fills when the tab is shown. This script
   keeps filled panels hidden when their tab is closed, fills every panel
   before printing, and fills them for a #id that is not on the page yet. */
(function () {
  "use strict";

  const LAZY = "[data-wm-lazy-panel]";
  const PANEL = ".wm-sheet-tabpanel";

  function tabOf(panel) {
    return document.querySelector('[role="tab"][aria-controls="' + panel.id + '"]');
  }

  function syncHidden(panel) {
    const tab = tabOf(panel);
    if (tab) panel.hidden = tab.getAttribute("aria-selected") !== "true";
  }

  function onLoaded(event) {
    const loaded = event.detail && event.detail.elt;
    if (loaded && loaded.matches && loaded.matches(PANEL)) syncHidden(loaded);
  }

  function fill(placeholder, html) {
    const holder = document.createElement("template");
    holder.innerHTML = html.trim();
    const panel = holder.content.firstElementChild;
    if (!panel || !placeholder.isConnected) return;
    placeholder.replaceWith(panel);
    syncHidden(panel);
    if (window.htmx) window.htmx.process(panel);
  }

  function loadForPrint() {
    for (const placeholder of document.querySelectorAll(LAZY)) {
      const request = new XMLHttpRequest();
      request.open("GET", placeholder.getAttribute("hx-get"), false);
      request.setRequestHeader("HX-Request", "true");
      try {
        request.send();
      } catch {
        continue;
      }
      if (request.status === 200) fill(placeholder, request.responseText);
    }
  }

  function loadForHash() {
    let id;
    try {
      id = decodeURIComponent(window.location.hash.slice(1));
    } catch {
      return;
    }
    if (!id || document.getElementById(id)) return;
    const placeholders = Array.from(document.querySelectorAll(LAZY));
    if (!placeholders.length) return;
    const loads = placeholders.map((placeholder) =>
      fetch(placeholder.getAttribute("hx-get"), {
        headers: { "HX-Request": "true" },
        credentials: "same-origin",
      })
        .then((response) => (response.ok ? response.text() : ""))
        .then((html) => html && fill(placeholder, html))
    );
    // The loaded panels stay hidden, so tabs.js reveals the one with the target.
    Promise.allSettled(loads).then(() => {
      if (document.getElementById(id)) window.dispatchEvent(new Event("hashchange"));
    });
  }

  function init() {
    if (document.body.dataset.wmSheetPanels) return;
    document.body.dataset.wmSheetPanels = "true";
    document.addEventListener("htmx:load", onLoaded);
    window.addEventListener("beforeprint", loadForPrint);
    window.addEventListener("hashchange", loadForHash);
    loadForHash();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
