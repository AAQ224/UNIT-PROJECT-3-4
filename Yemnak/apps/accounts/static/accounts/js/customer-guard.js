(() => {
    "use strict";
    const dialog = document.getElementById("ym-customer-required");
    if (!dialog || typeof dialog.showModal !== "function") return;
    let trigger;
    document.addEventListener("click", event => {
        const link = event.target.closest("[data-ym-customer-only]");
        if (!link || event.defaultPrevented || event.button !== 0 ||
            event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        trigger = link;
        if (!dialog.open) dialog.showModal();
    }, true);
    dialog.addEventListener("click", event => {
        if (event.target === dialog || event.target.closest("[data-ym-dialog-close]")) dialog.close();
    });
    dialog.addEventListener("close", () => trigger?.focus());
})();
