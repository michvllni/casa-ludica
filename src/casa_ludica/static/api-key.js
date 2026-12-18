// The API key page: copy buttons for a new key, and a question before rotating the key.
// Without JavaScript the key can still be selected and copied by hand.

const status = document.querySelector(".copy-status");
const actions = document.querySelector(".copy-actions");
if (actions) actions.hidden = false;

function select(element) {
  const range = document.createRange();
  range.selectNodeContents(element);
  const selection = window.getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
}

document.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-copy]");
  if (!button) return;
  const source = document.getElementById(button.dataset.copy);
  try {
    // Needs a secure page (https or this machine); on others the fallback below helps
    await navigator.clipboard.writeText(source.textContent);
    for (const other of document.querySelectorAll("button[data-copy]")) {
      other.textContent = other.dataset.label ?? other.textContent;
    }
    button.dataset.label ??= button.textContent;
    button.textContent = button.dataset.done;
    status.textContent = button.dataset.done;
  } catch {
    source.hidden = false;
    select(source);
    status.textContent = status.dataset.manual;
  }
});

// Rotating ends the old key at once, so ask first
document.addEventListener("submit", (event) => {
  const question = event.target.dataset.confirm;
  if (question && !confirm(question)) event.preventDefault();
});
