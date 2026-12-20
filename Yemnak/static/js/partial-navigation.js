/* Progressive enhancement for opt-in, same-page Django interactions.
   Django remains authoritative for permissions, CSRF, validation and prices.
   Never retry a POST automatically. Normal links/forms remain the no-JS fallback. */
(() => {
    "use strict";
    if (!window.fetch || !window.DOMParser || !window.history?.pushState) return;

    let busy = false;
    let toastTimer;
    const regionSelector = "[data-ym-region]";

    function notice(text, error = false, reload = false) {
        let box = document.getElementById("ym-navigation-notice");
        if (!box) {
            box = document.createElement("div");
            box.id = "ym-navigation-notice";
            box.className = "ym-navigation-notice";
            box.setAttribute("aria-live", "polite");
            document.body.append(box);
        }
        box.replaceChildren();
        const message = document.createElement("span");
        message.textContent = text;
        box.append(message);
        box.classList.toggle("ym-navigation-error", error);
        if (reload) {
            const link = document.createElement("a");
            link.href = window.location.href;
            link.textContent = "إعادة تحميل الصفحة";
            box.append(link);
        }
        const close = document.createElement("button");
        close.type = "button";
        close.setAttribute("aria-label", "إغلاق التنبيه");
        close.textContent = "×";
        close.addEventListener("click", () => { box.hidden = true; });
        box.append(close);
        box.hidden = false;
        clearTimeout(toastTimer);
        if (!error) toastTimer = setTimeout(() => { box.hidden = true; }, 3500);
    }

    function samePage(url) {
        return url.origin === location.origin && url.pathname === location.pathname;
    }

    function regionByName(root, name) {
        return [...root.querySelectorAll(regionSelector)].find(el => el.dataset.ymRegion === name);
    }

    function anchorByName(region, name) {
        return [...region.querySelectorAll("[data-ym-anchor]")].find(el => el.dataset.ymAnchor === name);
    }

    function focusReplacement(region, previous, href, anchorName) {
        let target = previous?.id ? document.getElementById(previous.id) : null;
        if (!target && href) {
            target = [...region.querySelectorAll("a[href]")].find(a => a.href === href);
        }
        if (!target && anchorName) target = anchorByName(region, anchorName);
        if (!target) target = region;
        if (!region.contains(target) && target !== region) target = region;
        if (!target.matches("a[href], button, input, select, textarea, [tabindex]")) {
            target.setAttribute("tabindex", "-1");
        }
        // A user who focused something outside the region while waiting keeps their focus.
        if (document.activeElement === document.body || region.contains(document.activeElement)) {
            target.focus({preventScroll: true});
        }
    }

    async function update(region, url, {method = "GET", body = null, trigger = null, historyMode = "none", restoreY = null} = {}) {
        if (busy) return;
        busy = true;
        const previous = document.activeElement;
        const anchor = trigger?.closest("[data-ym-anchor]") || region;
        const anchorName = anchor.dataset.ymAnchor;
        const oldY = window.scrollY;
        const linkHref = trigger?.matches("a[href]") ? trigger.href : null;
        const oldLabel = trigger?.matches("button") ? trigger.innerHTML : null;
        region.setAttribute("aria-busy", "true");
        if (oldLabel !== null) {
            trigger.disabled = true;
            trigger.textContent = method === "POST" ? "جاري التنفيذ…" : "جاري التحديث…";
        }
        try {
            const response = await fetch(url, {
                method, body, credentials: "same-origin", cache: "no-store",
                headers: {"Accept": "text/html", "X-Yemnak-Partial": "1"},
            });
            const finalURL = new URL(response.url || url, location.href);
            if (!samePage(finalURL)) {
                if (finalURL.origin !== location.origin) throw new Error("Unexpected response");
                // Login expiry or a legitimate redirect: follow by GET, never repeat a POST.
                location.assign(finalURL.href);
                return;
            }
            if (!response.ok || !response.headers.get("content-type")?.includes("text/html")) {
                throw new Error("Invalid response");
            }
            const page = new DOMParser().parseFromString(await response.text(), "text/html");
            const incoming = regionByName(page, region.dataset.ymRegion);
            if (!incoming) throw new Error("Missing region");

            // Preserve current scroll if the user moved during the request.
            const moved = Math.abs(window.scrollY - oldY) > 12;
            const before = anchor.getBoundingClientRect().top;
            const currentY = window.scrollY;
            const oldMessages = document.querySelector(".messages");
            const messages = [...page.querySelectorAll(".messages .alert")];
            const nodes = [...incoming.childNodes].map(node => document.importNode(node, true));
            region.replaceChildren(...nodes);
            region.querySelectorAll(".reveal").forEach(el => el.classList.add("is-visible"));
            oldMessages?.remove();
            document.dispatchEvent(new CustomEvent("ym:updated", {detail: {region}}));

            if (historyMode === "push" && url.href !== location.href) {
                history.replaceState({...history.state, ymRegion: region.dataset.ymRegion, ymScroll: currentY}, "", location.href);
                // Retain the original fragment (HTTP requests do not transmit it).
                history.pushState({ymRegion: region.dataset.ymRegion, ymScroll: currentY}, "", url.href);
            }
            focusReplacement(region, previous, linkHref, anchorName);
            const replacement = anchorName ? anchorByName(region, anchorName) : region;
            if (restoreY !== null) {
                window.scrollTo({top: restoreY, behavior: "instant"});
            } else if (moved) {
                window.scrollTo({top: currentY, behavior: "instant"});
            } else if (replacement) {
                // Anchor the current service/category rather than jumping to the page header.
                window.scrollBy({top: replacement.getBoundingClientRect().top - before, behavior: "instant"});
            } else {
                window.scrollTo({top: oldY, behavior: "instant"});
            }

            if (messages.length) {
                notice(messages.map(el => el.textContent.trim()).join(" — "),
                    messages.some(el => el.classList.contains("error") || el.classList.contains("warning")));
            } else if (method === "GET") {
                notice("تم تحديث النتائج.");
            }
        } catch (error) {
            // A POST could have reached the server even if its response was lost.
            // Do not retry or report success; let the user reload to check current state.
            notice(method === "POST"
                ? "تعذر استلام نتيجة العملية. أعد تحميل الصفحة للتحقق قبل المحاولة مرة أخرى."
                : "تعذر تحديث الصفحة. أعد التحميل أو حاول مرة أخرى.", true, true);
        } finally {
            busy = false;
            region.removeAttribute("aria-busy");
            if (oldLabel !== null && trigger.isConnected) {
                trigger.disabled = false;
                trigger.innerHTML = oldLabel;
            }
        }
    }

    document.addEventListener("click", event => {
        if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        const link = event.target.closest("a[href]");
        const region = link?.closest(regionSelector);
        if (!region || !region.hasAttribute("data-ym-get") || link.hasAttribute("download") || (link.target && link.target !== "_self")) return;
        const url = new URL(link.href, location.href);
        if (!samePage(url)) return;
        if (url.href === location.href) { event.preventDefault(); return; }
        if (url.search === location.search) return;
        event.preventDefault();
        update(region, url, {trigger: link, historyMode: "push"});
    });

    document.addEventListener("submit", event => {
        if (event.defaultPrevented) return;
        const form = event.target;
        const region = form.closest(regionSelector);
        if (!region || (form.target && form.target !== "_self")) return;
        const submitter = event.submitter;
        const method = (submitter?.getAttribute("formmethod") || form.method || "get").toUpperCase();
        const url = new URL(submitter?.getAttribute("formaction") || form.action || location.href, location.href);
        if (!samePage(url) || (method === "POST" && !form.hasAttribute("data-ym-post")) ||
            (method === "GET" && !region.hasAttribute("data-ym-get")) || !["GET", "POST"].includes(method)) return;
        if (method === "POST" && form.enctype !== "application/x-www-form-urlencoded") return;
        const data = new FormData(form);
        if (submitter?.name) data.append(submitter.name, submitter.value);
        if (method === "GET") url.search = new URLSearchParams(data).toString();
        event.preventDefault();
        update(region, url, {method, body: method === "POST" ? new URLSearchParams(data) : null,
            trigger: submitter || form, historyMode: method === "GET" ? "push" : "none"});
    });

    window.addEventListener("popstate", event => {
        const name = event.state?.ymRegion;
        if (!name) return;
        const region = regionByName(document, name);
        if (!region || busy) {
            location.reload();
            return;
        }
        update(region, new URL(location.href), {restoreY: event.state.ymScroll ?? null});
    });
})();
