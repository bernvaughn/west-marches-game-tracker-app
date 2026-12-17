/* Command Palette (Contract): Client-side only, indexes nav entries.
   Activated with Cmd/Ctrl+K. Searches navigation entries from the side menu
   and, when a search URL is present, club records (characters, items, shops,
   quests and people, plus GM actions for characters) from the accounts:search JSON endpoint.
*/
// Register before Alpine starts: alpine.min.js queues Alpine.start() in a
// microtask that runs right after it executes, before DOMContentLoaded.
// command_palette.js is ordered before alpine.min.js so this listener exists
// when alpine:init fires inside Alpine.start().
document.addEventListener("alpine:init", function () {
  if (!window.Alpine) {
    console.warn("Alpine.js not loaded; command palette disabled");
    return;
  }

  const MIN_QUERY_LENGTH = 2;
  const SEARCH_DEBOUNCE_MS = 200;

  const KIND_LABELS = {
    character: "Characters",
    item: "Items",
    shop: "Shops",
    quest: "Quests",
    person: "People",
    action: "Actions",
  };

  // Collect navigation entries from the side menu
  function collectNavEntries() {
    const entries = [];
    document.querySelectorAll(".wm-menu-link").forEach((link) => {
      const group = link.closest(".wm-menu-group");
      const heading = group ? group.querySelector(".wm-menu-heading") : null;
      entries.push({
        label: link.textContent.trim(),
        url: link.getAttribute("href"),
        group: heading ? heading.textContent.trim() : "",
        active: link.classList.contains("active"),
      });
    });
    return entries;
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  // Template expressions must stay CSP-safe (bare names only), so the row
  // markup is built here from escaped text and exposed as the `listHtml` getter.
  Alpine.data("wmCommandPalette", function () {
    return {
      open: false,
      query: "",
      searchUrl: "",
      entries: [],
      results: [],
      filtered: [],
      selectedIndex: 0,
      timer: null,
      controller: null,

      get listHtml() {
        let html = "";
        this.filtered.forEach((entry, index) => {
          // A kind heading before the first row of each result kind.
          // Headings have no data-index, so arrow/click indexes count rows only.
          const previous = this.filtered[index - 1];
          if (entry.kind && (!previous || previous.kind !== entry.kind)) {
            html +=
              '<div class="wm-command-heading small text-muted px-3 pt-2" role="presentation">' +
              escapeHtml(entry.group) +
              "</div>";
          }
          const selected = index === this.selectedIndex;
          // Results show their detail (rarity, "Closed", …); menu entries show their menu group.
          const groupText = entry.kind ? entry.detail : entry.group;
          const group = groupText
            ? '<span class="wm-command-item-group">' + escapeHtml(groupText) + "</span>"
            : "";
          html +=
            '<div class="wm-command-item' +
            (selected ? " wm-command-item-selected" : "") +
            '" role="option" aria-selected="' + selected +
            '" data-index="' + index + '">' +
            '<span class="wm-command-item-label">' + escapeHtml(entry.label) + "</span>" +
            group + "</div>";
        });
        return html;
      },

      get paletteClass() {
        return this.open ? "wm-command-palette-open" : "";
      },

      get emptyClass() {
        return this.isEmpty ? "wm-command-empty-show" : "";
      },

      get isEmpty() {
        return this.filtered.length === 0 && this.query !== "";
      },

      get emptyText() {
        return "No results for " + this.query;
      },

      init() {
        this.searchUrl = this.$el.dataset.searchUrl || "";
        this.entries = collectNavEntries();
        this.results = [];
        this.filtered = [...this.entries];

        // Keyboard navigation while the palette is open.
        // (Ctrl+K / Cmd+K to open is handled by shortcuts.js.)
        document.addEventListener("keydown", (e) => {
          if (!this.open) return;
          if (e.key === "Escape") {
            this.closePalette();
          } else if (e.key === "ArrowDown") {
            e.preventDefault();
            this.selectNext();
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            this.selectPrev();
          } else if (e.key === "Enter") {
            e.preventDefault();
            this.selectCurrent();
          }
        });

        // Close on click outside
        document.addEventListener("click", (e) => {
          if (this.open && !e.target.closest(".wm-command-palette")) {
            this.closePalette();
          }
        });
      },

      openPalette() {
        this.open = true;
        this.query = "";
        this.results = [];
        this.clearTimer();
        this.filtered = [...this.entries];
        this.selectedIndex = 0;
        this.$nextTick(() => {
          const input = this.$refs.input;
          if (input) {
            input.value = "";
            input.focus();
          }
        });
        document.body.style.overflow = "hidden";
      },

      closePalette() {
        this.open = false;
        this.query = "";
        this.results = [];
        this.clearTimer();
        if (this.$refs.input) this.$refs.input.value = "";
        this.selectedIndex = 0;
        document.body.style.overflow = "";
      },

      onInput(event) {
        this.query = event.target.value;
        this.clearTimer();
        const q = this.query.trim();
        if (this.searchUrl && q.length >= MIN_QUERY_LENGTH) {
          this.timer = setTimeout(() => this.fetchResults(), SEARCH_DEBOUNCE_MS);
        } else {
          this.results = [];
        }
        this.filterEntries();
      },

      clearTimer() {
        if (this.timer) {
          clearTimeout(this.timer);
          this.timer = null;
        }
        if (this.controller) {
          this.controller.abort();
          this.controller = null;
        }
      },

      fetchResults() {
        const q = this.query.trim();
        if (!this.searchUrl || q.length < MIN_QUERY_LENGTH) {
          return;
        }
        const sentQuery = q;
        const url = this.searchUrl + "?q=" + encodeURIComponent(q);
        const controller = new AbortController();
        if (this.controller) {
          this.controller.abort();
        }
        this.controller = controller;
        fetch(url, {
          credentials: "same-origin",
          headers: {Accept: "application/json"},
          signal: controller.signal,
        })
          .then((response) => {
            if (!response.ok) {
              return null;
            }
            return response.json();
          })
          .then((data) => {
            // Ignore aborted or superseded fetches, and responses for a
            // query the user has already changed away from.
            if (!data || this.controller !== controller || this.query.trim() !== sentQuery) {
              return;
            }
            // Character rows, then their GM actions under "Actions", then the rest.
            const characters = [];
            const actions = [];
            const others = [];
            (data.results || []).forEach((r) => {
              const row = {
                label: r.label,
                url: r.url,
                group: KIND_LABELS[r.kind] || "",
                detail: r.detail || "",
                kind: r.kind,
              };
              if (r.kind === "character") {
                characters.push(row);
                (r.actions || []).forEach((a) => {
                  actions.push({
                    label: a.label,
                    url: a.url,
                    group: KIND_LABELS.action,
                    detail: "",
                    kind: "action",
                  });
                });
              } else {
                others.push(row);
              }
            });
            this.results = [...characters, ...actions, ...others];
            this.filterEntries();
          })
          .catch(() => {
            // Keep the menu links and show no error.
          });
      },

      itemIndex(event) {
        const item = event.target.closest(".wm-command-item");
        return item ? Number(item.dataset.index) : -1;
      },

      onListClick(event) {
        const entry = this.filtered[this.itemIndex(event)];
        if (entry) this.goTo(entry);
      },

      onListHover(event) {
        const index = this.itemIndex(event);
        if (index >= 0 && index !== this.selectedIndex) this.selectedIndex = index;
      },

      filterEntries() {
        const q = this.query.toLowerCase().trim();
        const menu = !q
          ? [...this.entries]
          : this.entries.filter(
              (e) =>
                e.label.toLowerCase().includes(q) ||
                e.group.toLowerCase().includes(q)
            );
        this.filtered = [...menu, ...this.results];
        this.selectedIndex = 0;
      },

      selectNext() {
        if (this.selectedIndex < this.filtered.length - 1) {
          this.selectedIndex++;
        }
      },

      selectPrev() {
        if (this.selectedIndex > 0) {
          this.selectedIndex--;
        }
      },

      selectCurrent() {
        const entry = this.filtered[this.selectedIndex];
        if (entry) {
          window.location.href = entry.url;
        }
      },

      goTo(entry) {
        window.location.href = entry.url;
      },
    };
  });
});
