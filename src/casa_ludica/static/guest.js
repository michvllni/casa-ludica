// The guest page (D104): turns the answers into a link to the app's /welcome page. The answers
// go after the "#", which browsers never send, so they reach the app only when opened there.
// They are also kept in this browser, so coming back to the page shows them again.
const form = document.querySelector("[data-guest]");
const result = document.querySelector("[data-result]");
const link = result.querySelector("[data-link]");
const KEPT = "casa-ludica-guest";

const answers = () => {
  const data = { v: 1, n: form.elements.name.value.trim(), f: {}, l: {} };
  for (const fieldset of form.querySelectorAll("fieldset.feature")) {
    const choice = fieldset.querySelector("input:checked")?.value;
    if (choice === "no") data.f[fieldset.dataset.slug] = "no";
    else if (choice === "5") data.f[fieldset.dataset.slug] = 5;
  }
  for (const fieldset of form.querySelectorAll("fieldset[data-slug]:not(.feature)")) {
    const slider = fieldset.querySelector("input[type=range]");
    const box = fieldset.querySelector("input[type=checkbox]");
    const value = Number(slider.value);
    // Only real answers: "don't care" is what a new profile starts with anyway, and saved into
    // a profile the app already has, the link changes nothing the guest didn't answer
    const slug = fieldset.dataset.slug;
    if (!box.checked) data.l[slug] = value;
  }
  const minutes = Number(form.elements.minutes.value);
  if (minutes) data.m = minutes;
  return data;
};

// JSON in UTF-8 as base64url, so names like "Jürgen" survive and the link stays one word
const encode = (data) => {
  let binary = "";
  for (const byte of new TextEncoder().encode(JSON.stringify(data))) {
    binary += String.fromCharCode(byte);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
};

const restore = (data) => {
  form.elements.name.value = typeof data.n === "string" ? data.n : "";
  for (const fieldset of form.querySelectorAll("fieldset.feature")) {
    const value = data.f?.[fieldset.dataset.slug];
    const choice = value === "no" ? "no" : typeof value === "number" && value > 0 ? "5" : "0";
    fieldset.querySelector(`input[value="${choice}"]`).checked = true;
  }
  for (const fieldset of form.querySelectorAll("fieldset[data-slug]:not(.feature)")) {
    const slider = fieldset.querySelector("input[type=range]");
    const box = fieldset.querySelector("input[type=checkbox]");
    const value = data.l?.[fieldset.dataset.slug];
    box.checked = typeof value !== "number";
    slider.value = typeof value === "number" ? value : 0;
  }
  form.elements.minutes.value = data.m ?? 0;
};

const show = (data) => {
  const address = `${form.dataset.app}/welcome#${encode(data)}`;
  link.href = address;
  link.textContent = address;
  result.hidden = false;
};

try {
  const kept = JSON.parse(localStorage.getItem(KEPT));
  if (kept?.v === 1) {
    restore(kept); // sliders.js shows the values when the page is shown
    show(kept);
  }
} catch {
  // nothing kept, or storage is blocked: start empty
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const data = answers();
  try {
    localStorage.setItem(KEPT, JSON.stringify(data));
  } catch {
    // private browsing may refuse; the link still works
  }
  show(data);
  status.textContent = "";
  result.querySelector("h2").focus();
});

const copy = result.querySelector("[data-copy]");
const status = result.querySelector("[data-status]");
copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(link.href);
    status.textContent = copy.dataset.copied;
  } catch {
    // not allowed here: the link is shown and can be copied by hand
  }
});

const share = result.querySelector("[data-share]");
if (navigator.share) {
  share.hidden = false;
  share.addEventListener("click", () =>
    navigator.share({ title: share.dataset.title, url: link.href }).catch(() => {}),
  );
}
