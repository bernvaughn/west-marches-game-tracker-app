/* Container opening animation (slice C).
   Plays a short shake, lid pop and staggered item reveal for a stored open
   result. Never rolls and never fetches; Replay re-plays the same DOM.
   Honours prefers-reduced-motion (instant reveal, no shake, no particles).
   Keyboard/screen-reader friendly: result is announced in an aria-live region.
 */
(function () {
  var OPEN_RESULT_ATTR = "data-wm-open-result";
  var REVEAL_ATTR = "data-wm-reveal";
  var REVEALED_ATTR = "data-wm-revealed";
  var ITEM_ATTR = "data-wm-reveal-item";
  var LIVE_ATTR = "data-wm-live";
  var COINS_ATTR = "data-wm-coins";
  var ANNOUNCE_ATTR = "data-wm-coins-announce";
  var REPLAY_ATTR = "data-wm-replay";
  var FANFARE_ATTR = "data-fanfare";
  var ARMED_CLASS = "wm-reveal--armed";
  var MODAL_ID = "app-modal";
  var REDUCED_MQ = "(prefers-reduced-motion: reduce)";
  var STAGGER_MS = 120;
  var FALLBACK_MS = 2000;

  var mq = matchMedia(REDUCED_MQ);
  var armedRoots = new Set();

  function liveText(root, text) {
    var live = root.querySelector("[" + LIVE_ATTR + "]");
    if (live) live.textContent = text;
  }

  function messageFor(root) {
    var items = Array.from(root.querySelectorAll("[" + ITEM_ATTR + "]"));
    var heading = root.querySelector("h2");
    var parts = [];
    if (heading && heading.textContent) parts.push(heading.textContent.trim());
    if (items.length) {
      parts.push("You received: " + items.map(function (item) { return item.textContent.trim(); }).join(", ") + ".");
    }
    var coinSentence = "";
    if (window.wmCoinSpinner) {
      coinSentence = window.wmCoinSpinner.announcement(root);
    } else {
      var block = root.querySelector("[" + COINS_ATTR + "]");
      if (block) coinSentence = block.getAttribute(ANNOUNCE_ATTR) || "";
    }
    if (coinSentence) parts.push(coinSentence);
    if (!items.length && !coinSentence) {
      parts.push("Nothing was inside.");
    }
    return parts.join(" ");
  }

  function showAll(root) {
    root.classList.remove(ARMED_CLASS);
    armedRoots.delete(root);
    Array.from(root.querySelectorAll("[" + ITEM_ATTR + "]")).forEach(function (item) {
      item.style.opacity = "1";
      item.style.transform = "none";
      item.style.removeProperty("--wm-i");
    });
    var chest = root.querySelector(".wm-chest");
    if (chest) chest.style.display = "none";
  }

  function finish(root) {
    root.classList.remove(ARMED_CLASS);
    armedRoots.delete(root);
    var live = root.querySelector("[" + LIVE_ATTR + "]");
    if (live && !live.textContent) liveText(root, messageFor(root));
  }

  function animateReveal(root) {
    var items = Array.from(root.querySelectorAll("[" + ITEM_ATTR + "]"));

    /* Reduced motion: instant reveal, no animation. */
    if (mq.matches) {
      showAll(root);
      liveText(root, messageFor(root));
      return;
    }

    var chest = root.querySelector(".wm-chest");
    if (chest) chest.style.display = "block";

    /* Reset for (re)play, then re-arm so CSS animations restart. */
    root.classList.remove(ARMED_CLASS);
    root.offsetHeight; /* force reflow so a re-play restarts the animations */
    items.forEach(function (item) {
      item.style.opacity = "";
      item.style.transform = "";
      item.style.removeProperty("--wm-i");
    });
    root.classList.add(ARMED_CLASS);
    armedRoots.add(root);
    items.forEach(function (item, index) {
      item.style.setProperty("--wm-i", index);
    });

    var pending = items.length;
    var settled = false;
    var finishReveal = function () {
      if (settled) return;
      settled = true;
      items.forEach(function (item) {
        item.removeEventListener("animationend", onItemEnd);
      });
      finish(root);
    };
    var onItemEnd = function () {
      pending -= 1;
      if (pending <= 0) finishReveal();
    };
    items.forEach(function (item) {
      item.addEventListener("animationend", onItemEnd, { once: true });
    });
    setTimeout(finishReveal, FALLBACK_MS);
  }

  /* Flip to reduce mid-animation: finish every armed reveal at once. */
  mq.addEventListener("change", function (event) {
    if (!event.matches) return;
    armedRoots.forEach(function (root) {
      showAll(root);
      liveText(root, messageFor(root));
    });
  });

  function addReplayButton(root) {
    if (root.querySelector("[" + REPLAY_ATTR + "]")) return;
    var button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-outline-secondary wm-replay";
    button.setAttribute(REPLAY_ATTR, "");
    button.textContent = "Replay";
    button.addEventListener("click", function () {
      animateReveal(root);
    });
    var reveal = root.querySelector("[" + REVEAL_ATTR + "]");
    if (reveal) reveal.after(button);
    else root.append(button);
  }

  function init(root) {
    if (!root) return;
    Array.from(root.querySelectorAll("[" + OPEN_RESULT_ATTR + "]")).forEach(function (container) {
      if (container.hasAttribute(REVEALED_ATTR)) return;
      /* The fanfare script owns the reveal inside [data-fanfare]. */
      if (container.querySelector("[" + FANFARE_ATTR + "]")) return;
      var reveal = container.querySelector("[" + REVEAL_ATTR + "]");
      if (!reveal) return;
      container.setAttribute(REVEALED_ATTR, "true");

      var start = function () {
        var items = Array.from(reveal.querySelectorAll("[" + ITEM_ATTR + "]"));
        if (!items.length) {
          /* Nothing to animate; still announce the stored result. */
          liveText(container, messageFor(container));
          return;
        }
        /* Inside [data-fanfare] the fanfare Replay button owns the Replay
           control; container_open.js only re-runs its reveal on replay. */
        if (!container.querySelector('[' + FANFARE_ATTR + ']')) {
          addReplayButton(container);
        }
        animateReveal(container);
      };

      var modal = document.getElementById(MODAL_ID);
      if (modal && !modal.classList.contains("show") && modal.contains(container)) {
        modal.addEventListener("shown.bs.modal", start, { once: true });
      } else {
        start();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    init(document);
  });

  /* htmx swaps the result into #app-modal .modal-content; hook both swap and
   * settle so the reveal is armed regardless of swap timing. */
  document.body.addEventListener("htmx:afterSwap", function () {
    init(document);
  });
  document.body.addEventListener("htmx:afterSettle", function () {
    init(document);
  });

  /* After a successful container open the server sends HX-Trigger:
   * containerOpened. When the modal closes (X, Esc or backdrop) refresh the
   * inventory section so the sheet shows the opened pack gone and its
   * contents added, without a full page reload. No inline JS; CSP unchanged. */
  var containerOpened = false;

  document.body.addEventListener("containerOpened", function () {
    containerOpened = true;
  });

  var pendingIds = [];

  function highlightNewRows(ids) {
    var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var first = null;
    ids.forEach(function (id) {
      var row = document.getElementById("inventory-row-" + id);
      if (!row) return;
      if (!first) first = row;
      if (reduced) return;
      row.classList.remove("wm-flash");
      void row.offsetWidth;
      row.classList.add("wm-flash");
      var clear = function () {
        row.classList.remove("wm-flash");
      };
      row.addEventListener("animationend", clear, { once: true });
      window.setTimeout(clear, 2000);
    });
    if (!first) return;
    first.scrollIntoView({ block: "nearest", behavior: reduced ? "auto" : "smooth" });
    var target = first.querySelector("a[href], button:not([disabled]), input, select, textarea");
    if (!target) {
      target = document.getElementById("sheet-items");
      if (target && !target.hasAttribute("tabindex")) target.setAttribute("tabindex", "-1");
    }
    if (target) target.focus({ preventScroll: true });
  }

  var modalEl = document.getElementById(MODAL_ID);
  if (modalEl) {
    /* modal.js clears the content on hidden, so read the ids on hide. */
    modalEl.addEventListener("hide.bs.modal", function () {
      if (!containerOpened) return;
      var el = modalEl.querySelector("[data-wm-new-items]");
      var raw = el ? el.getAttribute("data-wm-new-items") : "";
      pendingIds = raw.split(",").filter(Boolean);
    });
    modalEl.addEventListener("hidden.bs.modal", function () {
      if (!containerOpened) return;
      containerOpened = false;
      var ids = pendingIds;
      pendingIds = [];
      var inv = document.getElementById("sheet-inventory");
      if (!inv) return;
      var onSettle = function (evt) {
        var cur = document.getElementById("sheet-inventory");
        var elt = evt.detail && evt.detail.elt;
        if (!cur || !elt || !(cur === elt || cur.contains(elt))) return;
        document.body.removeEventListener("htmx:afterSettle", onSettle);
        highlightNewRows(ids);
      };
      document.body.addEventListener("htmx:afterSettle", onSettle);
      htmx.trigger(document.body, "sheetInventoryChanged");
    });
  }
})();
