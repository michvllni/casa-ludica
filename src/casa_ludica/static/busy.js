// Shows that something is on its way: a button or link with data-busy says so and can't be used
// twice. Coming back with the browser's back button shows it as it was.
// If the page stays (sending was stopped, or the network gave up), it works again after a while,
// like the guard against saving twice.
const AGAIN_AFTER = 10000;

const idle = (element) => {
  if (!element.classList.contains("busy")) return;
  element.textContent = element.dataset.idle;
  if (element.dataset.idleLabel) element.setAttribute("aria-label", element.dataset.idleLabel);
  element.classList.remove("busy");
  element.removeAttribute("aria-busy");
  element.disabled = false;
};

const busy = (element) => {
  element.dataset.idle ??= element.textContent;
  element.textContent = element.dataset.busy;
  // A link named by aria-label would still be read out by its old name
  const label = element.getAttribute("aria-label");
  if (label) {
    element.dataset.idleLabel ??= label;
    element.setAttribute("aria-label", element.dataset.busy);
  }
  element.classList.add("busy");
  element.setAttribute("aria-busy", "true");
  if (element.tagName === "BUTTON") element.disabled = true;
  setTimeout(() => idle(element), AGAIN_AFTER);
};

for (const button of document.querySelectorAll("button[data-busy]")) {
  button.form?.addEventListener("submit", (event) => {
    // After every other handler: a check that stops the form leaves the button alone
    setTimeout(() => {
      if (!event.defaultPrevented && (!event.submitter || event.submitter === button)) busy(button);
    });
  });
}

for (const link of document.querySelectorAll("a[data-busy]")) {
  link.addEventListener("click", (event) => {
    if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (link.classList.contains("busy")) event.preventDefault();
    else busy(link);
  });
}

addEventListener("pageshow", () => {
  for (const element of document.querySelectorAll("[data-busy].busy")) idle(element);
});
