// Improved Initiative picker: live "N characters selected" count and a name search.
(function () {
  var form = document.getElementById("initiative-picker");
  if (!form) return;
  var count = document.getElementById("initiative-count");
  function update() {
    var n = form.querySelectorAll('input[name="characters"]:checked').length;
    count.textContent = n + " character" + (n === 1 ? "" : "s") + " selected";
  }
  form.addEventListener("change", update);

  var wrap = document.getElementById("initiative-search-wrap");
  var search = document.getElementById("initiative-search");
  if (wrap && search) {
    wrap.hidden = false;
    search.addEventListener("input", function () {
      var term = search.value.trim().toLowerCase();
      form.querySelectorAll(".wm-initiative-row").forEach(function (row) {
        row.hidden = term !== "" && row.getAttribute("data-name").indexOf(term) === -1;
      });
    });
    // Keep Enter in the search box from submitting the form.
    search.addEventListener("keydown", function (e) {
      if (e.key === "Enter") e.preventDefault();
    });
  }
})();
