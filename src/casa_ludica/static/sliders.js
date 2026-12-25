// Shows the value next to each slider. Saving also works without this script.
const form = document.querySelector("[data-sliders]");
const { noThanks } = form.dataset;
const number = new Intl.NumberFormat(document.documentElement.lang);

function update(rating) {
  const slider = rating.querySelector("input[type=range]");
  const refused = rating.querySelector("input[type=checkbox]")?.checked;
  const value = Number(slider.value);
  // "zero" is the text at 0, "unit" follows the number, "more" marks an open end, "checked" is
  // read out while the checkbox is ticked ("no thanks" when it is missing); "unrated" marks a
  // level slider, greyed out at "don't care" (D115)
  const { zero, unit = "", more, checked } = rating.dataset;
  const plus = more && slider.value === slider.max ? "+" : "";
  const text = value === 0 ? zero : number.format(value) + plus + unit;
  rating.querySelector(".value").textContent = refused ? "–" : text;
  if ("unrated" in rating.dataset) rating.toggleAttribute("data-unset", value === 0);
  slider.setAttribute("aria-valuetext", refused ? (checked ?? noThanks) : text);
}

const ratings = form.querySelectorAll(".rating");
for (const rating of ratings) {
  const checkbox = rating.querySelector("input[type=checkbox]");
  const slider = rating.querySelector("input[type=range]");
  let before;
  slider.addEventListener("pointerdown", () => {
    // A second finger keeps the value from before the first one
    before ??= { value: slider.value, refused: checkbox?.checked };
  });
  // The touch turned into scrolling the page: undo what it did to the slider. A frame later,
  // so iOS has let go of the slider first, and only for a touch that started here (D133)
  slider.addEventListener("pointercancel", () => {
    if (!before) return;
    const { value, refused } = before;
    before = undefined;
    requestAnimationFrame(() => {
      slider.value = value;
      if (checkbox) checkbox.checked = refused;
      update(rating);
    });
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
  slider.addEventListener("pointerup", () => {
    before = undefined;
    choose();
  });
  checkbox?.addEventListener("change", () => update(rating));
}
// Also runs when the browser restores the page with earlier input
addEventListener("pageshow", () => ratings.forEach(update));

// iOS Safari can leave the page out of line with the screen after the keyboard or the date
// picker closes, so taps miss their target (WebKit bugs 297779, 300523). Scrolling to where the
// page already is lines it up again; elsewhere it changes nothing (D133)
// Only after a field that brings up the keyboard or a picker, since scrolling stops a flick
const typing = "input:not([type=range],[type=radio],[type=checkbox],[type=file]), select, textarea";
let realign;
form.addEventListener("focusout", (event) => {
  if (!event.target.matches(typing) || event.relatedTarget?.matches?.(typing)) return;
  clearTimeout(realign);
  realign = setTimeout(() => window.scrollTo(window.scrollX, window.scrollY), 300);
});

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
