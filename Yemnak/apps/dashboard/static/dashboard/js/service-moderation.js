
"use strict";

document.addEventListener("DOMContentLoaded", function () {

    const panel = document.getElementById(
        "service-moderation"
    );

    if (!panel) {
        return;
    }

    const dialog = panel.querySelector("[data-sm-dialog]");

    const openButton = panel.querySelector("[data-sm-open]");

    const form = panel.querySelector("[data-sm-form]");

    const submitButton = panel.querySelector("[data-sm-submit]");

    const counter = panel.querySelector("[data-sm-counter]");

    const reason = form?.querySelector('[name="reason"]');

    const confirmation = form?.querySelector(
        '[name="confirmation"]'
    );

    const closeButtons = Array.from(
        panel.querySelectorAll("[data-sm-close]")
    );

    if (
        !dialog ||
        !openButton ||
        !form ||
        !submitButton ||
        !counter ||
        !reason ||
        !confirmation
    ) {
        return;
    }

    if (typeof dialog.showModal !== "function") {

        openButton.disabled = true;

        openButton.title =
            "المتصفح لا يدعم نافذة التأكيد.";

        return;

    }


    // ======================================
    // STATE
    // ======================================

    const maxLength = reason.maxLength > 0
        ? reason.maxLength
        : 1000;

    let submitting = false;

    const originalSubmitContent = submitButton.innerHTML;


    // ======================================
    // FORM VALIDATION
    // ======================================

    function isReady() {

        const value = reason.value.trim();

        return (
            value.length > 0 &&
            reason.value.length <= maxLength &&
            !value.includes("\0") &&
            confirmation.checked
        );

    }


    function updateFormState() {

        counter.textContent =
            `${reason.value.length} / ${maxLength}`;

        submitButton.disabled =
            submitting || !isReady();

    }


    function resetForm() {

        form.reset();

        submitting = false;

        submitButton.innerHTML = originalSubmitContent;

        closeButtons.forEach(function (button) {
            button.disabled = false;
        });

        updateFormState();

    }


    // ======================================
    // OPEN CONFIRMATION DIALOG
    // ======================================

    function openDialog() {

        if (dialog.open || submitting) {
            return;
        }

        resetForm();

        // Match the dashboard panel in both themes.

        const panelStyle = window.getComputedStyle(panel);

        dialog.style.backgroundColor =
            panelStyle.backgroundColor;

        dialog.style.color =
            panelStyle.color;

        dialog.showModal();

        reason.focus();

    }


    function closeDialog() {

        if (submitting) {
            return;
        }

        if (dialog.open) {
            dialog.close();
        }

    }


    // ======================================
    // EVENTS
    // ======================================

    openButton.addEventListener(
        "click",
        openDialog
    );

    closeButtons.forEach(function (button) {

        button.addEventListener(
            "click",
            closeDialog
        );

    });

    reason.addEventListener(
        "input",
        updateFormState
    );

    confirmation.addEventListener(
        "change",
        updateFormState
    );


    // ======================================
    // PREVENT DUPLICATE SUBMISSION
    // ======================================

    form.addEventListener("submit", function (event) {

        if (submitting || !isReady()) {

            event.preventDefault();

            updateFormState();

            return;

        }

        submitting = true;

        submitButton.disabled = true;

        submitButton.textContent =
            "جاري تنفيذ القرار...";

        closeButtons.forEach(function (button) {

            button.disabled = true;

        });

        // Normal POST submission.
        // The server performs final authorization,
        // validation and transaction handling.

    });


    // ======================================
    // ESCAPE KEY
    // ======================================

    dialog.addEventListener("cancel", function (event) {

        if (submitting) {

            event.preventDefault();

        }

    });


    // ======================================
    // BACKDROP CLICK
    // ======================================

    dialog.addEventListener("click", function (event) {

        if (event.target !== dialog || submitting) {
            return;
        }

        const bounds = dialog.getBoundingClientRect();

        const outside = (
            event.clientX < bounds.left ||
            event.clientX > bounds.right ||
            event.clientY < bounds.top ||
            event.clientY > bounds.bottom
        );

        if (outside) {

            closeDialog();

        }

    });


    // ======================================
    // RESTORE FOCUS
    // ======================================

    dialog.addEventListener("close", function () {

        resetForm();

        if (openButton.isConnected) {

            openButton.focus();

        }

    });


    // ======================================
    // BROWSER BACK-FORWARD CACHE
    // ======================================

    window.addEventListener("pageshow", function (event) {

        if (event.persisted) {

            // Do not reuse a potentially stale decision token.

            window.location.reload();

        }

    });

    updateFormState();

});
