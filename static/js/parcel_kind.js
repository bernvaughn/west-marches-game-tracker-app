const parcelCoins = document.getElementById("parcel-coins");
const quantities = document.getElementById("parcel-quantities");

function updateParcelKind() {
  const kind = document.querySelector('input[name="kind"]:checked').value;
  parcelCoins.querySelector("legend").textContent = parcelCoins.dataset[kind];
  quantities.hidden = kind !== "shared";
}

document.querySelectorAll('input[name="kind"]').forEach((radio) => {
  radio.addEventListener("change", updateParcelKind);
});
