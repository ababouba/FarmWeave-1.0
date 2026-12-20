/** Bind every sidebar navigation group to the same page-navigation callback. */
export function bindSidebarNavigation(sidebar, navigate) {
  if (!sidebar || typeof sidebar.addEventListener !== "function" || typeof navigate !== "function") {
    throw new TypeError("A sidebar element and navigation callback are required.");
  }
  const onClick = (event) => {
    const button = event.target?.closest?.(".nav-item[data-page]");
    if (button && sidebar.contains(button)) navigate(button.dataset.page);
  };
  sidebar.addEventListener("click", onClick);
  return () => sidebar.removeEventListener("click", onClick);
}

/** Keep the visual and accessible current-page state in sync. */
export function updateSidebarNavigation(sidebar, page) {
  if (!sidebar || typeof sidebar.querySelectorAll !== "function") return;
  sidebar.querySelectorAll(".nav-item[data-page]").forEach((item) => {
    const active = item.dataset.page === page;
    item.classList.toggle("is-active", active);
    if (active) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  });
}
