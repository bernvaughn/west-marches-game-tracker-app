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
    update();
  }
});
// Portrait picker: the preview and the tiles follow the colour and silhouette picks.
document.addEventListener("DOMContentLoaded", () => {
  const picker = document.querySelector("[data-portrait-picker]");
  if (!picker) {
    return;
  }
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
  picker.addEventListener("change", (event) => {
    if (event.target.name === "portrait") {
      syncPortrait();
      syncColor();
    } else if (event.target.name === "portrait_color") {
      syncColor();
    }
  });
  syncPortrait();
  syncColor();
});

// XP note: "Level N starts at X XP." follows the Level field on the new-character form.
document.addEventListener("DOMContentLoaded", () => {
  const xpInput = document.querySelector("[data-level-xp]");
  if (!xpInput) {
    return;
  }
  const levelInput = document.getElementById(xpInput.dataset.levelInput);
  const note = document.getElementById(`${xpInput.id}_helptext`);
  if (!levelInput || !note) {
    return;
  }
  const table = JSON.parse(xpInput.dataset.levelXp);
  note.setAttribute("aria-live", "polite");
  const syncNote = () => {
    const level = levelInput.value.trim();
    const xp = /^\d+$/.test(level) ? table[String(Number(level))] : undefined;
    note.textContent = xp === undefined
      ? "Leave blank to start at the level's base XP."
      : `Level ${Number(level)} starts at ${xp.toLocaleString("en-US")} XP.`;
  };
  levelInput.addEventListener("input", syncNote);
  levelInput.addEventListener("change", syncNote);
});
