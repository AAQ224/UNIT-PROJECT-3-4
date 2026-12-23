(() => {
    const selector = "[data-ym-card-image]";
    function prepare(root) {
        root.querySelectorAll(selector).forEach(img => {
            if (!img.complete) img.classList.add("ym-image-pending");
        });
    }
    document.addEventListener("load", event => {
        if (event.target.matches?.(selector)) event.target.classList.remove("ym-image-pending");
    }, true);
    document.addEventListener("error", event => {
        if (event.target.matches?.(selector)) event.target.classList.remove("ym-image-pending");
    }, true);
    document.addEventListener("ym:updated", event => prepare(event.detail.region));
    prepare(document);
})();
