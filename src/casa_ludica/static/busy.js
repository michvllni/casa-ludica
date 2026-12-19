// Shows that something is on its way: a button or link with data-busy says so and can't be used
// twice. Coming back with the browser's back button shows it as it was.
const busy = (element) => {
  element.dataset.idle ??= element.textContent;
  element.textContent = element.dataset.busy;
  element.classList.add("busy");
  element.setAttribute("aria-busy", "true");
  if (element.tagName === "BUTTON") element.disabled = true;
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
  for (const element of document.querySelectorAll("[data-busy].busy")) {
    element.textContent = element.dataset.idle;
    element.classList.remove("busy");
    element.removeAttribute("aria-busy");
    element.disabled = false;
  }
});
