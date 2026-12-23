// Reads the answers the guest page put after the "#" (D104), shows them and fills the form.
// The answers reach the server only when the guest saves them.
const box = document.querySelector("[data-welcome]");
const form = box.querySelector("form");
const texts = JSON.parse(document.getElementById("welcome-texts").textContent);

// The guest page writes JSON in UTF-8 as base64url
const decode = (fragment) => {
  try {
    const base64 = fragment.replace(/-/g, "+").replace(/_/g, "/");
    const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
    const data = JSON.parse(new TextDecoder().decode(bytes));
    return data && data.v === 1 ? data : null;
  } catch {
    return null;
  }
};

const show = (data) => {
  const list = box.querySelector("[data-answers]");
  list.replaceChildren();
  const add = (label, value) => {
    const item = document.createElement("li");
    item.textContent = `${label}: ${value}`;
    list.append(item);
  };
  for (const [slug, value] of Object.entries(data.f ?? {})) {
    // Own names only: "constructor" and the like aren't answers
    const name = Object.hasOwn(texts.names.feature, slug) && texts.names.feature[slug];
    if (!name) continue;
    if (value === -1) add(name, texts.no_thanks);
    else if (value === 1) add(name, texts.like);
    else if (value === 2) add(name, texts.must);
  }
  for (const [slug, value] of Object.entries(data.l ?? {})) {
    const name = Object.hasOwn(texts.names.level, slug) && texts.names.level[slug];
    if (!name) continue;
    // What the server saves: 1 to 5 (D106); an older link's -1 ("no thanks") becomes 1 (D115)
    const level = value === -1 ? 1 : value;
    if (Number.isInteger(level) && level >= 1 && level <= 5) add(name, `${level} / 5`);
  }
  // Only what the server keeps: steps of 15 up to the slider's end
  const m = data.m;
  if (Number.isInteger(m) && m >= 15 && m <= texts.max_minutes && m % 15 === 0) {
    add(texts.length, `${data.m}${data.m >= texts.max_minutes ? "+" : ""} ${texts.minutes}`);
  }
  // Date of birth (D124) in the page's language; the server checks it once more
  if (typeof data.b === "string" && /^\d{4}-\d{2}-\d{2}$/.test(data.b)) {
    const [year, month, day] = data.b.split("-").map(Number);
    const born = new Date(Date.UTC(year, month - 1, day));
    // Only a real date the server takes: Date.UTC turns 30 February into 2 March, and years
    // below 100 into 19xx (D109: the page shows only answers that are kept)
    const real =
      born.getUTCFullYear() === year &&
      born.getUTCMonth() === month - 1 &&
      born.getUTCDate() === day;
    if (real && year >= 1900 && born <= Date.now()) {
      const options = { timeZone: "UTC", day: "numeric", month: "long", year: "numeric" };
      add(texts.birth_date, born.toLocaleDateString(document.documentElement.lang, options));
    }
  }
  list.hidden = !list.children.length;
};

const fragment = location.hash.slice(1);
const data = fragment ? decode(fragment) : null;
if (fragment && !data) document.querySelector("[data-broken]").hidden = false;
if (data) {
  for (const field of document.querySelectorAll("input[name=answers]")) {
    field.value = JSON.stringify(data);
  }
  if (!form.elements.name.value && typeof data.n === "string") {
    form.elements.name.value = Array.from(data.n).slice(0, 30).join(""); // letters, not halves
  }
  box.hidden = false;
  document.querySelector("[data-no-answers]").hidden = true;
  // Keep the answers out of the address bar and the history once they are on the page
  history.replaceState(null, "", location.pathname);
}
// Also after the server sent the page back (a name already taken)
try {
  const answers = JSON.parse(form.elements.answers.value);
  if (answers && answers.v === 1) show(answers);
} catch {
  // nothing to show
}
