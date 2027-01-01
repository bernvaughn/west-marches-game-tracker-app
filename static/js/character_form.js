// A restored or discarded draft fires input and change on the form itself.
function onFormRestore(form, fn) {
  for (const type of ["input", "change"]) {
    form.addEventListener(type, (event) => {
      if (event.target === form) fn();
    });
  }
}

// Show "Current" only for a field that differs from its saved value.
document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("form[data-wm-current-diff]");
  if (!form) return;
  const differs = (el) => {
    if (el.type === "checkbox" || el.type === "radio") return el.checked !== el.defaultChecked;
    if (el.tagName === "SELECT") {
      return Array.from(el.options).some((o) => o.selected !== o.defaultSelected);
    }
    return el.value !== el.defaultValue;
  };
  const update = () => {
    for (const pair of form.querySelectorAll(".wm-field-pair")) {
      const note = pair.querySelector(".wm-field-current");
      if (!note) continue;
      const controls = pair.querySelectorAll("input[name], select[name], textarea[name]");
      note.hidden = !Array.from(controls).some(differs);
    }
  };
  form.addEventListener("input", update);
  form.addEventListener("change", update);
  update();
});

document.addEventListener("DOMContentLoaded", () => {
  for (const field of document.querySelectorAll("textarea[data-wm-count-from]")) {
    const count = document.createElement("p");
    count.className = "form-text mb-0";
    count.setAttribute("aria-live", "polite");
    count.hidden = true;
    field.after(count);
    const update = () => {
      const length = field.value.length;
      count.hidden = length < Number(field.dataset.wmCountFrom);
      if (!count.hidden) {
        count.textContent = `${length.toLocaleString("en-US")} of ${field.maxLength.toLocaleString("en-US")} characters`;
      }
    };
    field.addEventListener("input", update);
    update();
  }
});

// Show each "Other" freetext input and flag only when "Other" is picked in its dropdown.
document.addEventListener("DOMContentLoaded", () => {
  const pairs = [
    ["id_char_class", "id_char_class_freetext"],
    ["id_species", "id_species_freetext"],
    ["id_background", "id_background_freetext"],
    ["id_pronouns", "id_pronouns_freetext"],
  ];
  for (const [selectId, freetextId] of pairs) {
    const select = document.getElementById(selectId);
    const freetext = document.getElementById(freetextId);
    if (!select || !freetext) {
      continue;
    }
    const wrapper = freetext.closest(".wm-field");
    const flag = document.querySelector(`[data-other-for="${selectId}"]`);
    const update = () => {
      const show = select.value === "Other";
      if (wrapper) {
        wrapper.style.display = show ? "" : "none";
      }
      if (flag) {
        flag.style.display = show ? "" : "none";
      }
    };
    select.addEventListener("change", update);
    if (select.form) onFormRestore(select.form, update);
    update();
  }
});
// Portrait picker: the preview and the tiles follow the colour and silhouette picks.
document.addEventListener("DOMContentLoaded", () => {
  const picker = document.querySelector("[data-portrait-picker]");
  if (!picker) {
    return;
  }
  const species = document.getElementById("id_species");
  const speciesFreetext = document.getElementById("id_species_freetext");
  const sets = JSON.parse(document.getElementById("portrait-species-sets").textContent);
  const groups = Array.from(picker.querySelectorAll("[data-portrait-set]"));
  const radios = picker.querySelector("[data-saved-portrait]");
  const current = radios.querySelector("[data-current-portrait]");
  const home = groups.find((group) => group.dataset.portraitSet === radios.dataset.savedSet);
  const saved = current && radios.querySelector(`input[value="${radios.dataset.savedPortrait}"]`);
  const noPortrait = radios.querySelector('input[value=""]');
  const noSet = radios.querySelector("[data-no-portrait-set]");
  const preview = picker.querySelector("[data-portrait-preview]");
  const colorInputs = picker.querySelectorAll('input[name="portrait_color"]');
  const colorKeys = Array.from(colorInputs, (input) => input.value);
  const syncPortrait = () => {
    const checked = picker.querySelector('input[name="portrait"]:checked');
    const tile = checked && checked.closest("label").querySelector(".wm-portrait");
    if (!tile) {
      return;
    }
    const disc = tile.cloneNode(true);
    disc.classList.remove("wm-portrait--md");
    disc.classList.add("wm-portrait--lg");
    preview.replaceChildren(disc);
  };
  const syncColor = () => {
    const checked = picker.querySelector('input[name="portrait_color"]:checked');
    if (!checked) {
      return;
    }
    const discs = picker.querySelectorAll(".wm-portrait-option .wm-portrait, [data-portrait-preview] .wm-portrait");
    for (const disc of discs) {
      for (const key of colorKeys) {
        disc.classList.remove(`wm-portrait--${key}`);
      }
      disc.classList.add(`wm-portrait--${checked.value}`);
    }
  };
  const syncSpecies = () => {
    const name = species.value === "Other" ? speciesFreetext.value : species.value;
    const normalized = name.trim().toLowerCase();
    const activeSet = Object.hasOwn(sets, normalized) ? sets[normalized] : null;
    for (const group of groups) {
      group.hidden = group.dataset.portraitSet !== activeSet;
    }
    if (saved) {
      const tile = saved.closest("label");
      current.hidden = home.dataset.portraitSet === activeSet;
      const grid = (current.hidden ? home : current).querySelector(".wm-portrait-grid");
      if (tile.parentElement !== grid) {
        const next = Array.from(grid.children).find(
          (option) => option.querySelector("input").value > saved.value,
        );
        grid.insertBefore(tile, next ?? null);
      }
    }
    for (const radio of radios.querySelectorAll('input[name="portrait"]')) {
      radio.disabled = Boolean(radio.closest("[hidden]"));
    }
    const checked = radios.querySelector("input:checked");
    if (!checked || checked.disabled) {
      noPortrait.checked = true;
    }
    noSet.hidden = Boolean(activeSet);
    syncPortrait();
    syncColor();
  };
  species.addEventListener("change", syncSpecies);
  speciesFreetext.addEventListener("input", syncSpecies);
  if (species.form) onFormRestore(species.form, syncSpecies);
  picker.addEventListener("change", (event) => {
    if (event.target.name === "portrait") {
      syncPortrait();
      syncColor();
    } else if (event.target.name === "portrait_color") {
      syncColor();
    }
  });
  syncSpecies();
});

// New-character abilities panel: keep what the player typed while a swap was in flight.
(function () {
  const PANEL = "new-abilities";
  let sent = null;
  const snapshot = () => {
    const values = {};
    document.querySelectorAll(`#${PANEL} input[id], #${PANEL} select[id]`).forEach((el) => {
      values[el.id] = el.type === "radio" || el.type === "checkbox" ? el.checked : el.value;
    });
    return values;
  };
  document.addEventListener("htmx:beforeRequest", (event) => {
    if (event.detail.elt && event.detail.elt.id === PANEL) {
      sent = snapshot();
    }
  });
  document.addEventListener("htmx:beforeSwap", (event) => {
    if (!event.detail.target || event.detail.target.id !== PANEL || !sent) {
      return;
    }
    const now = snapshot();
    const edited = {};
    Object.keys(now).forEach((id) => {
      if (id in sent && now[id] !== sent[id] && typeof now[id] === "string") {
        edited[id] = now[id];
      }
    });
    const focusId = document.activeElement && document.activeElement.id;
    sent = null;
    if (!Object.keys(edited).length) {
      return;
    }
    document.addEventListener(
      "htmx:afterSettle",
      () => {
        let last = null;
        Object.keys(edited).forEach((id) => {
          const el = document.getElementById(id);
          if (el) {
            el.value = edited[id];
            last = el;
          }
        });
        const focus = focusId && document.getElementById(focusId);
        if (focus) {
          focus.focus();
        }
        if (last) {
          last.dispatchEvent(new Event("change", { bubbles: true }));
        }
      },
      { once: true },
    );
  });
  // htmx ignores a change while it settles. Send a score typed in that window.
  document.addEventListener("htmx:afterSettle", (event) => {
    if (!event.detail.target || event.detail.target.id !== PANEL) {
      return;
    }
    const typed = Array.from(
      document.querySelectorAll(`#${PANEL} input[type=number], #${PANEL} input[type=text]`),
    ).filter((el) => el.value !== el.defaultValue);
    if (typed.length) {
      typed[typed.length - 1].dispatchEvent(new Event("change", { bubbles: true }));
    }
  });
})();

// About has one saved species. Edit follows the dropdown without changing measurements.
document.addEventListener("DOMContentLoaded", () => {
  const data = document.getElementById("appearance-guides");
  if (!data) return;
  const guides = JSON.parse(data.textContent);
  const species = document.getElementById("id_species");
  const feet = document.getElementById("id_height_feet");
  const inches = document.getElementById("id_height_inches");
  const weight = document.getElementById("id_weight_lb");
  const range = document.getElementById("appearance-range");
  const note = document.getElementById("appearance-note");

  function outside(value, bounds) {
    return bounds && value > 0 && (value < bounds[0] || value > bounds[1]);
  }

  function update() {
    const guide = guides[species?.value ?? ""];
    const height = Number(feet.value) * 12 + Number(inches.value);
    const show = guide && (
      outside(height, guide.height) || outside(Number(weight.value), guide.weight)
    );
    const text = guide?.text ?? "";
    const message = show ? guide.note : "";
    if (range.textContent !== text) range.textContent = text;
    if (note.textContent !== message) note.textContent = message;
  }

  species?.addEventListener("change", update);
  if (species?.form) onFormRestore(species.form, update);
  for (const field of [feet, inches, weight]) {
    field.addEventListener("input", update);
  }
  update();
});

// Size follows the species: none hides it, one shows text, several show a dropdown.
document.addEventListener("DOMContentLoaded", () => {
  const data = document.getElementById("size-options");
  const wrap = document.querySelector("[data-size-field]");
  const species = document.getElementById("id_species");
  const select = document.getElementById("id_size");
  if (!data || !wrap || !species || !select) return;
  const sizes = JSON.parse(data.textContent);
  const choice = wrap.querySelector("[data-size-choice]");
  const one = wrap.querySelector("[data-size-one]");
  const label = wrap.querySelector("[data-size-label]");

  function update() {
    const options = sizes[species.value] ?? [];
    const kept = options.some(([key]) => key === select.value) ? select.value : "";
    select.replaceChildren(new Option("Pick a size", ""));
    if (options.length > 1) {
      for (const [key, text] of options) select.add(new Option(text, key));
      select.value = kept;
    }
    wrap.hidden = options.length === 0;
    one.hidden = options.length !== 1;
    choice.hidden = options.length < 2;
    label.textContent = options.length === 1 ? options[0][1] : "";
  }

  species.addEventListener("change", update);
});
