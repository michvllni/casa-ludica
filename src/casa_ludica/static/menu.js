// The menu is a details element and works without this script (D125). This closes it the
// way people expect a menu to close: with Escape (focus goes back to the button), or by
// clicking or tapping anywhere else.
const menu = document.querySelector("details.menu");
if (menu) {
  const button = menu.querySelector("summary");
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && menu.open) {
      menu.open = false;
      button.focus();
    }
  });
  document.addEventListener("click", (event) => {
    if (menu.open && !menu.contains(event.target)) menu.open = false;
  });
  // Leaving the menu with Tab closes it, so it doesn't cover the page behind the focus
  menu.addEventListener("focusout", (event) => {
    if (event.relatedTarget && !menu.contains(event.relatedTarget)) menu.open = false;
  });
}
