
"use strict";

document.addEventListener("DOMContentLoaded", function () {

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
        gallery.querySelectorAll(
            "[data-gallery-item]"
        )
    );

    if (!items.length) {
        return;
    }

    const galleryLinks = Array.from(
        gallery.querySelectorAll(
            "[data-gallery-open]"
        )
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

    // ======================================
    // GALLERY STATE
    // ======================================

    let currentIndex = 0;

    let previousFocus = null;

    const images = items.map(function (item) {

        return {

            id: item.dataset.imageId,

            url: item.getAttribute("href"),

            alt: item.dataset.imageAlt || "صورة الخدمة",

        };

    });


    // ======================================
    // UPDATE CURRENT IMAGE
    // ======================================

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


    // ======================================
    // OPEN IMAGE VIEWER
    // ======================================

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


    // ======================================
    // NAVIGATION
    // ======================================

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


    // ======================================
    // OPEN GALLERY LINKS
    // ======================================

    galleryLinks.forEach(function (link) {

        link.addEventListener("click", function (event) {

            // Preserve normal browser behavior
            // for modified clicks.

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

            openGallery(
                imageId,
                link
            );

        });

    });


    // ======================================
    // CONTROL BUTTONS
    // ======================================

    closeButton.addEventListener(
        "click",
        function () {

            if (dialog.open) {

                dialog.close();

            }

        }
    );

    previousButton.addEventListener(
        "click",
        showPrevious
    );

    nextButton.addEventListener(
        "click",
        showNext
    );


    // ======================================
    // KEYBOARD NAVIGATION (RTL)
    // ======================================

    dialog.addEventListener(
        "keydown",
        function (event) {

            if (event.key === "ArrowRight") {

                event.preventDefault();

                showPrevious();

            }

            if (event.key === "ArrowLeft") {

                event.preventDefault();

                showNext();

            }

        }
    );


    // ======================================
    // CLOSE ON BACKDROP
    // ======================================

    dialog.addEventListener(
        "click",
        function (event) {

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

        }
    );


    // ======================================
    // RESTORE FOCUS
    // ======================================

    dialog.addEventListener(
        "close",
        function () {

            viewerImage.removeAttribute("src");

            if (
                previousFocus &&
                previousFocus.isConnected
            ) {

                previousFocus.focus();

            }

            previousFocus = null;

        }
    );

});
