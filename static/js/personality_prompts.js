document.addEventListener("DOMContentLoaded", () => {
  const backgroundSelect = document.getElementById("id_background");
  const promptMap = JSON.parse(document.getElementById("personality-prompt-map").textContent);

  function updatePersonalityPrompts() {
    const name = backgroundSelect.value;
    const prompts = Object.hasOwn(promptMap, name) ? promptMap[name] : promptMap[""];
    for (const list of document.querySelectorAll("[data-prompts-for]")) {
      const items = prompts[list.dataset.promptsFor].map((question) => {
        const item = document.createElement("li");
        item.textContent = question;
        return item;
      });
      list.replaceChildren(...items);
    }
  }

  backgroundSelect.addEventListener("change", updatePersonalityPrompts);
  window.addEventListener("pageshow", updatePersonalityPrompts);
});
