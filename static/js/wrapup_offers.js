// Show the placed-parcel offers of the locations that are ticked.
(function () {
  "use strict";
  var box = document.querySelector("[data-wrapup-offers]");
  if (!box) return;
  var form = box.closest("form");

  function sync() {
    var ticked = {};
    Array.prototype.forEach.call(form.querySelectorAll('input[name="locations"]'), function (el) {
      if (el.checked) ticked[el.value] = true;
    });
    Array.prototype.forEach.call(box.querySelectorAll("[data-offer-location]"), function (row) {
      row.hidden = !ticked[row.dataset.offerLocation];
      var link = row.querySelector("a");
      if (!link || row.hidden) return;
      // Per-character parcels reload the form. Keep changes made since the page loaded.
      var url = new URL(link.href);
      url.searchParams.delete("location");
      Object.keys(ticked).forEach(function (id) {
        url.searchParams.append("location", id);
      });
      url.searchParams.set("credit_kind", form.elements.credit_kind.value);
      link.href = url.href;
    });
  }

  form.addEventListener("change", function (event) {
    if (event.target.name === "locations" || event.target.name === "credit_kind") sync();
  });
})();
