// Shows the cover the game will get, once the server has found it; the form doesn't wait for it.
for (const image of document.querySelectorAll("img[data-bgg-cover]")) {
  fetch(image.dataset.bggCover, { credentials: "same-origin" })
    .then((response) => (response.status === 200 ? response.blob() : null))
    .then((picture) => {
      if (!picture) return;
      image.src = URL.createObjectURL(picture);
      image.hidden = false;
    })
    .catch(() => {}); // without it, the form is just as good
}
