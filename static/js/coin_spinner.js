/* Coin spinner (gas-pump digit wheels). Replay only: never rolls, never fetches.
   Reads stored coin parts from [data-wm-coins] and animates digit wheels.
   Public API: window.wmCoinSpinner = { build, play, finish, announcement }.
   Guarded against double load (the partial can load twice).
 */
(function () {
  if (window.wmCoinSpinner) return;

  var COINS_ATTR = "data-wm-coins";
  var PARTS_ATTR = "data-wm-coin-parts";
  var WHEELS_ATTR = "data-wm-coin-wheels";
  var BUILT_ATTR = "data-wm-coins-built";
  var READY_ATTR = "data-wm-coins-ready";
  var STATE_ATTR = "data-wm-coins-state";
  var WHEEL_STATE_ATTR = "data-wm-wheel-state";
  var DIGIT_ATTR = "data-wm-digit";
  var ANNOUNCE_ATTR = "data-wm-coins-announce";
  var VALID_UNITS = { pp: 1, gp: 1, sp: 1, cp: 1 };
  var REDUCED_MQ = "(prefers-reduced-motion: reduce)";
  var BASE_MS = 600;
  var DELTA_MAX = 100;
  var TOTAL_CAP_MS = 900;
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
      if (!Array.isArray(parts) || !parts.length) return;

      var valid = true;
      var parsed = parts.map(function (p) {
        if (!Array.isArray(p) || p.length !== 2) {
          valid = false;
          return null;
        }
        var unit = p[0];
        var amount = p[1];
        if (!Object.hasOwn(VALID_UNITS, unit) || !Number.isSafeInteger(amount) || amount < 0) {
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
        group.className = "wm-coin-group";
        group.setAttribute("data-wm-coin-unit", unit);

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

        var label;
        if (window.wmCoinUnits) {
          label = window.wmCoinUnits.unitElement(unit);
        } else {
          label = document.createElement("span");
          label.className = "wm-coin-unit";
          label.textContent = unit;
        }
        group.appendChild(label);

        wheelsContainer.appendChild(group);
      });
      block.setAttribute(READY_ATTR, "true");
    });
  }

  function digitTransform(wheel) {
    var digit = Number(wheel.getAttribute(DIGIT_ATTR));
    return "translateY(-" + (10 + digit) * CELL_EM + "em)";
  }

  function settleWheel(wheel, strip) {
    strip.style.transform = digitTransform(wheel);
    wheel.setAttribute(WHEEL_STATE_ATTR, "settled");
  }

  function readyBlocks(root) {
    var selector = "[" + READY_ATTR + "]";
    if (!root) return [];
    var blocks = Array.from(root.querySelectorAll(selector));
    if (root.matches && root.matches(selector)) blocks.unshift(root);
    return blocks;
  }

  function nextRun(block) {
    var runId = (RUN_TOKENS.get(block) || 0) + 1;
    RUN_TOKENS.set(block, runId);
    return runId;
  }

  function cancelAnimations(strip) {
    if (!strip.getAnimations) return;
    strip.getAnimations().forEach(function (animation) {
      animation.cancel();
    });
  }

  function finish(root) {
    readyBlocks(root).forEach(function (block) {
      nextRun(block);
      block.querySelectorAll(".wm-coin-wheel").forEach(function (wheel) {
        var strip = wheel.querySelector(".wm-coin-strip");
        cancelAnimations(strip);
        settleWheel(wheel, strip);
      });
      block.setAttribute(STATE_ATTR, "settled");
    });
  }

  function play(root) {
    if (!root) return;
    build(root);

    if (mq && mq.matches) {
      finish(root);
      return;
    }

    readyBlocks(root).forEach(function (block) {
      var wheels = block.querySelectorAll(".wm-coin-wheel");
      block.removeAttribute(STATE_ATTR);
      var runId = nextRun(block);
      var delta = Math.min(DELTA_MAX, TOTAL_CAP_MS / Math.max(wheels.length - 1, 1));
      var remaining = wheels.length;

      wheels.forEach(function (wheel, i) {
        var strip = wheel.querySelector(".wm-coin-strip");
        cancelAnimations(strip);
        strip.style.transform = "";
        wheel.setAttribute(WHEEL_STATE_ATTR, "spinning");

        var anim = strip.animate(
          [
            { transform: "translateY(0)" },
            { transform: digitTransform(wheel) }
          ],
          {
            duration: Math.min(BASE_MS + i * delta, BASE_MS + TOTAL_CAP_MS),
            easing: "cubic-bezier(0.2, 0.7, 0.2, 1)",
            fill: "forwards"
          }
        );
        anim.onfinish = function () {
          if (RUN_TOKENS.get(block) !== runId) return;
          settleWheel(wheel, strip);
          remaining -= 1;
          if (remaining === 0) block.setAttribute(STATE_ATTR, "settled");
        };
      });
    });
  }

  if (mq && mq.addEventListener) {
    mq.addEventListener("change", function () {
      if (mq.matches) finish(document);
    });
  }

  window.wmCoinSpinner = {
    build: build,
    play: play,
    finish: finish,
    announcement: announcement
  };

  document.dispatchEvent(new Event("wm:coin-spinner-ready"));
})();
