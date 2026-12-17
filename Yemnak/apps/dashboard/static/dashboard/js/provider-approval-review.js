
"use strict";

document.addEventListener("DOMContentLoaded", () => {

    // ==========================================
    // MODAL ELEMENTS
    // ==========================================

    const modal = document.getElementById(
        "provider-decision-modal"
    );

    if (!modal) {
        return;
    }

    const form = document.getElementById(
        "provider-decision-form"
    );

    const title = document.getElementById(
        "decision-modal-title"
    );

    const description = document.getElementById(
        "decision-modal-description"
    );

    const modalIcon = document.getElementById(
        "decision-modal-icon"
    );

    const notice = document.getElementById(
        "decision-modal-notice"
    );

    const reasonGroup = document.getElementById(
        "decision-reason-group"
    );

    const reasonLabel = document.getElementById(
        "decision-reason-label"
    );

    const reasonInput = document.getElementById(
        "decision-reason"
    );

    const characterCount = document.getElementById(
        "decision-character-count"
    );

    const confirmation = document.getElementById(
        "decision-confirmation-checkbox"
    );

    const submitButton = document.getElementById(
        "decision-submit-button"
    );

    const submitLabel = document.getElementById(
        "decision-submit-label"
    );

    const submitIcon = document.getElementById(
        "decision-submit-icon"
    );

    const closeButtons = modal.querySelectorAll(
        "[data-decision-close]"
    );

    const triggers = document.querySelectorAll(
        "[data-provider-decision]"
    );


    // ==========================================
    // DECISION CONFIGURATION
    // ==========================================

    const decisions = {

        approve: {

            title: "تأكيد اعتماد مزود الخدمة",

            description:
                "سيصبح الملف التجاري معتمدًا. " +
                "ويمكن أن تظهر خدمات المزود المنشورة " +
                "إذا استوفت جميع شروط الظهور.",

            icon: "bi-patch-check",

            theme: "success",

            buttonLabel: "اعتماد المزود",

            requiresReason: false,

            url: modal.dataset.approveUrl

        },

        reject: {

            title: "رفض طلب الاعتماد",

            description:
                "سيتم رفض اعتماد الملف التجاري " +
                "وحفظ السبب وإبلاغ المزود بالنتيجة. " +
                "يمكن للمزود تصحيح بياناته وإعادة التقديم.",

            icon: "bi-x-circle",

            theme: "danger",

            buttonLabel: "رفض الاعتماد",

            requiresReason: true,

            reasonLabel: "سبب رفض الاعتماد",

            placeholder:
                "وضح البيانات التي تحتاج إلى تصحيح " +
                "قبل إعادة تقديم الطلب...",

            url: modal.dataset.rejectUrl

        },

        suspend: {

            title: "تعليق نشاط مزود الخدمة",

            description:
                "سيتم تعليق نشاط المزود وإخفاء خدماته " +
                "عن العملاء، دون حذف الخدمات أو إلغاء " +
                "الحجوزات القائمة تلقائيًا.",

            icon: "bi-slash-circle",

            theme: "danger",

            buttonLabel: "تعليق المزود",

            requiresReason: true,

            reasonLabel: "سبب تعليق المزود",

            placeholder:
                "وضح سبب تعليق نشاط مزود الخدمة...",

            url: modal.dataset.suspendUrl

        },

        reactivate: {

            title: "إعادة تنشيط مزود الخدمة",

            description:
                "سيتم إعادة تنشيط المزود. " +
                "يعتمد ظهور خدماته للعملاء على حالة " +
                "الاعتماد وبقية شروط الظهور.",

            icon: "bi-arrow-clockwise",

            theme: "success",

            buttonLabel: "إعادة التنشيط",

            requiresReason: false,

            url: modal.dataset.reactivateUrl

        },

        reverify: {

            title: "طلب إعادة اعتماد المزود",

            description:
                "سيعود الملف التجاري إلى حالة " +
                "لم يقدم للاعتماد. يجب على المزود " +
                "مراجعة بياناته وتقديم طلب جديد، " +
                "وستبقى خدماته مخفية حتى استيفاء الشروط.",

            icon: "bi-clipboard-check",

            theme: "warning",

            buttonLabel: "طلب إعادة الاعتماد",

            requiresReason: true,

            reasonLabel: "سبب طلب إعادة الاعتماد",

            placeholder:
                "وضح سبب الحاجة إلى إعادة مراجعة " +
                "واعتماد الملف التجاري...",

            url: modal.dataset.reverifyUrl

        }

    };


    // ==========================================
    // CURRENT STATE
    // ==========================================

    let currentDecision = null;

    let previousTrigger = null;

    let isSubmitting = false;


    // ==========================================
    // CHARACTER COUNTER
    // ==========================================

    function updateCharacterCount() {

        const count = reasonInput.value.length;

        const maxLength = reasonInput.maxLength;

        characterCount.textContent =
            `${count} / ${maxLength}`;

        characterCount.classList.toggle(
            "is-limit",
            count >= maxLength
        );

    }


    // ==========================================
    // FORM VALIDATION
    // ==========================================

    function updateSubmitState() {

        if (!currentDecision || isSubmitting) {

            submitButton.disabled = true;

            return;

        }

        const reasonIsValid = (
            !currentDecision.requiresReason ||
            (
                reasonInput.value.trim().length > 0 &&
                reasonInput.value.length <= reasonInput.maxLength
            )
        );

        submitButton.disabled = (
            !confirmation.checked ||
            !reasonIsValid
        );

    }


    // ==========================================
    // RESET MODAL
    // ==========================================

    function resetModal() {

        form.reset();

        form.removeAttribute("action");

        reasonInput.value = "";

        reasonInput.required = false;

        reasonInput.disabled = true;

        reasonGroup.hidden = true;

        confirmation.checked = false;

        submitButton.disabled = true;

        closeButtons.forEach((button) => {

            button.disabled = false;

        });

        modal.classList.remove(
            "decision-success",
            "decision-danger",
            "decision-warning",
            "is-submitting"
        );

        currentDecision = null;

        isSubmitting = false;

        updateCharacterCount();

    }


    // ==========================================
    // OPEN MODAL
    // ==========================================

    function openModal(action, trigger) {

        if (!Object.hasOwn(decisions, action)) {
            return;
        }

        if (modal.open || isSubmitting) {
            return;
        }

        const decision = decisions[action];

        if (!decision.url) {
            return;
        }

        resetModal();

        currentDecision = decision;

        previousTrigger = trigger;

        // SET TARGET URL

        form.setAttribute(
            "action",
            decision.url
        );

        // SET TITLE AND DESCRIPTION

        title.textContent = decision.title;

        description.textContent =
            decision.description;

        // SET ICON

        modalIcon.replaceChildren();

        const icon = document.createElement("i");

        icon.classList.add(
            "bi",
            decision.icon
        );

        modalIcon.appendChild(icon);

        // SET THEME

        modal.classList.add(
            `decision-${decision.theme}`
        );

        // SET SUBMIT BUTTON

        submitLabel.textContent =
            decision.buttonLabel;

        submitIcon.className =
            `bi ${decision.icon}`;

        // CONFIGURE REASON FIELD

        if (decision.requiresReason) {

            reasonGroup.hidden = false;

            reasonInput.disabled = false;

            reasonInput.required = true;

            reasonInput.placeholder =
                decision.placeholder;

            reasonLabel.textContent =
                decision.reasonLabel;

            const requiredMark =
                document.createElement("span");

            requiredMark.className =
                "decision-required";

            requiredMark.textContent = " *";

            reasonLabel.appendChild(
                requiredMark
            );

        }

        updateCharacterCount();

        updateSubmitState();

        modal.showModal();

        if (decision.requiresReason) {

            reasonInput.focus();

        } else {

            confirmation.focus();

        }

    }


    // ==========================================
    // CLOSE MODAL
    // ==========================================

    function closeModal() {

        if (isSubmitting) {
            return;
        }

        if (modal.open) {

            modal.close();

        }

    }


    // ==========================================
    // DECISION TRIGGERS
    // ==========================================

    triggers.forEach((trigger) => {

        trigger.addEventListener(
            "click",
            () => {

                if (
                    trigger.disabled ||
                    trigger.getAttribute("aria-disabled") === "true"
                ) {
                    return;
                }

                openModal(
                    trigger.dataset.providerDecision,
                    trigger
                );

            }
        );

    });


    // ==========================================
    // INPUT EVENTS
    // ==========================================

    reasonInput.addEventListener(
        "input",
        () => {

            updateCharacterCount();

            updateSubmitState();

        }
    );

    confirmation.addEventListener(
        "change",
        updateSubmitState
    );


    // ==========================================
    // CLOSE BUTTON EVENTS
    // ==========================================

    closeButtons.forEach((button) => {

        button.addEventListener(
            "click",
            closeModal
        );

    });


    // ==========================================
    // BACKDROP CLICK
    // ==========================================

    modal.addEventListener(
        "click",
        (event) => {

            if (event.target !== modal) {
                return;
            }

            const rect =
                modal.getBoundingClientRect();

            const outside = (
                event.clientX < rect.left ||
                event.clientX > rect.right ||
                event.clientY < rect.top ||
                event.clientY > rect.bottom
            );

            if (outside) {

                closeModal();

            }

        }
    );


    // ==========================================
    // ESCAPE KEY
    // ==========================================

    modal.addEventListener(
        "cancel",
        (event) => {

            if (isSubmitting) {

                event.preventDefault();

            }

        }
    );


    // ==========================================
    // RESTORE FOCUS
    // ==========================================

    modal.addEventListener(
        "close",
        () => {

            const trigger = previousTrigger;

            resetModal();

            previousTrigger = null;

            if (trigger && trigger.isConnected) {

                trigger.focus();

            }

        }
    );


    // ==========================================
    // FORM SUBMISSION
    // ==========================================

    form.addEventListener(
        "submit",
        (event) => {

            if (
                isSubmitting ||
                !currentDecision ||
                !confirmation.checked
            ) {

                event.preventDefault();

                return;

            }

            if (currentDecision.requiresReason) {

                reasonInput.value =
                    reasonInput.value.trim();

                if (
                    !reasonInput.value ||
                    reasonInput.value.length >
                    reasonInput.maxLength
                ) {

                    event.preventDefault();

                    reasonInput.focus();

                    updateSubmitState();

                    return;

                }

            }

            // PREVENT DUPLICATE SUBMISSION

            isSubmitting = true;

            submitButton.disabled = true;

            modal.classList.add(
                "is-submitting"
            );

            submitLabel.textContent =
                "جارٍ تنفيذ الإجراء...";

            submitIcon.className =
                "bi bi-arrow-repeat decision-spinner";

            closeButtons.forEach((button) => {

                button.disabled = true;

            });

            // IMPORTANT:
            // Do not disable the reason input or
            // hidden fields before form submission.

        }
    );


    // ==========================================
    // BROWSER BACK / FORWARD CACHE
    // ==========================================

    window.addEventListener(
        "pageshow",
        (event) => {

            if (!event.persisted) {
                return;
            }

            if (modal.open) {

                modal.close();

            }

            resetModal();

        }
    );

});
