/* Side menu search (U??).
 * Filters the links already rendered in #site-menu so the person can type
 * to find a page. Reads the DOM only - no server request, so permissions
 * stay exactly as the server rendered them.
 */
document.addEventListener("DOMContentLoaded", function () {
  "use strict";

  const menu = document.getElementById("site-menu");
  const input = document.getElementById("site-menu-search");
  const status = document.getElementById("site-menu-search-status");
  const emptyNote = document.querySelector(".wm-menu-empty");
  const body = document.getElementById("site-menu-results");
  if (!menu || !input || !status || !emptyNote || !body) return;

  // One entry per searchable section. The key section and Log out stay out.
  let groups = [];
  let linkIndex = 0;
  let highlighted = null; // { el } the currently highlighted link element

  function rebuild() {
    groups = Array.from(body.querySelectorAll(".wm-menu-group:not(.wm-menu-group-key)")).map(
      group => {
        const headingEl = group.querySelector(".wm-menu-heading");
        const headingText = (headingEl ? headingEl.textContent : "").trim().toLowerCase();
        const links = Array.from(group.querySelectorAll("a.wm-menu-link")).map(link => {
          if (!link.id) link.id = `site-menu-link-${linkIndex++}`;
          return {
            el: link,
            id: link.id,
            text: linkText(link),
          };
        });
        return { el: group, headingText, links };
      }
    );
  }

  // Link text without the GM/Admin mark span or icons, so those never match.
  function linkText(link) {
    const clone = link.cloneNode(true);
    for (const mark of clone.querySelectorAll(".wm-nav-mark, svg")) mark.remove();
    return clone.textContent.replace(/\s+/g, " ").trim().toLowerCase();
  }

  function setHighlight(link) {
    if (highlighted) highlighted.el.classList.remove("wm-menu-link-highlight");
    highlighted = link ? { el: link } : null;
    input.setAttribute("aria-activedescendant", link ? link.id : "");
    if (link) link.classList.add("wm-menu-link-highlight");
  }

  function visibleLinks() {
    const out = [];
    groups.forEach(group => {
      if (group.el.hidden) return;
      group.links.forEach(link => {
        if (!link.el.hidden) out.push(link.el);
      });
    });
    return out;
  }

  function filter() {
    const q = input.value.trim().toLowerCase();

    if (q === "") {
      groups.forEach(group => {
        group.el.hidden = false;
        group.links.forEach(link => {
          link.el.hidden = false;
        });
      });
      setHighlight(null);
      status.textContent = "";
      emptyNote.hidden = true;
      return;
    }

    let visibleCount = 0;
    let firstVisible = null;
    groups.forEach(group => {
      const headingMatches = group.headingText.includes(q);
      let anyVisible = false;
      group.links.forEach(link => {
        const show = headingMatches || link.text.includes(q);
        link.el.hidden = !show;
        if (show) {
          anyVisible = true;
          visibleCount += 1;
          if (!firstVisible) firstVisible = link.el;
        }
      });
      group.el.hidden = !anyVisible;
    });

    setHighlight(firstVisible);

    if (visibleCount === 0) {
      status.textContent = "No pages match";
      emptyNote.hidden = false;
    } else {
      status.textContent = `${visibleCount} pages match`;
      emptyNote.hidden = true;
    }
  }

  input.addEventListener("input", filter);

  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter") {
      if (highlighted) {
        e.preventDefault();
        highlighted.el.click();
      }
      return;
    }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const vis = visibleLinks();
      if (vis.length === 0) return;
      let idx = highlighted ? vis.indexOf(highlighted.el) : -1;
      if (e.key === "ArrowDown") idx = (idx + 1) % vis.length;
      else idx = (idx - 1 + vis.length) % vis.length;
      setHighlight(vis[idx]);
      vis[idx].scrollIntoView({ block: "nearest" });
      return;
    }
    if (e.key === "Escape") {
      if (input.value.trim() !== "") {
        input.value = "";
        filter();
        e.stopPropagation();
      }
      // Empty box: let the event reach Bootstrap so it closes the menu.
    }
  });

  // Reopen with every link showing and an empty box.
  menu.addEventListener("hidden.bs.offcanvas", function () {
    input.value = "";
    filter();
    body.scrollTop = 0;
  });

  menu.addEventListener("shown.bs.offcanvas", function () {
    if (window.matchMedia("(hover: hover) and (pointer: fine)").matches) {
      input.focus();
    }
  });

  rebuild();
  filter();
});
