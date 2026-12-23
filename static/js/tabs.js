(function () {
  "use strict";

  const selector = "[data-wm-tabs]";
  const panelFor = (tab) => document.getElementById(tab.getAttribute("aria-controls"));

  const FADE = 24;

  function updateEdges(strip) {
    const max = strip.scrollWidth - strip.clientWidth;
    strip.toggleAttribute("data-wm-more-start", strip.scrollLeft > 1);
    strip.toggleAttribute("data-wm-more-end", strip.scrollLeft < max - 1);
  }

  function revealTab(strip, tab) {
    const frame = strip.getBoundingClientRect();
    const bounds = tab.getBoundingClientRect();
    const first = tab === strip.querySelector('[role="tab"]');
    const last = tab === strip.querySelector('[role="tab"]:last-of-type');
    const startGap = first ? 0 : FADE;
    const endGap = last ? 0 : FADE;
    if (bounds.left < frame.left + startGap) {
      strip.scrollLeft += bounds.left - frame.left - startGap;
    } else if (bounds.right > frame.right - endGap) {
      strip.scrollLeft += bounds.right - frame.right + endGap;
    }
    updateEdges(strip);
  }

  function selectTab(root, strip, tabs, selected) {
    for (const tab of tabs) {
      const active = tab === selected;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      const panel = panelFor(tab);
      if (panel) panel.hidden = !active;
      if (panel && active) panel.dispatchEvent(new CustomEvent("wm:tab-show"));
    }

    const url = new URL(window.location.href);
    const param = root.dataset.wmTabsParam;
    const key = selected.dataset.wmTabKey;
    if (key === root.dataset.wmTabsDefault) {
      url.searchParams.delete(param);
    } else {
      url.searchParams.set(param, key);
    }
    history.replaceState(history.state, "", url);
    revealTab(strip, selected);
  }

  function setup(root) {
    if (root.dataset.wmTabsReady) return false;
    const strip = root.querySelector('[role="tablist"]');
    const tabs = Array.from(strip.querySelectorAll('[role="tab"]'));
    if (!tabs.length) return false;
    root.dataset.wmTabsReady = "true";

    for (const [index, tab] of tabs.entries()) {
      tab.addEventListener("click", (event) => {
        if (event.defaultPrevented || event.button !== 0 || event.ctrlKey ||
            event.metaKey || event.shiftKey || event.altKey || !panelFor(tab)) return;
        event.preventDefault();
        selectTab(root, strip, tabs, tab);
      });

      tab.addEventListener("keydown", (event) => {
        if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
        let next;
        switch (event.key) {
          case "ArrowLeft": next = (index + tabs.length - 1) % tabs.length; break;
          case "ArrowRight": next = (index + 1) % tabs.length; break;
          case "Home": next = 0; break;
          case "End": next = tabs.length - 1; break;
          default: return;
        }
        event.preventDefault();
        selectTab(root, strip, tabs, tabs[next]);
        tabs[next].focus({ preventScroll: true });
      });
    }

    strip.addEventListener("scroll", () => updateEdges(strip), { passive: true });
    if (window.ResizeObserver) new ResizeObserver(() => updateEdges(strip)).observe(strip);
    const selected = tabs.find((tab) => tab.getAttribute("aria-selected") === "true");
    if (selected) revealTab(strip, selected);
    updateEdges(strip);
    return true;
  }

  function revealHashTarget() {
    let id;
    try {
      id = decodeURIComponent(window.location.hash.slice(1));
    } catch {
      return;
    }
    const target = document.getElementById(id);
    if (!target) return;

    let revealed = false;
    for (const root of document.querySelectorAll(selector)) {
      const strip = root.querySelector('[role="tablist"]');
      const tabs = Array.from(strip.querySelectorAll('[role="tab"]'));
      const selected = tabs.find((tab) => {
        const panel = panelFor(tab);
        return panel?.hidden && panel.contains(target);
      });
      if (selected) {
        selectTab(root, strip, tabs, selected);
        revealed = true;
      }
    }
    if (revealed) target.scrollIntoView();
  }

  function setupWithin(element) {
    const roots = Array.from(element.querySelectorAll(selector));
    if (element.matches?.(selector)) roots.unshift(element);
    // Reveal the hash only when a new widget was set up, never on a plain swap.
    if (roots.map(setup).includes(true)) revealHashTarget();
  }

  document.addEventListener("DOMContentLoaded", () => setupWithin(document));
  document.addEventListener("htmx:load", (event) => setupWithin(event.detail.elt));
  window.addEventListener("hashchange", revealHashTarget);
})();
