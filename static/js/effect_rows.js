(function () {
  "use strict";

  function visibleFields(rules, target, key, amount) {
    var fields = { target: true, DELETE: true };
    var t = rules.targets[target];
    if (!t) return fields;
    if (t.keys) {
      fields.key = true;
      if (key === rules.choice) {
        fields.choose_count = fields.choose_from = fields.same_max = true;
      }
    }
    var override = rules.overrides[target + "|" + key];
    var amounts = override ? override.amounts : t.amounts;
    var conditions = override ? override.conditions : t.conditions;
    if (amounts.length === 1) amount = amounts[0];
    else fields.amount = true;
    if (rules.value_amounts.indexOf(amount) >= 0) fields.value = true;
    if (rules.ability_amounts.indexOf(amount) >= 0) fields.ability = true;
    if (t.cap) fields.cap = true;
    if (!(conditions.length === 1 && conditions[0] === "always")) fields.condition = true;
    var ws = rules.with_save;
    if (target === ws.target && key === rules.choice && amount === ws.amount) fields.with_save = true;
    return fields;
  }

  function select(row, name) {
    return row.querySelector('[data-effect-field="' + name + '"] select');
  }

  function update(row, rules) {
    var value = function (name) {
      var el = select(row, name);
      return el ? el.value : "";
    };
    var show = visibleFields(rules, value("target"), value("key"), value("amount"));
    row.querySelectorAll("[data-effect-field]").forEach(function (box) {
      box.hidden = !show[box.dataset.effectField];
    });
  }

  function setFolded(row, folded) {
    var body = row.querySelector("[data-effect-body]");
    var line = row.querySelector("[data-effect-fold]");
    if (!line) return;
    body.hidden = folded;
    line.hidden = !folded;
    row.querySelector("[data-effect-removed]").hidden = true;
  }

  function initRow(row, rules) {
    if (row.dataset.effectReady) return;
    row.dataset.effectReady = "1";
    update(row, rules);
    ["target", "key", "amount"].forEach(function (name) {
      var el = select(row, name);
      if (el) el.addEventListener("change", function () { update(row, rules); });
    });
    var line = row.querySelector("[data-effect-fold]");
    if (!line) return;
    var del = row.querySelector('[data-effect-field="DELETE"] input');
    var removed = row.querySelector("[data-effect-removed]");
    setFolded(row, true);
    row.querySelector("[data-effect-edit]").addEventListener("click", function () {
      setFolded(row, false);
      var target = select(row, "target");
      if (target) target.focus();
    });
    row.querySelector("[data-effect-remove]").addEventListener("click", function () {
      del.checked = true;
      line.hidden = true;
      removed.hidden = false;
      removed.querySelector("button").focus();
    });
    row.querySelector("[data-effect-undo]").addEventListener("click", function () {
      del.checked = false;
      setFolded(row, true);
      row.querySelector("[data-effect-edit]").focus();
    });
  }

  function init(root) {
    (root || document).querySelectorAll("[data-effect-rows]").forEach(function (set) {
      var rules;
      try {
        rules = JSON.parse(set.dataset.effectRules);
      } catch (e) {
        return;
      }
      set.querySelectorAll("[data-effect-row]").forEach(function (row) { initRow(row, rules); });
    });
  }

  document.addEventListener("DOMContentLoaded", function () { init(document); });
  document.addEventListener("htmx:load", function (event) { init(event.target); });
})();
