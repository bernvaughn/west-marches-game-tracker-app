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
    });
  }

  form.addEventListener("change", function (event) {
    if (event.target && event.target.name === "locations") sync();
  });
})();
