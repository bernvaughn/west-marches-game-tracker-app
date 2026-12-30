// Tap-to-move and steppers on top of the plain share inputs of a shared-parcel split.
(function () {
  "use strict";
  var root = document.querySelector("[data-wrapup-split]");
  if (!root) return;
  var form = root.closest("form");
  var blocks = Array.prototype.slice.call(root.querySelectorAll("[data-split-block]"));
  var okFlag = root.querySelector("[data-split-ok]");
  var selected = null;

  var coins = window.wmWrapupCoins;
  // Use one input per share for steppers and transfers, even for a four-box widget.
  var shareSelector = '[data-split-input]:is([name$="_pp"], :not([data-key="coins"]))';

  function coinBoxes(el) {
    return el.closest(".wm-coin-input").querySelectorAll("[data-split-input]");
  }

  function amount(el) {
    if (el.dataset.key === "coins") return Math.max(coins.read(coinBoxes(el)) || 0, 0);
    var n = parseInt(el.value, 10);
    return isNaN(n) || n < 0 ? 0 : n;
  }

  function rowOf(pk) {
    return form.querySelector('[data-wrapup-row="' + pk + '"]');
  }

  function isOn(pk) {
    var row = rowOf(pk);
    var box = row && row.querySelector('[name$="-played"]');
    return !!(box && box.checked);
  }

  function charName(pk) {
    var row = rowOf(pk);
    return (row && row.dataset.wrapupName) || "";
  }

  function shareInput(parcel, key, pk) {
    return form.querySelector(
      shareSelector + '[data-parcel="' + parcel + '"][data-key="' + key + '"][data-char="' + pk + '"]'
    );
  }

  function pieceText(piece, n) {
    return piece.key === "coins" ? coins.text(n) : n + " " + piece.name;
  }

  function pieces(block) {
    return Array.prototype.map.call(block.querySelectorAll("[data-split-piece]"), function (li) {
      return { key: li.dataset.splitPiece, name: li.dataset.name, total: parseInt(li.dataset.total, 10), li: li };
    });
  }

  // Shares of the characters who still have "Played" ticked.
  function holders(parcel, key) {
    var out = [];
    form.querySelectorAll(shareSelector + '[data-parcel="' + parcel + '"][data-key="' + key + '"]').forEach(function (el) {
      var pk = el.dataset.char;
      if (isOn(pk)) out.push({ pk: pk, el: el, n: amount(el) });
    });
    return out;
  }

  function left(parcel, piece) {
    return piece.total - holders(parcel, piece.key).reduce(function (sum, h) { return sum + h.n; }, 0);
  }

  function makeButton(text, cls) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = cls;
    b.textContent = text;
    return b;
  }

  function render(block) {
    var parcel = block.dataset.splitBlock;
    var list = pieces(block);
    var parts = [];
    var over = [];
    var chips = block.querySelector("[data-split-chips]");
    chips.textContent = "";
    list.forEach(function (piece) {
      var rest = left(parcel, piece);
      var leftEl = piece.li.querySelector("[data-split-left]");
      if (leftEl) {
        leftEl.textContent = rest > 0
          ? (piece.key === "coins" ? coins.text(rest) : rest) + " not assigned"
          : "nothing left";
      }
      if (rest > 0) parts.push(pieceText(piece, rest));
      if (rest < 0) over.push(piece.name);
      var places = [];
      if (rest > 0) places.push({ from: "u", n: rest, label: "Unassigned" });
      holders(parcel, piece.key).forEach(function (h) {
        if (h.n > 0) places.push({ from: h.pk, n: h.n, label: charName(h.pk) });
      });
      places.forEach(function (place) {
        var on = selected && selected.parcel === parcel && selected.key === piece.key && selected.from === place.from;
        var chip = makeButton(pieceText(piece, place.n) + " (" + place.label + ")", "btn btn-sm " + (on ? "btn-primary" : "btn-outline-secondary"));
        var id = parcel + "|" + piece.key + "|" + place.from;
        chip.dataset.chip = id;
        chip.setAttribute("aria-pressed", on ? "true" : "false");
        chip.addEventListener("click", function () {
          selected = on ? null : { parcel: parcel, key: piece.key, from: place.from, n: place.n };
          renderAll();
          var again = root.querySelector('[data-chip="' + id + '"]');
          if (again) again.focus();
        });
        chips.appendChild(chip);
      });
    });
    var line = block.querySelector("[data-split-unassigned]");
    line.textContent = over.length
      ? "Too many given out: " + over.join(", ") + "."
      : "Unassigned: " + (parts.join(", ") || "nothing");
    var active = !!(selected && selected.parcel === parcel);
    block.querySelectorAll("[data-split-target]").forEach(function (button) {
      var pk = button.dataset.splitTarget;
      button.hidden = pk !== "u" && !isOn(pk);
      button.disabled = !active || pk === selected.from;
    });
  }

  function renderAll() {
    blocks.forEach(render);
  }

  function setAmount(el, n) {
    n = Math.max(n, 0);
    if (el.dataset.key === "coins") {
      var parts = coins.parts(n);
      coinBoxes(el).forEach(function (box) { box.value = parts[box.name.slice(-2)]; });
    } else {
      el.value = String(n);
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
  }

  function move(to) {
    var sel = selected;
    if (!sel || sel.from === to) return;
    var n = sel.n;
    if (sel.from !== "u") {
      var src = shareInput(sel.parcel, sel.key, sel.from);
      if (src) setAmount(src, amount(src) - n);
    }
    if (to !== "u") {
      var dst = shareInput(sel.parcel, sel.key, to);
      if (dst) setAmount(dst, amount(dst) + n);
    }
    selected = null;
    renderAll();
    var target = root.querySelector('[data-split-target="' + to + '"]');
    if (target) target.focus();
  }

  function step(el, delta) {
    var block = el.closest("[data-wrapup-row]") && root.querySelector('[data-split-block="' + el.dataset.parcel + '"]');
    var cur = amount(el);
    if (delta > 0) {
      var piece = pieces(block).filter(function (p) { return p.key === el.dataset.key; })[0];
      delta = Math.min(delta, Math.max(left(el.dataset.parcel, piece), 0));
    } else {
      delta = -Math.min(-delta, cur);
    }
    if (delta) setAmount(el, cur + delta);
  }

  function addSteppers() {
    form.querySelectorAll(shareSelector).forEach(function (el) {
      var isCoins = el.dataset.key === "coins";
      var control = isCoins ? el.closest(".wm-coin-input") : el;
      var label = isCoins ? "Coins" : el.labels && el.labels[0] ? el.labels[0].textContent : "";
      var who = charName(el.dataset.char);
      var size = isCoins ? 100 : 1;
      var group = document.createElement("div");
      group.className = isCoins ? "d-flex flex-wrap align-items-center gap-1" : "input-group";
      var minus = makeButton("−", "btn btn-outline-secondary");
      var plus = makeButton("+", "btn btn-outline-secondary");
      minus.setAttribute("aria-label", "Fewer " + label + " for " + who);
      plus.setAttribute("aria-label", "More " + label + " for " + who);
      minus.addEventListener("click", function () { step(el, -size); });
      plus.addEventListener("click", function () { step(el, size); });
      control.parentNode.insertBefore(group, control);
      if (isCoins) {
        control.classList.add("w-100");
        group.append(control, minus, plus);
      } else {
        group.append(minus, control, plus);
      }
    });
  }

  function leftovers() {
    var parts = [];
    blocks.forEach(function (block) {
      pieces(block).forEach(function (piece) {
        var rest = left(block.dataset.splitBlock, piece);
        if (rest > 0) parts.push(pieceText(piece, rest));
      });
    });
    return parts;
  }

  function sentence(parts) {
    var one = parts.length === 1 && parts[0].split(" ")[0] === "1";
    var joined = parts.length <= 2 ? parts.join(" and ") : parts.slice(0, -1).join(", ") + ", and " + parts[parts.length - 1];
    return joined + (one ? " is" : " are") + " not assigned. Save without " + (one ? "it" : "them") + "?";
  }

  function ask(text, onSave) {
    var dialog = document.createElement("dialog");
    dialog.setAttribute("aria-label", "Parcel left over");
    var p = document.createElement("p");
    p.textContent = text;
    var save = makeButton("Save", "btn btn-primary me-2");
    var cancel = makeButton("Cancel", "btn btn-outline-secondary");
    dialog.appendChild(p);
    dialog.appendChild(save);
    dialog.appendChild(cancel);
    save.addEventListener("click", function () { dialog.close(); dialog.remove(); onSave(); });
    cancel.addEventListener("click", function () { dialog.close(); dialog.remove(); });
    document.body.appendChild(dialog);
    if (dialog.showModal) dialog.showModal();
    else dialog.setAttribute("open", "");
    cancel.focus();
  }

  // Ask on the click, before the submit event starts the busy state of the form.
  form.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest('button[type="submit"]');
    if (!button || !form.contains(button)) return;
    if (button.name && button.name.indexOf("split_") === 0) return;
    if (!okFlag || okFlag.value) return;
    var parts = leftovers();
    if (!parts.length) return;
    event.preventDefault();
    ask(sentence(parts), function () {
      okFlag.value = "1";
      form.requestSubmit(button);
    });
  });

  root.querySelectorAll("[data-split-chips], [data-split-targets]").forEach(function (el) { el.hidden = false; });
  root.querySelectorAll("[data-split-target]").forEach(function (button) {
    button.addEventListener("click", function () { move(button.dataset.splitTarget); });
  });
  addSteppers();
  form.addEventListener("input", renderAll);
  form.addEventListener("change", renderAll);
  renderAll();
})();
