// Keeps the lobby up to date: the server says when something changed, then the changed part is
// fetched again. Without this script the page still works, it just needs reloading.
const live = document.querySelector("[data-live]");
// A message in the address was shown once; reloading shouldn't show it again
if (location.search) history.replaceState(null, "", location.pathname + location.hash);
const status = document.querySelector("[data-status]");
let version = live.dataset.version;
let latest = 0; // number of the newest refresh; older answers are dropped
let retry;

// A button is known by its form's address and its own name and value
function keyOf(element) {
  const form = element?.closest?.("form");
  return form && live.contains(element)
    ? `${form.getAttribute("action")}|${element.name}|${element.value}`
    : null;
}

// A hidden page tries again when it comes back into view
function retryLater() {
  if (document.visibilityState === "visible") retry = setTimeout(refresh, 3000);
}

async function refresh() {
  const number = ++latest;
  clearTimeout(retry);
  let response;
  try {
    response = await fetch(live.dataset.part, { cache: "no-store" });
  } catch {
    retryLater();
    return;
  }
  if (number !== latest) return;
  if (response.status === 404) {
    location.reload(); // the lobby ended: show the full page that says so
    return;
  }
  if (!response.ok) {
    retryLater();
    return;
  }
  const html = await response.text();
  if (number !== latest) return;
  const focused = keyOf(document.activeElement);
  const old = live.querySelector("[data-summary]");
  const before = old?.textContent;
  live.innerHTML = html;
  const summary = live.querySelector("[data-summary]");
  // Becoming the host, or the vote starting or ending, changes controls outside this part;
  // reload unless someone is typing
  const moved =
    summary?.dataset.host !== old?.dataset.host || summary?.dataset.state !== old?.dataset.state;
  // An open menu (D125) would vanish under the reader's finger: reload once it closes
  const menu = document.querySelector("details.menu");
  if (moved && menu?.open) {
    if (!menu.dataset.reload) {
      menu.dataset.reload = "1";
      menu.addEventListener("toggle", () => location.reload(), { once: true });
    }
  } else if (moved && !document.activeElement?.matches("input, textarea, select")) {
    location.reload();
    return;
  }
  if (focused) {
    for (const button of live.querySelectorAll("button")) {
      if (keyOf(button) === focused) {
        button.focus();
        break;
      }
    }
  }
  const after = summary?.textContent;
  if (after && after !== before) status.textContent = after;
}

function listen() {
  const events = new EventSource(live.dataset.events);
  events.addEventListener("version", (event) => {
    if (event.data !== version) {
      version = event.data;
      refresh();
    }
  });
  events.addEventListener("gone", () => {
    events.close();
    location.reload();
  });
  // The browser retries by itself, but gives up after some errors (a proxy restarting, say)
  events.addEventListener("error", () => {
    if (events.readyState === EventSource.CLOSED) setTimeout(listen, 5000);
  });
}

listen();
// A phone that was locked may have missed changes while the connection was down
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") refresh();
});
// Asks before actions that affect everyone
document.addEventListener("submit", (event) => {
  const question = event.target.dataset.confirm;
  if (question && !confirm(question)) event.preventDefault();
});
