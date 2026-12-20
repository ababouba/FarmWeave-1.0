// Load the ES-module application only from the local HTTP server.
// Opening index.html through file:// cannot reach the Python API and is not supported.
(() => {
  const protocol = window.location.protocol;
  if (protocol === "file:") {
    document.documentElement.classList.add("opened-from-file");
    const showNotice = () => {
      const notice = document.getElementById("launchHelp");
      if (notice) notice.hidden = false;
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", showNotice, { once: true });
    } else {
      showNotice();
    }
    return;
  }

  if (protocol !== "http:" && protocol !== "https:") {
    document.documentElement.classList.add("opened-from-unsupported-protocol");
    return;
  }

  const appScript = document.createElement("script");
  appScript.type = "module";
  appScript.src = "js/main.js";
  appScript.onerror = () => {
    const loading = document.getElementById("loadingState");
    const root = document.getElementById("pageRoot");
    if (loading) loading.hidden = true;
    if (root) {
      root.hidden = false;
      root.textContent = "FarmWeave could not load its browser application files. Refresh the page or re-extract the project folder.";
    }
  };
  document.head.appendChild(appScript);
})();
