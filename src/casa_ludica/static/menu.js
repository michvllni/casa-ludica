// The menu is a details element and works without this script (D125). This closes it the
// way people expect a menu to close: with Escape (focus goes back to the button), by
// tapping anywhere else, when Tab leaves it, and when Back shows the page again.
const menu = document.querySelector("details.menu");
if (menu) {
  const button = menu.querySelector("summary");
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && menu.open) {
      menu.open = false;
      button.focus();
    }
  });
  // pointerdown, not click: iOS doesn't always send a click for a tap on plain text
  document.addEventListener("pointerdown", (event) => {
    if (menu.open && !menu.contains(event.target)) menu.open = false;
  });
  menu.addEventListener("focusout", (event) => {
    if (!menu.contains(event.relatedTarget)) menu.open = false;
  });
  // Safari and Firefox keep the page, menu open, in the back/forward cache
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) menu.open = false;
  });
}
