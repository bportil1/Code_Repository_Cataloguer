// One local asset loader for all Code Analyzer graph consumers.
(() => {
  let sharedModulePromise = null;
  let sharedStylesheet = null;
  function loadSharedGraph() {
    if (!sharedModulePromise) {
      // Both URLs are fixed, same-origin offline package assets. No remote fallback.
      const css = new Promise((resolve, reject) => {
        const link = document.createElement("link");
        sharedStylesheet = link;
        link.rel = "stylesheet";
        link.href = "/pah-shared/interactive_graph_view.css";
        link.onload = resolve;
        link.onerror = () => { link.remove(); reject(new Error("Shared graph stylesheet unavailable")); };
        document.head.appendChild(link);
      });
      sharedModulePromise = css.then(() => import("/pah-shared/interactive_graph_view.mjs")).then(api => {
        if (typeof api.mountInteractiveGraphWorkbench !== "function") throw new Error("Installed PAH_Shared lacks the graph workbench");
        return api;
      }).catch(error => { sharedStylesheet?.remove(); sharedStylesheet = null; sharedModulePromise = null; throw error; });
    }
    return sharedModulePromise;
  }

  window.CodeAnalyzerSharedGraph = Object.freeze({load: loadSharedGraph});
})();
