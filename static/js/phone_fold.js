(function () {
  "use strict";

  const phone = window.matchMedia("(max-width: 575.98px)");
  const ALLOWED = [5, 10, 15, 20];
  const HEADING = "h1, h2, h3, h4, h5, h6";
  const ERRORS = ".is-invalid, .invalid-feedback, .errorlist";
  let counter = 0;

  function hashTarget() {
    if (location.hash.length <= 1) return null;
    try {
      return document.getElementById(decodeURIComponent(location.hash.slice(1)));
    } catch (e) {
      return null;
    }
  }

  function holds(fold, node) {
    return Boolean(node) && fold.contains(node);
  }

  function buttonFor(box) {
    return document.querySelector('[data-wm-phone-more][aria-controls="' + box.id + '"]');
  }

  function anchorFor(box) {
    if (box.tagName !== "TBODY") return box;
    const table = box.closest("table");
    return table.closest(".wm-table-scroll") || table;
  }

  function syncLimit(box) {
    if (!box.id) box.id = "wm-phone-limit-" + ++counter;
    const existing = buttonFor(box);
    if (box.hasAttribute("data-wm-phone-open")) {
      if (existing) existing.remove();
      return;
    }
    const limit = Number(box.dataset.wmPhoneLimit);
    const count = box.children.length;
    if (!ALLOWED.includes(limit)) {
      box.setAttribute("data-wm-phone-open", "");
      return;
    }
    if (!phone.matches || count <= limit) {
      if (existing) existing.remove();
      return;
    }
    const button = existing || document.createElement("button");
    if (!existing) {
      button.type = "button";
      button.className = "btn btn-outline-secondary wm-phone-more";
      button.setAttribute("data-wm-phone-more", "");
      button.setAttribute("aria-controls", box.id);
      anchorFor(box).after(button);
    }
    button.textContent = "Show all " + count + " " + (box.dataset.wmPhoneNoun || "rows");
  }

  function headingOf(fold) {
    const head = fold.firstElementChild;
    if (!head) return null;
    return head.matches(HEADING) ? head : head.querySelector(HEADING);
  }

  function shouldStartOpen(fold) {
    return Boolean(
      fold.querySelector(ERRORS) ||
        holds(fold, document.activeElement) ||
        holds(fold, hashTarget()),
    );
  }

  function setOpen(fold, open) {
    fold.toggleAttribute("data-wm-phone-open", open);
    const toggle = fold.querySelector("[data-wm-phone-fold-toggle]");
    if (toggle) toggle.setAttribute("aria-expanded", String(open));
  }

  function selectFold(fold) {
    const group = fold.dataset.wmPhoneFoldGroup;
    if (group) {
      for (const other of document.querySelectorAll("[data-wm-phone-fold-group]")) {
        if (other !== fold && other.dataset.wmPhoneFoldGroup === group) setOpen(other, false);
      }
    }
    setOpen(fold, true);
  }

  function makeReady(fold) {
    const heading = headingOf(fold);
    if (!heading || heading.querySelector("a, button, input, select, textarea")) {
      fold.setAttribute("data-wm-phone-ready", "");
      fold.setAttribute("data-wm-phone-open", "");
      return;
    }
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "btn wm-phone-fold-toggle";
    toggle.setAttribute("data-wm-phone-fold-toggle", "");
    toggle.append(...heading.childNodes);
    heading.append(toggle);
    fold.setAttribute("data-wm-phone-ready", "");
    if (shouldStartOpen(fold)) fold.setAttribute("data-wm-phone-open", "");
    toggle.setAttribute("aria-expanded", String(fold.hasAttribute("data-wm-phone-open")));
  }

  function undoReady(fold) {
    const toggle = fold.querySelector("[data-wm-phone-fold-toggle]");
    if (toggle) {
      toggle.replaceWith(...toggle.childNodes);
      fold.removeAttribute("data-wm-phone-ready");
    } else if (fold.hasAttribute("data-wm-phone-ready")) {
      fold.removeAttribute("data-wm-phone-ready");
    }
  }

  function syncFold(fold) {
    const ready = fold.hasAttribute("data-wm-phone-ready");
    if (!phone.matches) {
      if (ready) undoReady(fold);
    } else if (!ready) {
      makeReady(fold);
    } else if (fold.querySelector(ERRORS)) {
      setOpen(fold, true);
    }
  }

  function sync() {
    for (const box of document.querySelectorAll("[data-wm-phone-limit]")) syncLimit(box);
    const groups = new Map();
    for (const fold of document.querySelectorAll("[data-wm-phone-fold]")) {
      syncFold(fold);
      const group = fold.dataset.wmPhoneFoldGroup;
      if (!phone.matches || !group) continue;
      if (!groups.has(group)) groups.set(group, []);
      groups.get(group).push(fold);
    }
    for (const folds of groups.values()) {
      const selected = folds.find((fold) => fold.querySelector(ERRORS)) ||
        folds.find((fold) => holds(fold, hashTarget())) ||
        folds.find((fold) => fold.hasAttribute("data-wm-phone-open")) || folds[0];
      selectFold(selected);
    }
  }

  document.addEventListener("click", (event) => {
    const more = event.target.closest("[data-wm-phone-more]");
    if (more) {
      const box = document.getElementById(more.getAttribute("aria-controls"));
      more.remove();
      if (!box) return;
      const first = box.children[Number(box.dataset.wmPhoneLimit)];
      box.setAttribute("data-wm-phone-open", "");
      if (first) {
        first.setAttribute("tabindex", "-1");
        first.focus();
      }
      return;
    }
    const toggle = event.target.closest("[data-wm-phone-fold-toggle]");
    if (toggle) {
      const fold = toggle.closest("[data-wm-phone-fold]");
      if (fold.dataset.wmPhoneFoldGroup) {
        selectFold(fold);
        toggle.scrollIntoView({ block: "nearest" });
      } else {
        setOpen(fold, !fold.hasAttribute("data-wm-phone-open"));
      }
    }
  });

  document.addEventListener(
    "invalid",
    (event) => {
      const fold = event.target.closest("[data-wm-phone-fold]");
      if (fold && fold.hasAttribute("data-wm-phone-ready")) setOpen(fold, true);
    },
    true,
  );

  window.addEventListener("hashchange", () => {
    const target = hashTarget();
    if (!target) return;
    const fold = target.closest("[data-wm-phone-fold]");
    if (fold && phone.matches) selectFold(fold);
    target.scrollIntoView();
  });
  document.addEventListener("htmx:afterSettle", () => sync());
  phone.addEventListener("change", () => sync());

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => sync());
  } else {
    sync();
  }
})();
