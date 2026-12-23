/* Starting gear reveal: the move-on timer and the live text.
   container_fanfare.js plays the reveal (reward cards, coins, Skip/Replay,
   sound). This script watches the engine button: when it reads "done" it
   writes the live text and, after a short wait, moves to the next page.
   It never moves on when the root has data-auto-advance="false", when the
   player clicks the page, when the tab is hidden or with reduced motion.
   Replay (state "running") cancels the timer and restarts the wait.
   Loaded with defer; CSP script-src 'self' compatible.
 */
(function () {
  var ROOT_ATTR = "data-wm-starting-reveal";
  var URL_ATTR = "data-sheet-url";
  var COINS_ATTR = "data-coins";
  var CARD_ATTR = "data-wm-reveal-item";
  var ANNOUNCE_ATTR = "data-wm-announce";
  var LIVE_ATTR = "data-wm-live";
  var BUTTON_ATTR = "data-wm-fanfare-replay";
  var STATE_ATTR = "data-wm-fanfare-state";
  var REDUCED_MQ = "(prefers-reduced-motion: reduce)";
  var AFTER_REVEAL_MS = 2500;

  var mq = matchMedia(REDUCED_MQ);

  function init() {
    document.querySelectorAll("[" + ROOT_ATTR + "]").forEach(setup);
  }

  function setup(root) {
    var url = root.getAttribute(URL_ATTR);
    var autoAdvanceOff = root.getAttribute("data-auto-advance") === "false";
    var coinsCp = parseInt(root.getAttribute(COINS_ATTR), 10) || 0;
    var live = root.querySelector("[" + LIVE_ATTR + "]");
    var timer = null;
    var stayOnPage = false;
    var lastState = "";

    function cancelAdvance() {
      stayOnPage = true;
      if (timer !== null) {
        clearTimeout(timer);
        timer = null;
      }
    }

    function announce(text) {
      if (live) live.textContent = text;
    }

    function announcementText() {
      var cards = Array.from(root.querySelectorAll("[" + CARD_ATTR + "]"));
      var parts = [];
      if (cards.length) {
        parts.push(
          "You received: " +
            cards
              .map(function (card) {
                return card.getAttribute(ANNOUNCE_ATTR) || card.textContent.trim();
              })
              .join(", ") +
            "."
        );
      } else {
        parts.push("No items, only coins.");
      }
      if (coinsCp > 0 && typeof window.wmFormatCoins === "function") {
        parts.push("Starting coins: " + window.wmFormatCoins(coinsCp) + ".");
      }
      return parts.join(" ");
    }

    function onDone() {
      announce(announcementText());
      if (autoAdvanceOff || stayOnPage || mq.matches || timer !== null) return;
      timer = setTimeout(function () {
        timer = null;
        location.assign(url);
      }, AFTER_REVEAL_MS);
    }

    function onRunning() {
      cancelAdvance();
      stayOnPage = false;
      announce("");
    }

    function check() {
      var button = root.querySelector("[" + BUTTON_ATTR + "]");
      var state = button ? button.getAttribute(STATE_ATTR) : "done";
      if (state === lastState) return;
      if (state === "done") {
        lastState = state;
        onDone();
      } else if (state === "running") {
        lastState = state;
        onRunning();
      }
    }

    if (typeof MutationObserver === "function") {
      new MutationObserver(check).observe(root, {
        subtree: true,
        childList: true,
        attributes: true,
        attributeFilter: [STATE_ATTR],
      });
    }

    // A click on the page means the player is engaged: stay on this page.
    root.addEventListener("click", function (event) {
      var button = root.querySelector("[" + BUTTON_ATTR + "]");
      if (button && button.contains(event.target)) return;
      cancelAdvance();
    });

    document.addEventListener("visibilitychange", function () {
      if (document.hidden) cancelAdvance();
    });

    mq.addEventListener("change", function (event) {
      if (event.matches) cancelAdvance();
    });

    check();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
