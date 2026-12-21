(() => {
    "use strict";
    if (window.yemnakPortalMotion || !window.matchMedia) return;
    const root = document.querySelector(".admin-content, .pv-main");
    if (!root) return;
    window.yemnakPortalMotion = true;

    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");
    const visualSelector = [
        ".admin-page-heading", ".admin-stat-card", ".admin-panel",
        ".approval-overview-card", ".ar-header", ".ar-card:not(form)",
        ".pv-header", ".pv-card:not(form)"
    ].join(", ");
    const countSelector = [
        ".admin-stats-grid .admin-stat-card > strong",
        ".admin-stats-grid .admin-stat-card > div:not(.admin-stat-icon) > h3",
        ".admin-stats-grid .admin-stat-card > div:not(.admin-stat-icon) > strong",
        ".ar-stats .ar-card > strong", ".pv-stats .pv-stat-value"
    ].join(", ");
    const glowSelector = [
        ".admin-page-heading", ".ar-header", ".admin-stat-card",
        ".admin-system-card", ".ar-stats .ar-card", ".pv-header", ".pv-stat"
    ].join(", ");
    const played = new WeakSet();
    const active = new Set();
    const counters = new Map();

    const bar = document.createElement("div");
    bar.className = "portal-scroll-progress";
    bar.setAttribute("aria-hidden", "true");
    document.body.appendChild(bar);

    let scrollFrame = 0;
    function updateScroll() {
        scrollFrame = 0;
        const page = document.scrollingElement || document.documentElement;
        const max = page.scrollHeight - page.clientHeight;
        const ratio = max > 0 ? Math.max(0, Math.min(1, page.scrollTop / max)) : 0;
        bar.style.transform = "scaleX(" + ratio + ")";
    }
    function scheduleScroll() {
        if (!scrollFrame && !motion.matches) scrollFrame = requestAnimationFrame(updateScroll);
    }
    window.addEventListener("scroll", scheduleScroll, { passive: true });
    window.addEventListener("resize", scheduleScroll, { passive: true });
    window.addEventListener("load", scheduleScroll);
    if ("ResizeObserver" in window) {
        const resizeObserver = new ResizeObserver(scheduleScroll);
        resizeObserver.observe(root);
        resizeObserver.observe(document.body);
    }

    let pointerFrame = 0;
    let pointer = null;
    root.addEventListener("pointermove", (event) => {
        if (motion.matches || !finePointer.matches || event.pointerType !== "mouse") return;
        const node = event.target.closest(glowSelector);
        if (!node || !root.contains(node)) return;
        pointer = { node, x: event.clientX, y: event.clientY };
        if (pointerFrame) return;
        pointerFrame = requestAnimationFrame(() => {
            pointerFrame = 0;
            if (!pointer || !pointer.node.isConnected || motion.matches) return;
            const rect = pointer.node.getBoundingClientRect();
            pointer.node.style.setProperty("--portal-x", (pointer.x - rect.left) + "px");
            pointer.node.style.setProperty("--portal-y", (pointer.y - rect.top) + "px");
        });
    }, { passive: true });

    function animate(node, frames, options) {
        if (!("animate" in Element.prototype)) return;
        const animation = node.animate(frames, options);
        active.add(animation);
        const settled = () => active.delete(animation);
        animation.finished.then(settled, settled);
    }

    // Only animate plain whole-number KPI values. Money, dates, ratings with
    // icons and formatted percentages remain exactly as rendered by Django.
    function count(node) {
        if (node.childElementCount || node.childNodes.length !== 1) return;
        const original = node.firstChild;
        const raw = original.textContent.trim();
        if (!/^\d{1,6}$/.test(raw) || Number(raw) < 2) return;
        const target = Number(raw);
        const actual = document.createElement("span");
        actual.className = "portal-count-original";
        actual.textContent = original.textContent;
        const display = document.createElement("span");
        display.setAttribute("aria-hidden", "true");
        display.textContent = "0";
        node.replaceChildren(actual, display);
        let start = null;
        let frame = 0;
        function finish() {
            cancelAnimationFrame(frame);
            counters.delete(node);
            if (node.contains(actual) && node.contains(display)) node.replaceChildren(original);
        }
        function step(ts) {
            if (!node.isConnected || motion.matches) { finish(); return; }
            if (start === null) start = ts;
            const p = Math.min((ts - start) / 600, 1);
            display.textContent = String(Math.round(target * (1 - Math.pow(1 - p, 3))));
            if (p < 1) frame = requestAnimationFrame(step);
            else finish();
        }
        counters.set(node, finish);
        frame = requestAnimationFrame(step);
    }
    let observer = null;
    if ("IntersectionObserver" in window) {
        observer = new IntersectionObserver((entries) => {
            if (document.hidden) return;
            let stagger = 0;
            for (const entry of entries) {
                if (!entry.isIntersecting) continue;
                const node = entry.target;
                observer.unobserve(node);
                if (!node.isConnected || motion.matches || played.has(node)) continue;
                played.add(node);
                if (node.matches(countSelector)) { count(node); continue; }
                if (node.contains(document.activeElement)) continue;
                if (node.matches(".pv-progress-bar")) {
                    animate(node, [{ transform: "scaleX(0)", transformOrigin: "right" },
                        { transform: "scaleX(1)", transformOrigin: "right" }],
                        { duration: 650, easing: "cubic-bezier(.22,1,.36,1)" });
                    continue;
                }
                animate(node, [{ opacity: .65, translate: "0 14px" }, { opacity: 1, translate: "0 0" }],
                    { duration: 480, delay: Math.min(stagger++ * 45, 135),
                      easing: "cubic-bezier(.22,1,.36,1)" });
            }
        }, { threshold: 0, rootMargin: "0px 0px -12px 0px" });
    }

    function scan() {
        if (document.hidden) return;
        scheduleScroll();
        if (!observer) return;
        observer.disconnect();
        if (motion.matches) return;
        for (const node of root.querySelectorAll(visualSelector)) {
            const parent = node.parentElement.closest(visualSelector);
            if (!played.has(node) && !(parent && root.contains(parent))) observer.observe(node);
        }
        for (const node of root.querySelectorAll(countSelector + ", .pv-progress-bar")) {
            if (!played.has(node)) observer.observe(node);
        }
    }
    function stop() {
        if (observer) observer.disconnect();
        for (const animation of active) animation.cancel();
        active.clear();
        for (const finish of counters.values()) finish();
        counters.clear();
        cancelAnimationFrame(scrollFrame);
        cancelAnimationFrame(pointerFrame);
        scrollFrame = pointerFrame = 0;
        pointer = null;
    }
    function onMotionChange() {
        if (motion.matches) stop();
        else scan();
    }
    document.addEventListener("ym:updated", scan);
    document.addEventListener("visibilitychange", () => {
        if (document.hidden) stop();
        else scan();
    });
    if (motion.addEventListener) motion.addEventListener("change", onMotionChange);
    else if (motion.addListener) motion.addListener(onMotionChange);
    scan();
})();
