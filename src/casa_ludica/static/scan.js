// Sends the barcode photo as soon as it is taken, so one tap on the button is enough.
for (const form of document.querySelectorAll("form[data-scan]")) {
  const photo = form.querySelector("input[type=file]");
  const status = form.querySelector("[role=status]");
  form.querySelector("[data-without-script]").hidden = true;
  // A problem with the last photo is read out first
  form.querySelector("[data-scan-problem]")?.focus();
  // Coming back with the browser's back button shows the page as it was left
  addEventListener("pageshow", () => {
    status.textContent = status.dataset.hint;
    photo.value = "";
  });
  photo.addEventListener("change", () => {
    if (!photo.files.length) return;
    const tooLarge = photo.files[0].size > 24 * 1024 * 1024;
    photo.setCustomValidity(tooLarge ? photo.dataset.tooLarge : "");
    if (tooLarge) {
      status.textContent = photo.dataset.tooLarge;
      return;
    }
    status.textContent = form.dataset.reading;
    form.requestSubmit();
  });
}
