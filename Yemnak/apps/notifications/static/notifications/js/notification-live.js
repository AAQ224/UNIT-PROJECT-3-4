/* Refresh the existing bell in place; keep the original dropdown controls,
   navigation listeners, keyboard behaviour, focus and CSRF forms. */
(() => {
    "use strict";
    if (!window.fetch || !window.DOMParser || !window.AbortController) return;

    const wrappers = {
        public: {
            root: "public-notification",
            toggle: "public-notification-toggle",
            dropdown: "public-notification-dropdown",
            badge: ".public-notification-badge",
            heading: ".public-notification-heading p",
            list: ".public-notification-list",
            toolbar: ".public-notification-toolbar",
        },
        admin: {
            root: "admin-notification-wrapper",
            toggle: "admin-notification-toggle",
            dropdown: "admin-notification-dropdown",
            badge: ".admin-notification-count",
            heading: ".admin-notification-heading small",
            list: ".admin-notification-items",
            toolbar: ".admin-notification-heading > form",
        },
    };
    const variant = document.getElementById(wrappers.admin.root) ? "admin" : "public";
    const selectors = wrappers[variant];
    const root = document.getElementById(selectors.root);
    if (!root?.dataset.notificationUrl) return;

    let timer;
    let controller;
    let signature = "";
    let stopped = false;
    let pending = null;
    const interval = 10000;

    function installBadge(toggle, incoming) {
        const previous = toggle.querySelector(selectors.badge);
        const next = incoming.querySelector(selectors.badge);
        if (previous && next) previous.textContent = next.textContent;
        else if (previous) previous.remove();
        else if (next) toggle.append(document.importNode(next, true));
        toggle.setAttribute("aria-label", incoming.getAttribute("aria-label"));
    }

    function updateContent(current, next) {
        const oldHeading = current.querySelector(selectors.heading);
        const newHeading = next.querySelector(selectors.heading);
        const oldList = current.querySelector(selectors.list);
        const newList = next.querySelector(selectors.list);
        if (!oldHeading || !newHeading || !oldList || !newList) return false;
        // Do not destroy a button while it has keyboard or pointer focus.
        if (current.contains(document.activeElement)) return false;
        const scrollTop = oldList.scrollTop;
        oldHeading.textContent = newHeading.textContent;
        oldList.replaceChildren(...[...newList.childNodes].map(n => document.importNode(n, true)));
        oldList.scrollTop = scrollTop;

        const oldToolbar = current.querySelector(selectors.toolbar);
        const newToolbar = next.querySelector(selectors.toolbar);
        if (oldToolbar && newToolbar) {
            oldToolbar.replaceWith(document.importNode(newToolbar, true));
        } else if (oldToolbar) {
            oldToolbar.remove();
        } else if (newToolbar) {
            const toolbar = document.importNode(newToolbar, true);
            if (variant === "admin") current.querySelector(".admin-notification-heading").append(toolbar);
            else oldList.before(toolbar);
        }
        return true;
    }

    function flushPending() {
        if (!pending) return;
        const current = document.getElementById(selectors.dropdown);
        if (current && updateContent(current, pending.dropdown)) {
            signature = pending.signature;
            pending = null;
        }
    }

    function schedule(delay = interval) {
        clearTimeout(timer);
        if (!stopped && !document.hidden) timer = setTimeout(refresh, delay);
    }

    async function refresh() {
        clearTimeout(timer);
        if (stopped || document.hidden || controller) return;
        flushPending();
        const request = new AbortController();
        controller = request;
        const timeout = setTimeout(() => request.abort(), 8000);
        try {
            const url = new URL(root.dataset.notificationUrl, location.href);
            if (url.origin !== location.origin) return;
            url.searchParams.set("variant", variant);
            if (signature) url.searchParams.set("signature", signature);
            const response = await fetch(url, {
                credentials: "same-origin",
                cache: "no-store",
                redirect: "error",
                headers: {Accept: "application/json"},
                signal: request.signal,
            });
            if ([401, 403].includes(response.status)) {
                stopped = true;
                return;
            }
            if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) return;
            const data = await response.json();
            if (data.variant !== variant || typeof data.signature !== "string" ||
                !Number.isSafeInteger(data.unread_count) || data.unread_count < 0) return;

            if (typeof data.html === "string") {
                const page = new DOMParser().parseFromString(data.html, "text/html");
                const incomingToggle = page.getElementById(selectors.toggle);
                const incomingDropdown = page.getElementById(selectors.dropdown);
                const toggle = document.getElementById(selectors.toggle);
                if (!toggle || !incomingToggle || !incomingDropdown) return;
                installBadge(toggle, incomingToggle);
                pending = {signature: data.signature, dropdown: incomingDropdown};
                flushPending();
            } else if (data.signature === signature) {
                pending = null;
            }
        } catch (_) {
            // The current UI will remain usable; retry only the safe GET.
        } finally {
            clearTimeout(timeout);
            controller = null;
            schedule();
        }
    }

    root.addEventListener("focusout", () => setTimeout(flushPending, 0));
    root.addEventListener("click", event => {
        if (event.target.closest("#" + selectors.toggle)) {
            flushPending();
            if (!controller) schedule(0);
        }
    });
    document.addEventListener("visibilitychange", () => {
        if (document.hidden) {
            clearTimeout(timer);
            controller?.abort();
        } else {
            schedule(0);
        }
    });
    document.addEventListener("ym:updated", () => schedule(0));
    window.addEventListener("focus", () => schedule(0));
    window.addEventListener("pageshow", () => schedule(0));
    window.addEventListener("online", () => schedule(0));
    schedule(0);
})();
