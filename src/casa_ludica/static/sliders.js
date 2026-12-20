// Shows the value next to each slider. Saving also works without this script.
const form = document.querySelector("[data-sliders]");
const { noThanks } = form.dataset;
const number = new Intl.NumberFormat(document.documentElement.lang);

function update(rating) {
  const slider = rating.querySelector("input[type=range]");
  const refused = rating.querySelector("input[type=checkbox]")?.checked;
  const value = Number(slider.value);
  // "zero" is the text at 0, "below" left of it, "unit" follows the number, "more" marks an
  // open end, "checked" is read out while the checkbox is ticked ("no thanks" when it is missing)
  const { zero, below, unit = "", more, checked } = rating.dataset;
  const plus = more && slider.value === slider.max ? "+" : "";
  const text = value < 0 ? below : value === 0 ? zero : number.format(value) + plus + unit;
  rating.querySelector(".value").textContent = refused ? "–" : text;
  if (below !== undefined || "unrated" in rating.dataset) {
    rating.toggleAttribute("data-unset", value <= 0);
  }
  slider.setAttribute("aria-valuetext", refused ? (checked ?? noThanks) : text);
}

const ratings = form.querySelectorAll(".rating");
for (const rating of ratings) {
  const checkbox = rating.querySelector("input[type=checkbox]");
  const slider = rating.querySelector("input[type=range]");
  let before;
  slider.addEventListener("pointerdown", () => {
    before = { value: slider.value, refused: checkbox?.checked };
  });
  // The touch turned into scrolling the page: undo what it did to the slider
  slider.addEventListener("pointercancel", () => {
    slider.value = before.value;
    if (checkbox) checkbox.checked = before.refused;
    update(rating);
  });
  slider.addEventListener("input", () => {
    // Moving the slider means the player has an opinion after all
    if (checkbox) checkbox.checked = false;
    update(rating);
  });
  // Keys and clicks that leave the value as it is (Home at 0, a tap on the 0 end) also count
  const choose = () => {
    if (checkbox?.checked) {
      checkbox.checked = false;
      update(rating);
    }
  };
  const keys = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "PageUp", "PageDown"];
  slider.addEventListener("keydown", (event) => keys.includes(event.key) && choose());
  slider.addEventListener("pointerup", choose);
  checkbox?.addEventListener("change", () => update(rating));
}
// Also runs when the browser restores the page with earlier input
addEventListener("pageshow", () => ratings.forEach(update));

// Switching the language reloads the page, so ask before unsaved changes are lost
// A page that comes back with an error still shows unsaved input
let changed = "changed" in form.dataset;
form.addEventListener("input", () => { changed = true; });
document.querySelector(".languages").addEventListener("submit", (event) => {
  if (changed && !confirm(form.dataset.unsaved)) event.preventDefault();
});

// The server refuses uploads above 25 MB; say so before anything is sent
const photo = form.querySelector("input[type=file]");
photo?.addEventListener("change", () => {
  const tooLarge = photo.files[0]?.size > 24 * 1024 * 1024;
  photo.setCustomValidity(tooLarge ? photo.dataset.tooLarge : "");
  photo.reportValidity();
});
