// Sends the barcode photo as soon as it is taken, so one tap on the button is enough.
for (const form of document.querySelectorAll("form[data-scan]")) {
  const photo = form.querySelector("input[type=file]");
  const status = form.querySelector("[role=status]");
  form.querySelector("[data-without-script]").hidden = true;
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
