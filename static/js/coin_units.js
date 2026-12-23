/* Coin unit names and mark-up, shared by the player coin scripts (U986).
   The names match ledger.coins.UNIT_NAMES; a test pins them together.
   Public API: window.wmCoinUnits = { NAMES, unitElement(unit) }.
   unitElement builds the same mark-up as the "coins" template filter.
   Guarded against double load. CSP safe: no innerHTML.
 */
(function () {
  if (window.wmCoinUnits) return;

  var NAMES = {
    pp: "platinum pieces",
    gp: "gold pieces",
    sp: "silver pieces",
    cp: "copper pieces"
  };

  function unitElement(unit) {
    var name = NAMES[unit] || unit;
    var abbr = document.createElement("abbr");
    abbr.className = "wm-coin-unit";
    abbr.setAttribute("title", name);
    abbr.setAttribute("data-wm-tooltip", "");
    var short = document.createElement("span");
    short.setAttribute("aria-hidden", "true");
    short.textContent = unit;
    var full = document.createElement("span");
    full.className = "visually-hidden";
    full.textContent = name;
    abbr.appendChild(short);
    abbr.appendChild(full);
    return abbr;
  }

  window.wmCoinUnits = { NAMES: NAMES, unitElement: unitElement };
})();
