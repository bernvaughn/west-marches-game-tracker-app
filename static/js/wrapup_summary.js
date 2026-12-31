(function () {
  var box = document.querySelector("[data-wrapup-give]");
  if (!box) return;
  var form = box.closest("form");

  function plural(n, word) {
    return n === 1 ? n + " " + word : n + " " + word + "s";
  }

  function amountPart(amounts, unit) {
    var n = amounts.length;
    var first = amounts[0];
    var same = amounts.every(function (a) { return a === first; });
    if (same) return first + " " + unit + " each to " + plural(n, "character");
    var sum = amounts.reduce(function (a, b) { return a + b; }, 0);
    return sum + " " + unit + " in total to " + plural(n, "character");
  }

  function sentence(xp, points, loot, places, tiles) {
    var parts = [];
    if (xp.length) parts.push(amountPart(xp, "XP"));
    if (points.length) {
      var one = points.every(function (p) { return p === 1; });
      var part = amountPart(points, one ? "downtime point" : "downtime points");
      if (xp.length && points.length === xp.length) part = part.slice(0, part.lastIndexOf(" to "));
      parts.push(part);
    }
    if (loot) parts.push("coins or items to " + plural(loot, "character"));
    if (places) parts.push("map credit for " + plural(places, "location"));
    if (tiles) parts.push("visits on " + plural(tiles, "tile"));
    if (!parts.length) return "This will give no XP, points, loot or map credit.";
    var joined;
    if (parts.length === 1) joined = parts[0];
    else if (parts.length === 2) joined = parts.join(" and ");
    else joined = parts.slice(0, -1).join(", ") + ", and " + parts[parts.length - 1];
    return "This will give " + joined + ".";
  }

  function num(el) {
    if (!el || el.value.trim() === "") return null;
    var n = parseInt(el.value, 10);
    return isNaN(n) ? null : n;
  }

  var FACTORS = { pp: 1000, gp: 100, sp: 10, cp: 1 };

  // Copper for a group of four coin inputs, or null when all four are empty.
  function coinsCp(inputs) {
    var total = 0, any = false;
    inputs.forEach(function (el) {
      var n = num(el);
      if (n === null) return;
      any = true;
      total += n * (FACTORS[el.name.slice(-2)] || 0);
    });
    return any ? total : null;
  }

  function median(list) {
    var s = list.slice().sort(function (a, b) { return a - b; });
    var m = Math.floor(s.length / 2);
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }

  // Positions whose amount is at least 5 times the median of the other non-zero amounts.
  function oddIn(amounts) {
    var out = [];
    amounts.forEach(function (a, i) {
      if (!(a > 0)) return;
      var others = amounts.filter(function (b, j) { return j !== i && b > 0; });
      if (others.length >= 2 && a >= 5 * median(others)) out.push(i);
    });
    return out;
  }

  // Copper and item count of the shared-parcel shares typed in one row.
  function splitTotals(row) {
    var out = { cp: 0, items: 0 };
    row.querySelectorAll("[data-split-input]").forEach(function (el) {
      var n = num(el);
      if (!(n > 0)) return;
      if (el.dataset.key === "coins") out.cp += n * FACTORS[el.name.slice(-2)];
      else out.items += 1;
    });
    return out;
  }

  // Match ledger.coins.display_parts: keep gold up to 10,000 gp.
  function coinParts(cp) {
    var parts = {};
    Object.keys(FACTORS).forEach(function (unit) {
      var n = unit === "pp" && cp < 1000000 ? 0 : Math.floor(cp / FACTORS[unit]);
      parts[unit] = n;
      cp -= n * FACTORS[unit];
    });
    return parts;
  }

  function coinText(cp) {
    var parts = coinParts(cp);
    return Object.keys(parts).filter(function (unit) {
      return parts[unit];
    }).map(function (unit) {
      return parts[unit].toLocaleString("en-US") + " " + unit;
    }).join(" ") || "0 cp";
  }

  window.wmWrapupCoins = { read: coinsCp, parts: coinParts, text: coinText };

  // Short text for a closed fold: "no extras" or "+2 gp, 1 item".
  function extrasText(row) {
    var parts = [];
    var coins = [];
    ["pp", "gp", "sp", "cp"].forEach(function (unit) {
      var n = num(row.querySelector('[name$="-coins_' + unit + '"]'));
      if (n > 0) coins.push(n + " " + unit);
    });
    if (coins.length) parts.push("+" + coins.join(" "));
    var xp = num(row.querySelector('[name$="-xp"]'));
    if (xp > 0) parts.push("+" + xp + " XP");
    var pts = num(row.querySelector('[name$="-points"]'));
    if (pts > 0) parts.push("+" + plural(pts, "point"));
    var split = splitTotals(row);
    if (split.cp) parts.push("+" + coinText(split.cp));
    var items = split.items + Array.prototype.filter.call(
      row.querySelectorAll('[name$="-item"]'),
      function (el) { return el.value !== ""; }
    ).length;
    if (items) parts.push(plural(items, "item"));
    return parts.length ? parts.join(", ") : "no extras";
  }

  function update() {
    var xpAll = num(form.querySelector('[name="xp_all"]'));
    var coinsAll = coinsCp(form.querySelectorAll('[name^="coins_all_"]'));
    var recs = [];
    var pointsAll = num(form.querySelector('[name="points_all"]'));
    var xp = [], points = [], loot = 0, played = 0;
    form.querySelectorAll("[data-wrapup-row]").forEach(function (row) {
      var box = row.querySelector('[name$="-played"]');
      var extras = row.querySelector("[data-wrapup-extras]");
      if (extras) extras.textContent = extrasText(row);
      var chip = document.querySelector('[data-who-chip="' + row.dataset.wrapupRow + '"]');
      var on = !!(box && box.checked);
      if (chip) chip.hidden = !on;
      if (!on) return;
      played += 1;
      var amount = num(row.querySelector('[name$="-xp"]'));
      if (amount === null) amount = xpAll;
      if (amount > 0) xp.push(amount);
      var rowXp = amount;
      var pointsField = row.querySelector('[name$="-points"]');
      if (pointsField) {
        amount = num(pointsField);
        if (amount === null) amount = pointsAll;
        if (amount > 0) points.push(amount);
      }
      var rowCoins = coinsCp(row.querySelectorAll('[name*="-coins_"]'));
      if (rowCoins === null) rowCoins = coinsAll;
      var split = splitTotals(row);
      if (split.cp) rowCoins = (rowCoins || 0) + split.cp;
      var coins = rowCoins > 0;
      var need = parseInt(row.dataset.wrapupTwoLevels, 10);
      recs.push({
        name: row.dataset.wrapupName || "",
        xp: rowXp === null ? 0 : rowXp,
        coins: rowCoins === null ? 0 : rowCoins,
        need: isNaN(need) ? null : need,
      });
      var items = Array.prototype.some.call(
        row.querySelectorAll('[name$="-item"]'),
        function (el) { return el.value !== ""; }
      );
      if (coins || items || split.items) loot += 1;
    });
    var places = form.querySelectorAll('[name="locations"]:checked').length;
    var count = document.querySelector("[data-who-count]");
    if (count) count.textContent = played;
    var tiles = form.querySelectorAll('[name="visited_tiles"]:checked').length;
    var other = form.querySelector('[name="other_tiles"]');
    if (other) {
      tiles += other.value.split(";").filter(function (p) { return p.trim() !== ""; }).length;
    }
    box.textContent = sentence(xp, points, loot, places, tiles);
    var oddBox = document.querySelector("[data-wrapup-odd]");
    if (oddBox) {
      var notes = [];
      oddIn(recs.map(function (r) { return r.xp; })).forEach(function (i) {
        notes.push(recs[i].name + " gets much more XP than the others.");
      });
      oddIn(recs.map(function (r) { return r.coins; })).forEach(function (i) {
        notes.push(recs[i].name + " gets many more coins than the others.");
      });
      recs.forEach(function (r) {
        if (r.need !== null && r.xp >= r.need) {
          notes.push("This XP raises " + r.name + " by 2 or more levels.");
        }
      });
      var list = oddBox.querySelector("ul");
      list.textContent = "";
      notes.forEach(function (text) {
        var li = document.createElement("li");
        li.textContent = text;
        list.appendChild(li);
      });
      oddBox.hidden = !notes.length;
    }
  }

  function addItem(button) {
    var row = button.closest("[data-wrapup-row]");
    var total = row.querySelector('[name$="-TOTAL_FORMS"]');
    var max = row.querySelector('[name$="-MAX_NUM_FORMS"]');
    var tpl = row.querySelector("[data-wrapup-item-template]");
    var list = row.querySelector(".wm-form-row");
    if (!tpl || !list || !total) return;
    var n = parseInt(total.value, 10);
    var holder = document.createElement("div");
    holder.innerHTML = tpl.innerHTML.split("__prefix__").join(String(n));
    var added = holder.querySelector(".wm-form-row");
    list.parentNode.appendChild(added);
    total.value = n + 1;
    if (max && n + 1 >= parseInt(max.value, 10)) button.hidden = true;
    if (typeof htmx !== "undefined") htmx.process(added);
    added.dispatchEvent(new CustomEvent("htmx:afterSwap", { bubbles: true, detail: { target: added } }));
    var search = added.querySelector('input[type="search"]');
    if (search) search.focus();
    update();
  }

  form.querySelectorAll("[data-wrapup-add-item]").forEach(function (button) {
    var row = button.closest("[data-wrapup-row]");
    var total = row.querySelector('[name$="-TOTAL_FORMS"]');
    var max = row.querySelector('[name$="-MAX_NUM_FORMS"]');
    button.hidden = !!(total && max && parseInt(total.value, 10) >= parseInt(max.value, 10));
    button.addEventListener("click", function () { addItem(button); });
  });

  form.addEventListener("input", update);
  form.addEventListener("change", update);
  update();
})();
