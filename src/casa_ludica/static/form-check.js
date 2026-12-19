// Says before sending why a form can't be saved: every problem in a list at the top, linked to
// its field, and under the field itself (D101). Without the script the browser's own check
// and the server's answer do the same.
for (const form of document.querySelectorAll("form[data-checked]")) {
  form.noValidate = true;
  const text = (name, values) =>
    form.dataset[name].replace(/\{(\w+)\}/g, (_, key) => values[key] ?? "");

  const labelOf = (field) => {
    const label = field.closest("label") ?? form.querySelector(`label[for="${field.id}"]`);
    const own = [...(label?.childNodes ?? [])].filter((node) => node.nodeType === Node.TEXT_NODE);
    return own.map((node) => node.textContent).join(" ").replace(/\s+/g, " ").trim();
  };

  const problemOf = (field) => {
    const v = field.validity;
    const label = labelOf(field);
    if (v.valueMissing) return text("missing", { label });
    if (v.badInput || v.stepMismatch) return text("whole", { label });
    if (v.rangeUnderflow) return text("tooSmall", { label, min: field.min });
    if (v.rangeOverflow) return text("tooLarge", { label, max: field.max });
    if (v.tooLong) return text("tooLong", { label, max: field.maxLength });
    return field.validationMessage ? `${label}: ${field.validationMessage}` : "";
  };

  const clear = () => {
    form.parentElement.querySelector("[data-problems]")?.remove();
    // The server's messages too: they are about the last attempt
    for (const old of form.querySelectorAll("[data-problem]")) old.remove();
    for (const field of form.querySelectorAll("[aria-invalid]")) {
      field.removeAttribute("aria-invalid");
      field.removeAttribute("aria-describedby");
    }
  };

  // Captured, so it runs before the form's other handlers (the guard against saving twice),
  // and a form with problems reaches none of them, as with the browser's own check
  form.addEventListener("submit", (event) => {
    const problems = [];
    for (const field of form.elements) {
      if (field.willValidate && !field.validity.valid) problems.push([field, problemOf(field)]);
    }
    // At least and at most in the right order
    for (const kind of ["players", "minutes"]) {
      const low = form.elements[`min_${kind}`];
      const high = form.elements[`max_${kind}`];
      if (!low?.validity.valid || !high?.validity.valid || low.value === "" || high.value === "") {
        continue;
      }
      if (Number(low.value) > Number(high.value)) {
        problems.push([high, text("order", { low: labelOf(low), high: labelOf(high) })]);
      }
    }
    if (!problems.length) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    clear();
    const summary = document.createElement("div");
    summary.className = "message error";
    summary.setAttribute("role", "alert");
    summary.tabIndex = -1;
    summary.dataset.problems = "";
    const heading = document.createElement("p");
    heading.textContent = form.dataset.notSaved;
    const list = document.createElement("ul");
    for (const [field, message] of problems) {
      field.id ||= `field-${field.name}`;
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = `#${field.id}`;
      link.textContent = message;
      link.addEventListener("click", (click) => {
        click.preventDefault();
        field.focus();
      });
      item.append(link);
      list.append(item);
      // A field with two problems (a number too large and out of order) shows the first
      if (document.getElementById(`error-${field.name}`)) continue;
      const note = document.createElement("span");
      note.className = "field-error";
      note.id = `error-${field.name}`;
      note.dataset.problem = "";
      // Not part of the label's text, so not of the field's name; read as its description
      note.setAttribute("aria-hidden", "true");
      note.textContent = message;
      field.after(note); // inside its label, so paired fields keep their message below them
      field.setAttribute("aria-invalid", "true");
      field.setAttribute("aria-describedby", note.id);
    }
    summary.append(heading, list);
    form.before(summary);
    summary.focus();
  }, { capture: true });

  // A list from the server is read out and shown first
  const fromServer = form.parentElement.querySelector("[data-problems]");
  if (fromServer) fromServer.focus();
}
