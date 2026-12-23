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
    // 2 must have (D130), 1 like, -1 no thanks; "don't care" is left out (D105)
    const choice = Number(fieldset.querySelector("input:checked")?.value ?? 0);
    if (choice) data.f[fieldset.dataset.slug] = choice;
  }
  for (const fieldset of form.querySelectorAll("fieldset[data-slug]:not(.feature)")) {
    const value = Number(fieldset.querySelector("input[type=range]").value);
    // Only real answers: "don't care" is what a new profile starts with anyway, and saved into
    // a profile the app already has, the link changes nothing the guest didn't answer.
    // 1 to 5 the level wanted (D106, D115)
    if (value) data.l[fieldset.dataset.slug] = value;
  }
  const minutes = Number(form.elements.minutes.value);
  if (minutes) data.m = minutes;
  // Date of birth (D124), as the date field gives it: 2015-12-18
  const born = form.elements.birth_date.value;
  if (born) data.b = born;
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
    const choice = [-1, 1, 2].includes(value) ? String(value) : "0";
    fieldset.querySelector(`input[value="${choice}"]`).checked = true;
  }
  for (const fieldset of form.querySelectorAll("fieldset[data-slug]:not(.feature)")) {
    const value = data.l?.[fieldset.dataset.slug];
    const slider = fieldset.querySelector("input[type=range]");
    // Answers kept from before D115 may hold -1 ("no thanks"): it becomes 1, very little
    const level = value === -1 ? 1 : value;
    slider.value = Number.isInteger(level) && level >= 0 && level <= 5 ? level : 0;
  }
  form.elements.minutes.value = data.m ?? 0;
  form.elements.birth_date.value = typeof data.b === "string" ? data.b : "";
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
    show(answers()); // what the page shows, also when something kept isn't understood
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
    // Storage is refused (private browsing, blocked): the link still works, but this page
    // won't show it again, so don't promise that
    const hint = result.querySelector("[data-hint]");
    hint.textContent = hint.dataset.notKept;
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
