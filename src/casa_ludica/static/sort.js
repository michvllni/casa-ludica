// Changing what to sort by or the order shows the list right away (D108); without this
// script the search button does it. A new field starts in its natural order: titles A-Z,
// everything else (match, levels) descending.
for (const select of document.querySelectorAll("select[data-sort]")) {
  select.addEventListener("change", () => {
    if (select.name === "sort") {
      select.form.elements.order.value = select.value === "title" ? "asc" : "desc";
    }
    select.form.requestSubmit();
  });
}
