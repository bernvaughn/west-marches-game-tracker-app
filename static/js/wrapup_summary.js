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

  function sentence(xp, points, loot, places) {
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

  function update() {
    var xpAll = num(form.querySelector('[name="xp_all"]'));
    var pointsAll = num(form.querySelector('[name="points_all"]'));
    var xp = [], points = [], loot = 0, played = 0;
    form.querySelectorAll("[data-wrapup-row]").forEach(function (row) {
      var box = row.querySelector('[name$="-played"]');
      var chip = document.querySelector('[data-who-chip="' + row.dataset.wrapupRow + '"]');
      var on = !!(box && box.checked);
      if (chip) chip.hidden = !on;
      if (!on) return;
      played += 1;
      var amount = num(row.querySelector('[name$="-xp"]'));
      if (amount === null) amount = xpAll;
      if (amount > 0) xp.push(amount);
      var pointsField = row.querySelector('[name$="-points"]');
      if (pointsField) {
        amount = num(pointsField);
        if (amount === null) amount = pointsAll;
        if (amount > 0) points.push(amount);
      }
      var coins = Array.prototype.some.call(
        row.querySelectorAll('[name*="-coins_"]'),
        function (el) { return num(el) > 0; }
      );
      var items = Array.prototype.some.call(
        row.querySelectorAll('[name$="-item"]'),
        function (el) { return el.value !== ""; }
      );
      if (coins || items) loot += 1;
    });
    var places = form.querySelectorAll('[name="locations"]:checked').length;
    var count = document.querySelector("[data-who-count]");
    if (count) count.textContent = played;
    box.textContent = sentence(xp, points, loot, places);
  }

  form.addEventListener("input", update);
  form.addEventListener("change", update);
})();
