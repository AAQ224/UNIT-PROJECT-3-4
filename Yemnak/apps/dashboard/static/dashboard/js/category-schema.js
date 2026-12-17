
"use strict";

document.addEventListener("DOMContentLoaded", function () {

    const form = document.getElementById(
        "category-schema-form"
    );

    if (!form) {
        return;
    }


    // ==========================================
    // ELEMENTS
    // ==========================================

    const schemaInput = document.getElementById(
        "id_fields_schema"
    );

    const fieldsContainer = document.getElementById(
        "schema-fields-container"
    );

    const fieldTemplate = document.getElementById(
        "schema-field-template"
    );

    const previewContainer = document.getElementById(
        "schema-preview-container"
    );

    const jsonPreview = document.getElementById(
        "schema-json-preview"
    );

    const addButton = document.getElementById(
        "schema-add-field"
    );

    const saveButton = document.getElementById(
        "schema-save-button"
    );

    const copyButton = document.getElementById(
        "schema-copy-json"
    );

    const emptyState = document.getElementById(
        "schema-empty-state"
    );

    const errorContainer = document.getElementById(
        "schema-client-errors"
    );

    const changeStatus = document.getElementById(
        "schema-change-status"
    );

    const totalCount = document.getElementById(
        "schema-total-count"
    );

    const requiredCount = document.getElementById(
        "schema-required-count"
    );

    const optionalCount = document.getElementById(
        "schema-optional-count"
    );

    const limitText = document.getElementById(
        "schema-limit-text"
    );


    // ==========================================
    // CONFIGURATION
    // ==========================================

    const maxFields = Number(
        form.dataset.maxFields || 30
    );

    const categorySlug = form.dataset.categorySlug;

    const allowedKinds = [
        "int",
        "decimal",
        "text",
        "bool"
    ];

    const allowedKeys = [
        "name",
        "label",
        "kind",
        "required",
        "help"
    ];

    const protectedNames = new Set(
        ["wedding-halls", "chalets"].includes(categorySlug)
            ? ["max_guests"]
            : []
    );

    let fields = [];

    let nextId = 1;

    let isSubmitting = false;

    let saveConfirmed = false;

    let pendingConfirmation = null;

    let originalSchema = "";


    // ==========================================
    // CONFIRMATION DIALOG ELEMENTS
    // ==========================================

    const confirmDialog = document.getElementById(
        "schema-confirm-dialog"
    );

    const confirmTitle = document.getElementById(
        "schema-confirm-title"
    );

    const confirmMessage = document.getElementById(
        "schema-confirm-message"
    );

    const confirmNotice = document.getElementById(
        "schema-confirm-notice"
    );

    const confirmIcon = document.getElementById(
        "schema-confirm-icon"
    );

    const confirmButton = document.getElementById(
        "schema-confirm-button"
    );

    const confirmLabel = document.getElementById(
        "schema-confirm-label"
    );


    // ==========================================
    // INITIAL ELEMENT VALIDATION
    // ==========================================

    saveButton.disabled = true;

    addButton.disabled = true;

    if (
        !schemaInput ||
        !fieldTemplate ||
        !confirmDialog ||
        !confirmTitle ||
        !confirmMessage ||
        !confirmNotice ||
        !confirmIcon ||
        !confirmButton ||
        !confirmLabel ||
        typeof confirmDialog.showModal !== "function"
    ) {

        showErrors([
            "تعذر تهيئة محرر الحقول. أعد تحميل الصفحة."
        ]);

        return;

    }


    // ==========================================
    // CUSTOM CONFIRMATION DIALOG
    // ==========================================

    function showConfirmation({
        title,
        message,
        notice,
        buttonLabel,
        variant = "danger",
        onConfirm
    }) {

        if (confirmDialog.open || isSubmitting) {
            return;
        }

        confirmTitle.textContent = title;

        confirmMessage.textContent = message;

        confirmNotice.textContent = notice;

        confirmLabel.textContent = buttonLabel;

        confirmIcon.className = (
            "category-dialog-icon "
            + (
                variant === "danger"
                    ? "danger"
                    : "success"
            )
        );

        confirmButton.className = (
            "admin-btn "
            + (
                variant === "danger"
                    ? "danger"
                    : "primary"
            )
        );

        const icon = confirmIcon.querySelector("i");

        if (icon) {

            icon.className = (
                variant === "danger"
                    ? "bi bi-trash3"
                    : "bi bi-floppy"
            );

        }

        const buttonIcon = confirmButton.querySelector(
            "i"
        );

        if (buttonIcon) {

            buttonIcon.className = (
                variant === "danger"
                    ? "bi bi-trash3"
                    : "bi bi-check-lg"
            );

        }

        pendingConfirmation = onConfirm;

        confirmDialog.showModal();

    }


    // Confirm operation.

    confirmButton.addEventListener("click", function () {

        const action = pendingConfirmation;

        pendingConfirmation = null;

        confirmDialog.close();

        if (typeof action === "function") {

            action();

        }

    });


    // Cancel operation.

    confirmDialog.addEventListener("close", function () {

        if (!confirmDialog.open) {

            pendingConfirmation = null;

        }

    });


    // ==========================================
    // INITIAL SCHEMA
    // ==========================================

    function normalizeField(field) {

        return {

            id: nextId++,

            name: field.name,

            label: field.label,

            kind: field.kind,

            required: field.required === true,

            help: field.help || ""

        };

    }


    function isValidInitialField(field) {

        if (
            !field ||
            typeof field !== "object" ||
            Array.isArray(field)
        ) {
            return false;
        }

        if (
            Object.keys(field).some(
                key => !allowedKeys.includes(key)
            )
        ) {
            return false;
        }

        return (

            typeof field.name === "string" &&

            typeof field.label === "string" &&

            allowedKinds.includes(field.kind) &&

            (
                field.required === undefined ||
                typeof field.required === "boolean"
            ) &&

            (
                field.help === undefined ||
                typeof field.help === "string"
            )

        );

    }


    try {

        const initialSchema = JSON.parse(
            schemaInput.value
        );

        if (!Array.isArray(initialSchema)) {

            throw new Error("Invalid schema");

        }

        if (!initialSchema.every(isValidInitialField)) {

            throw new Error("Invalid field");

        }

        fields = initialSchema.map(normalizeField);

    } catch (error) {

        showErrors([
            "تعذر تحميل مخطط الحقول بشكل آمن. "
            + "ارجع إلى تفاصيل التصنيف ثم افتح المحرر مجددًا."
        ]);

        addButton.disabled = true;

        saveButton.disabled = true;

        return;

    }


    // ==========================================
    // SERIALIZATION
    // ==========================================

    function getSchema() {

        return fields.map(function (field) {

            const result = {

                name: field.name.trim(),

                label: field.label.trim(),

                kind: field.kind,

                required: field.required

            };

            if (field.help.trim()) {

                result.help = field.help.trim();

            }

            return result;

        });

    }


    originalSchema = JSON.stringify(getSchema());


    function hasChanges() {

        return JSON.stringify(getSchema())
            !== originalSchema;

    }


    function isProtected(field) {

        return protectedNames.has(
            field.name.trim()
        );

    }


    // ==========================================
    // ERROR DISPLAY
    // ==========================================

    function showErrors(errors) {

        errorContainer.replaceChildren();

        if (!errors.length) {

            errorContainer.hidden = true;

            return;

        }

        const title = document.createElement(
            "strong"
        );

        title.textContent = "يرجى مراجعة الحقول";

        const list = document.createElement("ul");

        errors.forEach(function (message) {

            const item = document.createElement(
                "li"
            );

            item.textContent = message;

            list.appendChild(item);

        });

        errorContainer.append(title, list);

        errorContainer.hidden = false;

    }


    // ==========================================
    // UPDATE STATISTICS
    // ==========================================

    function syncSchema() {

        const schema = getSchema();

        schemaInput.value = JSON.stringify(schema);

        jsonPreview.textContent = JSON.stringify(
            schema,
            null,
            4
        );

        const required = fields.filter(
            field => field.required
        ).length;

        totalCount.textContent = fields.length;

        requiredCount.textContent = required;

        optionalCount.textContent = (
            fields.length - required
        );

        limitText.textContent = (
            `${fields.length} من أصل ${maxFields} حقلًا`
        );

        addButton.disabled = (
            fields.length >= maxFields
            || isSubmitting
        );

        emptyState.hidden = fields.length > 0;

        const changed = hasChanges();

        changeStatus.textContent = changed

            ? "لديك تغييرات غير محفوظة"

            : "لا توجد تغييرات";

        changeStatus.classList.toggle(
            "has-changes",
            changed
        );

    }


    // ==========================================
    // RENDER FIELD CARDS
    // ==========================================

    function renderFields() {

        fieldsContainer.replaceChildren();

        fields.forEach(function (field, index) {

            const fragment = fieldTemplate.content
                .cloneNode(true);

            const card = fragment.querySelector(
                ".schema-field-card"
            );

            const title = card.querySelector(
                '[data-role="field-title"]'
            );

            const protectedBadge = card.querySelector(
                '[data-role="protected-badge"]'
            );

            card.dataset.id = String(field.id);

            title.textContent = (
                `${index + 1}. ${field.label || "حقل جديد"}`
            );

            const locked = isProtected(field);

            protectedBadge.hidden = !locked;

            card.classList.toggle(
                "is-protected",
                locked
            );


            // Populate inputs.

            card.querySelectorAll("[data-field]")
                .forEach(function (input) {

                    const key = input.dataset.field;

                    if (input.type === "checkbox") {

                        input.checked = field[key];

                    } else {

                        input.value = field[key];

                    }

                    if (
                        locked &&
                        ["name", "kind", "required"]
                            .includes(key)
                    ) {

                        input.disabled = true;

                    }

                    const eventName = (
                        input.type === "checkbox"
                        || input.tagName === "SELECT"
                    )
                        ? "change"
                        : "input";

                    input.addEventListener(
                        eventName,
                        function () {

                            field[key] = (
                                input.type === "checkbox"
                                    ? input.checked
                                    : input.value
                            );

                            title.textContent = (
                                `${index + 1}. `
                                + (
                                    field.label
                                    || "حقل جديد"
                                )
                            );

                            syncSchema();

                            showErrors([]);

                        }
                    );

                });


            // Move up.

            const upButton = card.querySelector(
                '[data-action="up"]'
            );

            upButton.disabled = index === 0;

            upButton.addEventListener(
                "click",
                function () {

                    moveField(index, -1);

                }
            );


            // Move down.

            const downButton = card.querySelector(
                '[data-action="down"]'
            );

            downButton.disabled = (
                index === fields.length - 1
            );

            downButton.addEventListener(
                "click",
                function () {

                    moveField(index, 1);

                }
            );


            // Remove.

            const removeButton = card.querySelector(
                '[data-action="remove"]'
            );

            removeButton.disabled = locked;

            removeButton.addEventListener(
                "click",
                function () {

                    removeField(field.id);

                }
            );

            fieldsContainer.appendChild(fragment);

        });

        syncSchema();

    }


    // ==========================================
    // ADD FIELD
    // ==========================================

    function addField() {

        if (
            fields.length >= maxFields
            || isSubmitting
        ) {
            return;
        }

        const field = normalizeField({

            name: "",

            label: "",

            kind: "text",

            required: false,

            help: ""

        });

        fields.push(field);

        renderFields();

        showErrors([]);

        const card = fieldsContainer.querySelector(
            `[data-id="${field.id}"]`
        );

        if (card) {

            card.querySelector(
                '[data-field="label"]'
            ).focus();

            card.scrollIntoView({

                behavior: "smooth",

                block: "nearest"

            });

        }

    }


    // ==========================================
    // REMOVE FIELD — CUSTOM DIALOG
    // ==========================================

    function removeField(id) {

        const field = fields.find(
            item => item.id === id
        );

        if (
            !field
            || isProtected(field)
            || isSubmitting
        ) {
            return;
        }

        const label = (
            field.label.trim()
            || "الحقل الجديد"
        );

        showConfirmation({

            title: "حذف الحقل الديناميكي",

            message: (
                `هل أنت متأكد من حذف حقل «${label}»؟`
            ),

            notice: (
                "سيتم إزالة الحقل من المحرر فقط. "
                + "لن يعتمد الحذف في قاعدة البيانات "
                + "إلا بعد حفظ التعديلات والتحقق "
                + "من توافق الخدمات الحالية."
            ),

            buttonLabel: "تأكيد الحذف",

            variant: "danger",

            onConfirm: function () {

                const currentField = fields.find(
                    item => item.id === id
                );

                if (
                    !currentField
                    || isProtected(currentField)
                ) {
                    return;
                }

                fields = fields.filter(
                    item => item.id !== id
                );

                renderFields();

                showErrors([]);

                addButton.focus();

            }

        });

    }


    // ==========================================
    // REORDER FIELDS
    // ==========================================

    function moveField(index, direction) {

        const targetIndex = index + direction;

        if (
            targetIndex < 0
            || targetIndex >= fields.length
            || isSubmitting
        ) {
            return;
        }

        [
            fields[index],
            fields[targetIndex]
        ] = [
            fields[targetIndex],
            fields[index]
        ];

        renderFields();

    }


    // ==========================================
    // PROVIDER FORM PREVIEW
    // ==========================================

    function renderPreview() {

        previewContainer.replaceChildren();

        if (!fields.length) {

            const empty = document.createElement("p");

            empty.className = "schema-preview-empty";

            empty.textContent = (
                "لا توجد حقول ديناميكية للمعاينة."
            );

            previewContainer.appendChild(empty);

            return;

        }

        fields.forEach(function (field) {

            const wrapper = document.createElement(
                "div"
            );

            wrapper.className = "schema-preview-field";

            if (field.kind === "text") {

                wrapper.classList.add("full-width");

            }

            const group = document.createElement(
                "label"
            );

            group.className = "schema-input-group";

            const label = document.createElement("span");

            label.textContent = (
                field.label || "حقل جديد"
            );


            if (field.required) {

                const mark = document.createElement(
                    "span"
                );

                mark.className = "schema-required-mark";

                mark.textContent = "*";

                label.appendChild(mark);

            }

            let input;


            // Boolean.

            if (field.kind === "bool") {

                input = document.createElement("select");

                const options = [

                    ["", "اختر الإجابة"],

                    ["true", "نعم"],

                    ["false", "لا"]

                ];

                options.forEach(function (item) {

                    const option = document.createElement(
                        "option"
                    );

                    option.value = item[0];

                    option.textContent = item[1];

                    input.appendChild(option);

                });


            // Text.

            } else if (field.kind === "text") {

                input = document.createElement(
                    "textarea"
                );

                input.rows = 3;

                input.maxLength = 300;

                input.placeholder = (
                    field.help || "أدخل التفاصيل..."
                );


            // Integer / Decimal.

            } else {

                input = document.createElement("input");

                input.type = "number";

                input.step = (
                    field.kind === "int"
                        ? "1"
                        : "any"
                );

                input.min = (
                    field.kind === "int"
                        ? "1"
                        : "0"
                );

                input.placeholder = (
                    field.help || "أدخل القيمة..."
                );

            }

            input.className = "admin-input";

            // Preview only — not submitted.
            input.disabled = true;

            group.append(label, input);

            if (field.help) {

                const help = document.createElement(
                    "small"
                );

                help.textContent = field.help;

                group.appendChild(help);

            }

            wrapper.appendChild(group);

            previewContainer.appendChild(wrapper);

        });

    }


    // ==========================================
    // TAB NAVIGATION
    // ==========================================

    function activateTab(tabName) {

        document.querySelectorAll(
            "[data-schema-tab]"
        ).forEach(function (button) {

            const active = (
                button.dataset.schemaTab === tabName
            );

            button.classList.toggle(
                "active",
                active
            );

            button.setAttribute(
                "aria-pressed",
                String(active)
            );

        });

        document.querySelectorAll(
            "[data-schema-panel]"
        ).forEach(function (panel) {

            panel.hidden = (
                panel.dataset.schemaPanel !== tabName
            );

        });

        if (tabName === "preview") {

            renderPreview();

        }

        if (tabName === "json") {

            syncSchema();

        }

    }


    document.querySelectorAll(
        "[data-schema-tab]"
    ).forEach(function (button) {

        button.addEventListener(
            "click",
            function () {

                activateTab(
                    button.dataset.schemaTab
                );

            }
        );

    });


    // ==========================================
    // CLIENT VALIDATION
    // ==========================================

    function validateSchema() {

        const errors = [];

        const schema = getSchema();

        const names = new Set();

        const namePattern = /^[a-z][a-z0-9_]{0,39}$/;

        if (schema.length > maxFields) {

            errors.push(
                `الحد الأقصى ${maxFields} حقلًا.`
            );

        }

        schema.forEach(function (field, index) {

            const number = index + 1;


            // Label.

            if (
                !field.label
                || field.label.length > 100
            ) {

                errors.push(
                    `عنوان الحقل رقم ${number} غير صالح.`
                );

            }


            // Technical name.

            if (!namePattern.test(field.name)) {

                errors.push(
                    `الاسم البرمجي للحقل رقم ${number} غير صالح.`
                );

            }


            // Duplicate names.

            if (names.has(field.name)) {

                errors.push(
                    `الاسم البرمجي "${field.name}" مكرر.`
                );

            }

            names.add(field.name);


            // Field type.

            if (!allowedKinds.includes(field.kind)) {

                errors.push(
                    `نوع الحقل رقم ${number} غير مدعوم.`
                );

            }


            // Help text.

            if (
                field.help &&
                field.help.length > 300
            ) {

                errors.push(
                    `النص المساعد للحقل رقم ${number} طويل جدًا.`
                );

            }

        });


        // Protected fields.

        protectedNames.forEach(function (name) {

            const field = schema.find(
                item => item.name === name
            );

            if (
                !field
                || field.kind !== "int"
                || !field.required
            ) {

                errors.push(
                    `الحقل "${name}" محمي `
                    + "ويجب أن يبقى عددًا صحيحًا وإلزاميًا."
                );

            }

        });

        return errors;

    }


    // ==========================================
    // COPY JSON
    // ==========================================

    const originalCopyContent = Array.from(
        copyButton.childNodes
    ).map(
        node => node.cloneNode(true)
    );

    let copyResetTimer;

    copyButton.addEventListener(
        "click",
        async function () {

            try {

                await navigator.clipboard.writeText(
                    JSON.stringify(
                        getSchema(),
                        null,
                        4
                    )
                );

                copyButton.textContent = "تم النسخ";

                window.clearTimeout(copyResetTimer);

                copyResetTimer = window.setTimeout(
                    function () {

                        copyButton.replaceChildren(
                            ...originalCopyContent.map(
                                node => node.cloneNode(true)
                            )
                        );

                    },
                    1800
                );

            } catch (error) {

                showErrors([

                    "تعذر نسخ JSON تلقائيًا. "
                    + "يمكنك تحديد النص ونسخه يدويًا."

                ]);

            }

        }
    );


    // ==========================================
    // FORM SUBMISSION — CUSTOM DIALOG
    // ==========================================

    form.noValidate = true;

    form.addEventListener("submit", function (event) {

        if (isSubmitting) {

            event.preventDefault();

            return;

        }

        const wasConfirmed = saveConfirmed;

        saveConfirmed = false;

        syncSchema();

        const errors = validateSchema();


        // Validate before confirmation.

        if (errors.length) {

            event.preventDefault();

            activateTab("editor");

            showErrors(errors);

            errorContainer.scrollIntoView({

                behavior: "smooth",

                block: "center"

            });

            return;

        }

        showErrors([]);


        // Confirm schema changes.

        if (hasChanges() && !wasConfirmed) {

            event.preventDefault();

            showConfirmation({

                title: "حفظ الحقول الديناميكية",

                message: (
                    "هل تريد حفظ التعديلات "
                    + "على الحقول الديناميكية؟"
                ),

                notice: (
                    "سيتم التحقق من توافق المخطط الجديد "
                    + "مع جميع الخدمات المرتبطة بالتصنيف "
                    + "قبل اعتماد التعديلات."
                ),

                buttonLabel: "تأكيد الحفظ",

                variant: "primary",

                onConfirm: function () {

                    saveConfirmed = true;

                    form.requestSubmit();

                }

            });

            return;

        }


        // Submit validated schema.

        isSubmitting = true;

        saveButton.disabled = true;

        addButton.disabled = true;

        saveButton.textContent = "جارٍ الحفظ...";

    });


    // ==========================================
    // UNSAVED CHANGES PROTECTION
    // ==========================================

    window.addEventListener(
        "beforeunload",
        function (event) {

            if (!isSubmitting && hasChanges()) {

                event.preventDefault();

                event.returnValue = true;

            }

        }
    );


    // ==========================================
    // INITIALIZE
    // ==========================================

    addButton.addEventListener(
        "click",
        addField
    );

    renderFields();

    activateTab("editor");

    saveButton.disabled = false;

});
