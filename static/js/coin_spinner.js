/* Coin spinner (gas-pump digit wheels). Replay only: never rolls, never fetches.
   Reads stored coin parts from [data-wm-coins] and animates digit wheels.
   Public API: window.wmCoinSpinner = { build, play, announcement }.
   Guarded against double load (the partial can load twice).
 */
(function () {
  if (window.wmCoinSpinner) return;

  var COINS_ATTR = "data-wm-coins";
  var PARTS_ATTR = "data-wm-coin-parts";
  var TEXT_ATTR = "data-wm-coins-text";
  var WHEELS_ATTR = "data-wm-coin-wheels";
  var BUILT_ATTR = "data-wm-coins-built";
  var STATE_ATTR = "data-wm-coins-state";
  var WHEEL_STATE_ATTR = "data-wm-wheel-state";
  var DIGIT_ATTR = "data-wm-digit";
  var ANNOUNCE_ATTR = "data-wm-coins-announce";
  var VALID_UNITS = { pp: 1, gp: 1, sp: 1, cp: 1 };
  var REDUCED_MQ = "(prefers-reduced-motion: reduce)";
  var BASE_MS = 1000;
  var DELTA_MAX = 250;
  var TOTAL_CAP_MS = 1800;
  var CELL_EM = 1.2;

  var mq = window.matchMedia && window.matchMedia(REDUCED_MQ);
  var RUN_TOKENS = new WeakMap();

  function formatCoins(amount) {
    return amount.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function announcement(root) {
    var block = root && root.querySelector ? root.querySelector("[" + COINS_ATTR + "]") : null;
    if (!block) return "";
    var announce = block.getAttribute(ANNOUNCE_ATTR);
    if (announce) return announce;
    var partsText = block.getAttribute(PARTS_ATTR);
    if (!partsText) return "";
    var parts;
    try {
      parts = JSON.parse(partsText);
    } catch (e) {
      return "";
    }
    if (!Array.isArray(parts)) return "";
    var words = parts.map(function (p) {
      if (!Array.isArray(p) || p.length !== 2) return "";
      var unit = p[0];
      var amount = p[1];
      if (!VALID_UNITS[unit]) return "";
      if (!Number.isInteger(amount)) return "";
      return formatCoins(amount) + " " + unit;
    }).filter(Boolean);
    if (!words.length) return "";
    return "You received " + words.join(" ") + ".";
  }

  function makeStrip() {
    var strip = document.createElement("div");
    strip.className = "wm-coin-strip";
    var digits = "012345678901234567890123456789";
    for (var i = 0; i < 30; i++) {
      var cell = document.createElement("div");
      cell.className = "wm-coin-cell";
      cell.textContent = digits.charAt(i);
      strip.appendChild(cell);
    }
    return strip;
  }

  function build(root) {
    if (!root) return;
    var blocks = Array.from(root.querySelectorAll("[" + COINS_ATTR + "]"));
    blocks.forEach(function (block) {
      if (block.hasAttribute(BUILT_ATTR)) return;
      block.setAttribute(BUILT_ATTR, "true");

      var partsText = block.getAttribute(PARTS_ATTR);
      var parts;
      try {
        parts = JSON.parse(partsText);
      } catch (e) {
        return;
      }
      if (!Array.isArray(parts)) return;

      var valid = true;
      var parsed = parts.map(function (p) {
        if (!Array.isArray(p) || p.length !== 2) {
          valid = false;
          return null;
        }
        var unit = p[0];
        var amount = p[1];
        if (!VALID_UNITS[unit] || !Number.isInteger(amount)) {
          valid = false;
          return null;
        }
        return [unit, amount];
      });
      if (!valid) return;

      var wheelsContainer = block.querySelector("[" + WHEELS_ATTR + "]");
      if (!wheelsContainer) return;

      parsed.forEach(function (pair) {
        var unit = pair[0];
        var amount = pair[1];
        var group = document.createElement("span");
        group.className = "wm-coin-group coin coin-" + unit;

        var digits = String(amount);
        digits.split("").forEach(function (d) {
          var wheel = document.createElement("div");
          wheel.className = "wm-coin-wheel";
          wheel.setAttribute(WHEEL_STATE_ATTR, "spinning");
          wheel.setAttribute(DIGIT_ATTR, d);
          var strip = makeStrip();
          wheel.appendChild(strip);
          group.appendChild(wheel);
        });

        var label = document.createElement("span");
        label.className = "wm-coin-unit coin-" + unit;
        label.textContent = unit;
        group.appendChild(label);

        wheelsContainer.appendChild(group);
      });
    });
  }

  function settleWheel(wheel, digit) {
    var strip = wheel.querySelector(".wm-coin-strip");
    if (!strip) return;
    strip.style.transform = "translateY(-" + (20 + parseInt(digit, 10)) * CELL_EM + "em)";
    wheel.setAttribute(WHEEL_STATE_ATTR, "settled");
  }

  function play(root) {
    if (!root) return;
    build(root);

    var blocks = Array.from(root.querySelectorAll("[" + COINS_ATTR + "]"));
    blocks.forEach(function (block) {
      if (!block.hasAttribute(BUILT_ATTR)) return;

      var wheelsContainer = block.querySelector("[" + WHEELS_ATTR + "]");
      if (!wheelsContainer) return;

      var groups = Array.from(wheelsContainer.querySelectorAll(".wm-coin-group"));
      var allWheels = [];
      groups.forEach(function (g) {
        Array.from(g.querySelectorAll(".wm-coin-wheel")).forEach(function (w) {
          allWheels.push(w);
        });
      });

      /* Clear state at the start of each run so a replay is distinguishable
         from the initial settle. Set back to "settled" when all wheels done. */
      block.removeAttribute(STATE_ATTR);

      if (allWheels.length === 0) {
        block.setAttribute(STATE_ATTR, "settled");
        return;
      }

      /* Cancel any in-flight run on this block. */
      var runId = (RUN_TOKENS.get(block) || 0) + 1;
      RUN_TOKENS.set(block, runId);
      var strips = allWheels.map(function (w) {
        return w.querySelector(".wm-coin-strip");
      });
      strips.forEach(function (strip) {
        var anims = strip.getAnimations ? strip.getAnimations() : [];
        anims.forEach(function (a) {
          a.cancel();
        });
      });

      var reduced = mq && mq.matches;
      var n = allWheels.length;
      var delta = Math.min(DELTA_MAX, TOTAL_CAP_MS / Math.max(n - 1, 1));

      var settledCount = 0;
      function wheelSettled() {
        settledCount += 1;
        if (settledCount >= allWheels.length) {
          block.setAttribute(STATE_ATTR, "settled");
        }
      }

      function finishReduced() {
        allWheels.forEach(function (wheel) {
          var digit = wheel.getAttribute(DIGIT_ATTR);
          settleWheel(wheel, digit);
        });
        block.setAttribute(STATE_ATTR, "settled");
      }

      if (reduced) {
        finishReduced();
        return;
      }

      allWheels.forEach(function (wheel, i) {
        var strip = wheel.querySelector(".wm-coin-strip");
        var digit = wheel.getAttribute(DIGIT_ATTR);
        var digitVal = parseInt(digit, 10);
        var duration = BASE_MS + i * delta;
        var stepsCount = 20 + digitVal;

        strip.style.transform = "";
        var anim = strip.animate(
          [
            { transform: "translateY(0)" },
            { transform: "translateY(-" + (20 + digitVal) * CELL_EM + "em)" }
          ],
          {
            duration: duration,
            easing: "steps(" + stepsCount + ")",
            fill: "forwards"
          }
        );

        wheel.setAttribute(WHEEL_STATE_ATTR, "spinning");

        anim.onfinish = function () {
          if (RUN_TOKENS.get(block) !== runId) return;
          settleWheel(wheel, digit);
          wheelSettled();
        };
      });
    });
  }

  /* Reduced-motion change listener mid-run: finish all wheels at once. */
  if (mq && mq.addEventListener) {
    mq.addEventListener("change", function () {
      if (!mq.matches) return;
      document.querySelectorAll("[" + COINS_ATTR + "]").forEach(function (block) {
        if (!block.hasAttribute(BUILT_ATTR)) return;
        var wheelsContainer = block.querySelector("[" + WHEELS_ATTR + "]");
        if (!wheelsContainer) return;
        Array.from(wheelsContainer.querySelectorAll(".wm-coin-wheel")).forEach(function (wheel) {
          var strip = wheel.querySelector(".wm-coin-strip");
          if (!strip) return;
          var anims = strip.getAnimations ? strip.getAnimations() : [];
          anims.forEach(function (a) {
            a.cancel();
          });
          var digit = wheel.getAttribute(DIGIT_ATTR);
          settleWheel(wheel, digit);
        });
        block.setAttribute(STATE_ATTR, "settled");
      });
    });
  }

  window.wmCoinSpinner = {
    build: build,
    play: play,
    announcement: announcement
  };

  document.dispatchEvent(new Event("wm:coin-spinner-ready"));
})();
