/* Container opened screen: a calm reveal.
   - The coin wheels spin once (coin_spinner.js); items fade up in turn.
   - One button reads Skip during the reveal and Replay after. It never calls the server.
   - Sound switch (off by default), choice kept in localStorage key "containerFanfareSound".
   - Reduced motion: the final result shows at once.
   - The live region announces the full result, including the purse.
   A reward card sets data-wm-announce ("<qty> <name>"); an old row reads its text.
   - CSS animations and Web Animations API only. No inline script/style (CSP).
 */
(function () {
  var FANFARE_ATTR = "data-fanfare";
  var CONTAINER_ICON_ATTR = "data-container-icon";
  var CONTAINER_ICON_CLASS = "wm-fanfare-container-icon";
  var REVEAL_ATTR = "data-wm-reveal";
  var REVEAL_ITEM_ATTR = "data-wm-reveal-item";
  var LIVE_ATTR = "data-wm-live";
  var COINS_ATTR = "data-wm-coins";
  var ANNOUNCE_ATTR = "data-wm-coins-announce";
  var REPLAY_ATTR = "data-wm-fanfare-replay";
  var SOUND_TOGGLE_ATTR = "data-wm-fanfare-sound";
  var ARMED_CLASS = "wm-fanfare--armed";
  var SOUND_KEY = "containerFanfareSound";
  var REDUCED_MQ = "(prefers-reduced-motion: reduce)";
  var STAGGER_MS = 150;
  var ITEM_MS = 300;
  var COIN_MS = 1500;
  var RUN_ATTR = "data-wm-fanfare-run";
  var IN_FLIGHT = new Map(); // root => {timer} for the in-flight run
  var AUDIO_CTX = null;
  var mq = window.matchMedia && window.matchMedia(REDUCED_MQ);
  var PURSE_ATTR = "data-wm-purse-announce";

  function soundOn() {
    try { return localStorage.getItem(SOUND_KEY) === "on"; } catch (e) { return false; }
  }
  function setSound(on) {
    try { localStorage.setItem(SOUND_KEY, on ? "on" : "off"); } catch (e) {}
  }
  function ensureAudio() {
    if (AUDIO_CTX) return AUDIO_CTX;
    var Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return null;
    try { AUDIO_CTX = new Ctx(); } catch (e) { return null; }
    return AUDIO_CTX;
  }
  function playPop() {
    if (!soundOn()) return;
    var ctx = ensureAudio();
    if (!ctx) return;
    try {
      if (ctx.state === "suspended") ctx.resume();
      if (ctx.state !== "running") return;
      var t = ctx.currentTime;
      var osc = ctx.createOscillator();
      var gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(660, t);
      osc.frequency.exponentialRampToValueAtTime(1320, t + 0.08);
      gain.gain.setValueAtTime(0.12, t);
      gain.gain.exponentialRampToValueAtTime(0.001, t + 0.15);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(t);
      osc.stop(t + 0.15);
    } catch (e) { /* audio blocked or unavailable */ }
  }
  function playSettle() {
    if (!soundOn()) return;
    var ctx = ensureAudio();
    if (!ctx) return;
    try {
      if (ctx.state === "suspended") ctx.resume();
      if (ctx.state !== "running") return;
      var t = ctx.currentTime;
      var osc = ctx.createOscillator();
      var gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(880, t);
      osc.frequency.exponentialRampToValueAtTime(440, t + 0.12);
      gain.gain.setValueAtTime(0.1, t);
      gain.gain.exponentialRampToValueAtTime(0.001, t + 0.18);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(t);
      osc.stop(t + 0.18);
    } catch (e) { /* audio blocked or unavailable */ }
  }

  function liveText(root, text) {
    var live = root.querySelector("[" + LIVE_ATTR + "]");
    if (live) live.textContent = text;
  }

  /* Play the coin spinner for the given fanfare root. If the spinner script
     is not yet loaded (fragment script race), listen once for
     wm:coin-spinner-ready and then play. After playing, refresh the live text
     so the coin sentence appears even when the spinner loaded late.
     The COIN_SPINNER_READY flag prevents stacking listeners if Replay is
     clicked before the script loads. */
  var COIN_SPINNER_READY = false;
  function playCoinSpinner(root) {
    if (window.wmCoinSpinner) {
      window.wmCoinSpinner.play(root);
      liveText(root, messageFor(root));
      return;
    }
    if (COIN_SPINNER_READY) return;
    COIN_SPINNER_READY = true;
    document.addEventListener("wm:coin-spinner-ready", function () {
      window.wmCoinSpinner.play(root);
      liveText(root, messageFor(root));
    }, { once: true });
  }

  function messageFor(root) {
    var items = Array.from(root.querySelectorAll("[" + REVEAL_ITEM_ATTR + "]"));
    var scope = root.closest("[data-wm-open-result]") || root;
    var heading = scope.querySelector("h2");
    var parts = [];
    if (heading && heading.textContent) parts.push(heading.textContent.trim());
    if (items.length) {
      parts.push("You received: " + items.map(function (item) { return item.getAttribute("data-wm-announce") || item.textContent.trim(); }).join(", ") + ".");
    }
    var coinSentence = "";
    if (window.wmCoinSpinner) {
      coinSentence = window.wmCoinSpinner.announcement(root);
    } else {
      var block = root.querySelector("[" + COINS_ATTR + "]");
      if (block) coinSentence = block.getAttribute(ANNOUNCE_ATTR) || "";
    }
    if (coinSentence) parts.push(coinSentence);
    var purse = root.querySelector("[data-wm-purse]");
    if (purse && purse.getAttribute(PURSE_ATTR)) parts.push(purse.getAttribute(PURSE_ATTR));
    if (!items.length && !coinSentence) {
      parts.push("Nothing was inside.");
    }
    return parts.join(" ");
  }

  function itemsOf(root) {
    return Array.from(root.querySelectorAll("[" + REVEAL_ITEM_ATTR + "]"));
  }

  /* End of a reveal: items show at once, the button reads Replay. */
  function settle(root) {
    root.classList.remove(ARMED_CLASS);
    itemsOf(root).forEach(function (item) {
      item.style.removeProperty("--wm-fanfare-i");
    });
    setRevealButton(root, false);
  }

  function cancelFanfareRun(root) {
    var run = IN_FLIGHT.get(root);
    if (!run) return;
    clearTimeout(run.timer);
    IN_FLIGHT.delete(root);
  }

  function reducedMotion() {
    return !!(mq && mq.matches);
  }

  function setRevealButton(root, running) {
    var button = root.querySelector("[" + REPLAY_ATTR + "]");
    if (!button) return;
    button.textContent = running ? "Skip" : "Replay";
    button.setAttribute("data-wm-fanfare-state", running ? "running" : "done");
    button.title = running ? "Show the result now." : "Play the reveal again.";
  }

  /* Skip: end the coin spin and the item fade at once. */
  function skip(root) {
    cancelFanfareRun(root);
    root.setAttribute(RUN_ATTR, String((parseInt(root.getAttribute(RUN_ATTR) || "0", 10) || 0) + 1));
    if (window.wmCoinSpinner) window.wmCoinSpinner.finish(root);
    settle(root);
    liveText(root, messageFor(root));
  }

  function animateFanfare(root) {
    cancelFanfareRun(root);
    var items = itemsOf(root);
    var run = (parseInt(root.getAttribute(RUN_ATTR) || "0", 10) || 0) + 1;
    root.setAttribute(RUN_ATTR, String(run));

    /* Reduced motion: the final result shows at once. */
    if (reducedMotion()) {
      playCoinSpinner(root);
      if (window.wmCoinSpinner) window.wmCoinSpinner.finish(root);
      settle(root);
      liveText(root, messageFor(root));
      return;
    }

    playCoinSpinner(root);
    root.classList.remove(ARMED_CLASS);
    root.offsetHeight; // force reflow so the fade restarts
    items.forEach(function (item, index) {
      item.style.setProperty("--wm-fanfare-i", index);
    });
    root.classList.add(ARMED_CLASS);
    setRevealButton(root, true);

    var timer = setTimeout(function () {
      if (root.getAttribute(RUN_ATTR) != String(run)) return;
      cancelFanfareRun(root);
      settle(root);
      liveText(root, messageFor(root));
      playSettle();
    }, Math.max(root.querySelector("[" + COINS_ATTR + "]") ? COIN_MS : 0, items.length ? (items.length - 1) * STAGGER_MS + ITEM_MS : 0) + 100);
    IN_FLIGHT.set(root, { timer: timer });

    items.forEach(function (item, index) {
      setTimeout(function () {
        if (root.getAttribute(RUN_ATTR) == String(run)) playPop();
      }, index * STAGGER_MS);
    });
  }

  function controlsOf(root) {
    return root.querySelector("[data-wm-fanfare-controls]") || root;
  }

  function addReplayButton(root) {
    if (root.querySelector("[" + REPLAY_ATTR + "]")) return;
    var button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-sm btn-outline-secondary wm-fanfare-replay";
    button.setAttribute(REPLAY_ATTR, "");
    button.textContent = "Replay";
    button.addEventListener("click", function () {
      if (button.getAttribute("data-wm-fanfare-state") === "running") skip(root);
      else animateFanfare(root);
    });
    controlsOf(root).append(button);
  }

  function soundLabel(on) {
    return "Sound: " + (on ? "on" : "off");
  }

  function addSoundToggle(root) {
    if (root.querySelector("[" + SOUND_TOGGLE_ATTR + "]")) return;
    var button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-sm btn-outline-secondary wm-fanfare-sound";
    button.setAttribute(SOUND_TOGGLE_ATTR, "");
    button.setAttribute("role", "switch");
    button.setAttribute("aria-label", "Sound");
    button.setAttribute("aria-checked", soundOn() ? "true" : "false");
    button.textContent = soundLabel(soundOn());
    button.addEventListener("click", function () {
      var on = !soundOn();
      setSound(on);
      button.textContent = soundLabel(on);
      button.setAttribute("aria-checked", on ? "true" : "false");
      if (on) ensureAudio(); // user gesture enables audio context
    });
    controlsOf(root).append(button);
  }

  function init(root) {
    if (!root) return;
    Array.from(root.querySelectorAll("[" + FANFARE_ATTR + "]")).forEach(function (container) {
      if (container.hasAttribute("data-wm-fanfare-init")) return;
      container.setAttribute("data-wm-fanfare-init", "true");

      var reveal = container.querySelector("[" + REVEAL_ATTR + "]");
      if (!reveal) return;

      var items = itemsOf(container);
      var hasCoins = !!container.querySelector("[" + COINS_ATTR + "]");
      if (!items.length && !hasCoins) {
        liveText(container, messageFor(container));
        return;
      }

      addReplayButton(container);
      addSoundToggle(container);

      var start = function () {
        animateFanfare(container);
      };

      var modal = document.getElementById("app-modal");
      if (modal && !modal.classList.contains("show") && modal.contains(container)) {
        modal.addEventListener("shown.bs.modal", start, { once: true });
      } else {
        start();
      }
    });
  }

  /* Listen for reduced-motion changes mid-animation. */
  if (mq && mq.addEventListener) {
    mq.addEventListener("change", function (event) {
      if (!event.matches) return;
      document.querySelectorAll("[" + FANFARE_ATTR + "]." + ARMED_CLASS).forEach(function (root) {
        skip(root);
      });
    });
  }

  /* This script can arrive inside an htmx swap, after the swap and settle
     events already fired and after DOMContentLoaded. Init what is on the page now. */
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      init(document);
    });
  } else {
    init(document);
  }
  document.body.addEventListener("htmx:afterSwap", function (evt) {
    init(evt.detail.target || document);
    if (evt.target && evt.target !== evt.detail.target) init(evt.target);
  });
  document.body.addEventListener("htmx:afterSettle", function (evt) {
    init(evt.detail.target || document);
    if (evt.target && evt.target !== evt.detail.target) init(evt.target);
  });
})();