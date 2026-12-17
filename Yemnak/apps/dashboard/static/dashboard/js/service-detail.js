
"use strict";

document.addEventListener("DOMContentLoaded", function () {

    initServiceGallery();
    initAvailabilityCalendar();
    initSectionNavigation();

});


// ======================================
// SERVICE IMAGE GALLERY
// ======================================

function initServiceGallery() {

    const gallery = document.querySelector(
        "[data-service-gallery]"
    );

    const dialog = document.getElementById(
        "service-gallery-dialog"
    );

    if (!gallery || !dialog) {
        return;
    }

    if (typeof dialog.showModal !== "function") {
        return;
    }

    const items = Array.from(
        gallery.querySelectorAll("[data-gallery-item]")
    );

    if (!items.length) {
        return;
    }

    const galleryLinks = Array.from(
        gallery.querySelectorAll("[data-gallery-open]")
    );

    const viewerImage = dialog.querySelector(
        "[data-gallery-viewer-image]"
    );

    const viewerCaption = dialog.querySelector(
        "[data-gallery-caption]"
    );

    const viewerCounter = dialog.querySelector(
        "[data-gallery-counter]"
    );

    const closeButton = dialog.querySelector(
        "[data-gallery-close]"
    );

    const previousButton = dialog.querySelector(
        "[data-gallery-previous]"
    );

    const nextButton = dialog.querySelector(
        "[data-gallery-next]"
    );

    if (
        !viewerImage ||
        !viewerCaption ||
        !viewerCounter ||
        !closeButton ||
        !previousButton ||
        !nextButton
    ) {
        return;
    }

    let currentIndex = 0;
    let previousFocus = null;

    const images = items.map(function (item) {

        return {
            id: item.dataset.imageId,
            url: item.getAttribute("href"),
            alt: item.dataset.imageAlt || "صورة الخدمة",
        };

    });


    // UPDATE IMAGE

    function renderImage() {

        const image = images[currentIndex];

        if (!image) {
            return;
        }

        viewerImage.src = image.url;
        viewerImage.alt = image.alt;
        viewerCaption.textContent = image.alt;

        viewerCounter.textContent =
            `${currentIndex + 1} / ${images.length}`;

        previousButton.disabled = currentIndex === 0;

        nextButton.disabled =
            currentIndex === images.length - 1;

    }


    // OPEN GALLERY

    function openGallery(imageId, trigger) {

        const index = images.findIndex(function (image) {
            return image.id === imageId;
        });

        if (index === -1) {
            return;
        }

        currentIndex = index;
        previousFocus = trigger;

        renderImage();

        if (!dialog.open) {
            dialog.showModal();
        }

        closeButton.focus();

    }


    // NAVIGATION

    function showPrevious() {

        if (currentIndex > 0) {
            currentIndex -= 1;
            renderImage();
        }

    }

    function showNext() {

        if (currentIndex < images.length - 1) {
            currentIndex += 1;
            renderImage();
        }

    }


    // GALLERY LINKS

    galleryLinks.forEach(function (link) {

        link.addEventListener("click", function (event) {

            if (
                event.ctrlKey ||
                event.metaKey ||
                event.shiftKey ||
                event.altKey
            ) {
                return;
            }

            const imageId = link.dataset.imageId;

            const exists = images.some(function (image) {
                return image.id === imageId;
            });

            if (!exists) {
                return;
            }

            event.preventDefault();

            openGallery(imageId, link);

        });

    });


    // CONTROL BUTTONS

    closeButton.addEventListener("click", function () {

        if (dialog.open) {
            dialog.close();
        }

    });

    previousButton.addEventListener(
        "click",
        showPrevious
    );

    nextButton.addEventListener(
        "click",
        showNext
    );


    // KEYBOARD NAVIGATION - RTL

    dialog.addEventListener("keydown", function (event) {

        if (event.key === "ArrowRight") {
            event.preventDefault();
            showPrevious();
        }

        if (event.key === "ArrowLeft") {
            event.preventDefault();
            showNext();
        }

    });


    // BACKDROP CLICK

    dialog.addEventListener("click", function (event) {

        if (event.target !== dialog) {
            return;
        }

        const bounds = dialog.getBoundingClientRect();

        const outside = (
            event.clientX < bounds.left ||
            event.clientX > bounds.right ||
            event.clientY < bounds.top ||
            event.clientY > bounds.bottom
        );

        if (outside && dialog.open) {
            dialog.close();
        }

    });


    // RESTORE FOCUS

    dialog.addEventListener("close", function () {

        viewerImage.removeAttribute("src");

        if (
            previousFocus &&
            previousFocus.isConnected
        ) {
            previousFocus.focus();
        }

        previousFocus = null;

    });

}


// ======================================
// AVAILABILITY CALENDAR
// ======================================

function initAvailabilityCalendar() {

    const section = document.getElementById(
        "service-availability"
    );

    if (!section) {
        return;
    }

    let controller = null;
    let requestSequence = 0;


    // SELECT DAY

    function selectDay(button) {

        const calendar = section.querySelector(
            "[data-availability-calendar]"
        );

        if (!calendar || !button) {
            return;
        }

        calendar.querySelectorAll(
            "[data-calendar-day]"
        ).forEach(function (day) {

            day.classList.remove("selected");
            day.setAttribute("aria-pressed", "false");

        });

        button.classList.add("selected");

        button.setAttribute(
            "aria-pressed",
            "true"
        );

        const dateOutput = calendar.querySelector(
            "[data-selected-date]"
        );

        const statusOutput = calendar.querySelector(
            "[data-selected-status]"
        );

        const pendingOutput = calendar.querySelector(
            "[data-selected-pending]"
        );

        const conflictOutput = calendar.querySelector(
            "[data-selected-conflict]"
        );

        if (
            !dateOutput ||
            !statusOutput ||
            !pendingOutput ||
            !conflictOutput
        ) {
            return;
        }

        dateOutput.textContent =
            button.dataset.calendarDate || "";

        statusOutput.textContent =
            button.dataset.calendarLabel || "";

        const pendingCount = Number(
            button.dataset.calendarPending || 0
        );

        pendingOutput.textContent =
            pendingCount > 0
                ? `الطلبات المعلقة: ${pendingCount}`
                : "لا توجد طلبات معلقة";

        conflictOutput.textContent =
            button.dataset.calendarConflict === "true"
                ? "يوجد تعارض بين الحجز والحظر اليدوي"
                : "";

    }


    // DEFAULT SELECTED DAY

    function selectDefaultDay() {

        const today = section.querySelector(
            "[data-calendar-day].today"
        );

        const firstDay = section.querySelector(
            "[data-calendar-day]"
        );

        if (today || firstDay) {
            selectDay(today || firstDay);
        }

    }


    // AJAX MONTH NAVIGATION

    async function loadMonth(url, updateHistory = true) {

        const targetUrl = new URL(
            url,
            window.location.href
        );

        if (
            targetUrl.origin !== window.location.origin ||
            targetUrl.pathname !== window.location.pathname
        ) {
            window.location.assign(targetUrl.href);
            return;
        }

        const oldCalendar = section.querySelector(
            "[data-availability-calendar]"
        );

        if (!oldCalendar) {
            window.location.assign(targetUrl.href);
            return;
        }

        if (controller) {
            controller.abort();
        }

        controller = new AbortController();

        const currentController = controller;

        const sequence = ++requestSequence;

        oldCalendar.setAttribute(
            "aria-busy",
            "true"
        );

        try {

            const response = await fetch(targetUrl.href, {

                method: "GET",

                credentials: "same-origin",

                headers: {
                    "Accept": "text/html",
                },

                signal: currentController.signal,

                cache: "no-store",

            });

            if (!response.ok) {
                throw new Error("Calendar request failed.");
            }

            const html = await response.text();

            if (sequence !== requestSequence) {
                return;
            }

            const parsedDocument = new DOMParser()
                .parseFromString(html, "text/html");

            const newCalendar = parsedDocument.querySelector(
                "[data-availability-calendar]"
            );

            if (!newCalendar) {
                throw new Error("Calendar content missing.");
            }

            const replacement = document.importNode(
                newCalendar,
                true
            );

            oldCalendar.replaceWith(replacement);

            if (updateHistory) {

                window.history.pushState(

                    { serviceCalendar: true },

                    "",

                    targetUrl.href

                );

            }

            selectDefaultDay();

        } catch (error) {

            if (
                error.name === "AbortError" ||
                sequence !== requestSequence
            ) {
                return;
            }

            // Keep regular Django navigation as fallback.

            window.location.assign(targetUrl.href);

        } finally {

            if (sequence === requestSequence) {

                const calendar = section.querySelector(
                    "[data-availability-calendar]"
                );

                if (calendar) {
                    calendar.removeAttribute("aria-busy");
                }

                controller = null;

            }

        }

    }


    // EVENT DELEGATION

    section.addEventListener("click", function (event) {

        const day = event.target.closest(
            "[data-calendar-day]"
        );

        if (day) {

            selectDay(day);

            return;

        }

        const link = event.target.closest(
            "a[data-calendar-nav]"
        );

        if (!link) {
            return;
        }

        if (
            event.defaultPrevented ||
            event.button !== 0 ||
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey
        ) {
            return;
        }

        if (
            typeof fetch !== "function" ||
            typeof AbortController !== "function"
        ) {
            return;
        }

        event.preventDefault();

        loadMonth(link.href);

    });


    // BROWSER BACK AND FORWARD

    window.addEventListener("popstate", function () {

        loadMonth(window.location.href, false);

    });


    // INITIAL SELECTION

    selectDefaultDay();

}


// ======================================
// INTERNAL SECTION NAVIGATION
// ======================================

function initSectionNavigation() {

    const navigation = document.querySelector(
        "[data-service-section-nav]"
    );

    if (!navigation) {
        return;
    }

    const links = Array.from(
        navigation.querySelectorAll("a[href^='#']")
    );

    const panel = document.querySelector(
        ".service-detail-page .admin-panel"
    );

    if (panel) {

        const background = window.getComputedStyle(
            panel
        ).backgroundColor;

        navigation.style.setProperty(
            "--sr-nav-background",
            background
        );

    }

    function updateNavigation() {

        const currentHash = window.location.hash;

        links.forEach(function (link) {

            const active =
                link.getAttribute("href") === currentHash;

            link.classList.toggle("active", active);

            if (active) {

                link.setAttribute(
                    "aria-current",
                    "location"
                );

            } else {

                link.removeAttribute("aria-current");

            }

        });

    }

    window.addEventListener(
        "hashchange",
        updateNavigation
    );

    navigation.addEventListener("click", function (event) {

        const link = event.target.closest("a");

        if (!link) {
            return;
        }

        links.forEach(function (item) {
            item.classList.toggle("active", item === link);
        });

    });

    updateNavigation();

}
