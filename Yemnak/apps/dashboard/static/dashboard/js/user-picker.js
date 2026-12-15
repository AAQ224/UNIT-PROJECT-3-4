document.addEventListener("DOMContentLoaded", () => {

    const picker = document.getElementById(
        "admin-user-picker"
    );

    if (!picker) return;

    const form = document.getElementById(
        "admin-broadcast-form"
    );

    const searchInput = document.getElementById(
        "picker-search-input"
    );

    const results = document.getElementById(
        "picker-results"
    );

    const state = document.getElementById(
        "picker-state"
    );

    const loadMore = document.getElementById(
        "picker-load-more"
    );

    const selectedContainer = document.getElementById(
        "picker-selected-users"
    );

    const selectedCount = document.getElementById(
        "picker-selected-count"
    );

    const emptySelection = document.getElementById(
        "picker-selection-empty"
    );

    const hiddenInputs = document.getElementById(
        "picker-hidden-inputs"
    );

    const clearAll = document.getElementById(
        "picker-clear-all"
    );

    const roleButtons = picker.querySelectorAll(
        "[data-picker-role]"
    );

    const audienceInputs = document.querySelectorAll(
        'input[name="audience"]'
    );

    const targetField = document.getElementById(
        "broadcast-target-user"
    );

    const searchUrl = picker.dataset.searchUrl;


    // ==========================================
    // SELECTED USERS STATE
    // ==========================================

    const selectedUsers = new Map();

    const initialUsersElement = document.getElementById(
        "picker-initial-users"
    );

    const initialUsers = initialUsersElement
        ? JSON.parse(initialUsersElement.textContent)
        : [];

    initialUsers.forEach((user) => {

        selectedUsers.set(
            String(user.id),
            user
        );

    });


    // ==========================================
    // SEARCH STATE
    // ==========================================

    let selectedRole = "";
    let currentPage = 1;
    let debounceTimer = null;
    let controller = null;
    let requestVersion = 0;
    let visibleUsers = [];


    // ==========================================
    // NORMALIZE SEARCH QUERY
    // ==========================================

    function normalizeQuery(value) {

        return value
            .trim()
            .replace(/\s+/g, " ")
            .replace(/[٠-٩]/g, digit =>
                String("٠١٢٣٤٥٦٧٨٩".indexOf(digit))
            )
            .replace(/[۰-۹]/g, digit =>
                String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit))
            )
            .slice(0, 150);

    }


    // ==========================================
    // VALIDATE SEARCH QUERY
    // ==========================================

    function isValidSearch(query) {

        const numericSearch = /^#?\d{1,18}$/.test(
            query
        );

        if (query.startsWith("#")) {

            return numericSearch;

        }

        return query.length >= 2 || numericSearch;

    }


    // ==========================================
    // AUDIENCE STATE
    // ==========================================

    function isIndividualAudience() {

        return document.querySelector(
            'input[name="audience"]:checked'
        )?.value === "individual";

    }


    function updateAudience() {

        const individual = isIndividualAudience();

        targetField.hidden = !individual;

        hiddenInputs.querySelectorAll("input")
            .forEach((input) => {

                input.disabled = !individual;

            });

        if (!individual) {

            cancelSearch();

        }

    }


    // ==========================================
    // INVALIDATE OLD PREVIEW
    // ==========================================

    function invalidatePreview() {

        if (!form) return;

        const token = form.querySelector(
            'input[name="confirmation_token"]'
        );

        if (!token) return;

        token.remove();

        const preview = document.getElementById(
            "admin-broadcast-preview"
        );

        if (preview) {

            preview.hidden = true;

        }

        const dialog = document.getElementById(
            "broadcast-confirm-dialog"
        );

        if (dialog?.open) {

            dialog.close();

        }

    }


    // ==========================================
    // SEARCH STATUS
    // ==========================================

    function showState(message, icon = "bi-search") {

        state.replaceChildren();

        const iconElement = document.createElement("i");

        iconElement.className = `bi ${icon}`;

        iconElement.setAttribute(
            "aria-hidden",
            "true"
        );

        const text = document.createElement("p");

        text.textContent = message;

        state.append(
            iconElement,
            text
        );

        state.hidden = false;

    }


    function showSearchHint() {

        showState(
            "اكتب حرفين على الأقل، أو ابحث برقم الحساب مثل #3."
        );

    }


    // ==========================================
    // CANCEL OLD SEARCH
    // ==========================================

    function cancelSearch() {

        clearTimeout(debounceTimer);

        controller?.abort();

        requestVersion++;

        loadMore.hidden = true;

        loadMore.disabled = false;

    }


    // ==========================================
    // SYNC HIDDEN INPUTS
    // ==========================================

    function syncHiddenInputs() {

        hiddenInputs.replaceChildren();

        selectedUsers.forEach((user, id) => {

            const input = document.createElement(
                "input"
            );

            input.type = "hidden";

            input.name = "target_users";

            input.value = id;

            input.disabled = !isIndividualAudience();

            hiddenInputs.appendChild(input);

        });

    }


    // ==========================================
    // RENDER SELECTED USERS
    // ==========================================

    function renderSelectedUsers() {

        selectedContainer.replaceChildren();

        selectedCount.textContent =
            selectedUsers.size;

        emptySelection.hidden =
            selectedUsers.size > 0;

        clearAll.disabled =
            selectedUsers.size === 0;


        selectedUsers.forEach((user, id) => {

            const chip = document.createElement("div");

            chip.className = "admin-picker-chip";


            // User Icon

            const icon = document.createElement("i");

            icon.className =
                user.role === "provider"
                    ? "bi bi-shop"
                    : "bi bi-person";

            icon.setAttribute(
                "aria-hidden",
                "true"
            );


            // User Information

            const info = document.createElement("span");

            info.className = "admin-picker-chip-info";


            const name = document.createElement("strong");

            name.textContent = user.name;


            const username = document.createElement("small");

            username.textContent =
                `@${user.username} · #${id}`;


            const role = document.createElement("small");

            role.textContent = user.role_label;


            info.append(
                name,
                username,
                role
            );


            // Remove User Button

            const remove = document.createElement("button");

            remove.type = "button";

            remove.className = "admin-picker-chip-remove";

            remove.dataset.removeUserId = id;

            remove.setAttribute(
                "aria-label",
                `إزالة ${user.name}`
            );

            remove.title = `إزالة ${user.name}`;


            const removeIcon = document.createElement("i");

            removeIcon.className = "bi bi-x-lg";

            removeIcon.setAttribute(
                "aria-hidden",
                "true"
            );

            remove.appendChild(removeIcon);


            remove.addEventListener("click", () => {

                selectedUsers.delete(id);

                updateSelection();

                const nextRemoveButton =
                    selectedContainer.querySelector(
                        ".admin-picker-chip-remove"
                    );

                if (nextRemoveButton) {

                    nextRemoveButton.focus();

                } else {

                    searchInput.focus();

                }

            });


            chip.append(
                icon,
                info,
                remove
            );

            selectedContainer.appendChild(chip);

        });


        syncHiddenInputs();

    }


    // ==========================================
    // CREATE SEARCH RESULT
    // ==========================================

    function createResult(user) {

        const id = String(user.id);

        const selected = selectedUsers.has(id);


        // Result Button

        const button = document.createElement("button");

        button.type = "button";

        button.dataset.userId = id;

        button.className =
            "admin-picker-result" +
            (selected ? " is-selected" : "");

        button.setAttribute(
            "aria-pressed",
            String(selected)
        );

        button.setAttribute(
            "aria-label",
            `${selected ? "إلغاء تحديد" : "تحديد"} ${user.name}`
        );


        // Checkbox

        const check = document.createElement("span");

        check.className = "admin-picker-check";

        check.setAttribute(
            "aria-hidden",
            "true"
        );

        if (selected) {

            const checkIcon = document.createElement("i");

            checkIcon.className = "bi bi-check-lg";

            check.appendChild(checkIcon);

        }


        // Avatar

        const avatar = document.createElement("span");

        avatar.className = "admin-picker-avatar";

        avatar.textContent = (
            user.name || user.username
        ).charAt(0).toUpperCase();


        // User Information

        const info = document.createElement("span");

        info.className = "admin-picker-user-info";


        const name = document.createElement("strong");

        name.textContent = user.name;


        const username = document.createElement("small");

        username.textContent =
            `@${user.username} · #${id}`;


        const email = document.createElement("small");

        email.textContent =
            user.email || "لا يوجد بريد إلكتروني";


        info.append(
            name,
            username,
            email
        );


        // User Role

        const role = document.createElement("span");

        role.className = "admin-status gold";

        role.textContent = user.role_label;


        button.append(
            check,
            avatar,
            info,
            role
        );


        // Toggle Selection

        button.addEventListener("click", () => {

            if (selectedUsers.has(id)) {

                selectedUsers.delete(id);

            } else {

                selectedUsers.set(
                    id,
                    user
                );

            }

            updateSelection();

            // Restore keyboard focus

            const updatedButton = Array.from(
                results.querySelectorAll(
                    "[data-user-id]"
                )
            ).find(
                item => item.dataset.userId === id
            );

            updatedButton?.focus();

        });


        return button;

    }


    // ==========================================
    // RENDER SEARCH RESULTS
    // ==========================================

    function renderResults() {

        const fragment = document.createDocumentFragment();

        visibleUsers.forEach((user) => {

            fragment.appendChild(
                createResult(user)
            );

        });

        results.replaceChildren(fragment);

    }


    // ==========================================
    // UPDATE SELECTION
    // ==========================================

    function updateSelection() {

        renderSelectedUsers();

        renderResults();

        invalidatePreview();

    }


    // ==========================================
    // FETCH SEARCH RESULTS
    // ==========================================

    async function searchUsers(page = 1) {

        const query = normalizeQuery(
            searchInput.value
        );


        controller?.abort();

        const version = ++requestVersion;

        loadMore.hidden = true;


        // Reset Results for New Search

        if (page === 1) {

            currentPage = 1;

            visibleUsers = [];

            renderResults();

        }


        // Validate Audience

        if (!isIndividualAudience()) {

            return;

        }


        // Validate Search

        if (!isValidSearch(query)) {

            showSearchHint();

            return;

        }


        // Initialize Request

        controller = new AbortController();

        loadMore.disabled = true;

        showState(
            "جاري البحث...",
            "bi-arrow-repeat"
        );


        try {

            const url = new URL(
                searchUrl,
                window.location.origin
            );


            // Search Parameters

            url.searchParams.set(
                "q",
                query
            );

            url.searchParams.set(
                "role",
                selectedRole
            );

            url.searchParams.set(
                "page",
                String(page)
            );


            // AJAX Request

            const response = await fetch(url, {

                method: "GET",

                headers: {
                    "Accept": "application/json",
                },

                signal: controller.signal,

                credentials: "same-origin",

                cache: "no-store",

            });


            // Authentication Errors

            if (
                response.status === 401 ||
                response.status === 403 ||
                response.redirected
            ) {

                if (version !== requestVersion) return;

                showState(
                    "انتهت الجلسة أو لا تملك صلاحية البحث. أعد تسجيل الدخول.",
                    "bi-shield-exclamation"
                );

                return;

            }


            // Request Error

            if (!response.ok) {

                throw new Error("Search failed");

            }


            // Parse Response

            const data = await response.json();


            // Ignore Outdated Responses

            if (version !== requestVersion) return;


            // Validate Response Data

            if (!Array.isArray(data.results)) {

                throw new Error("Invalid search response");

            }


            currentPage = data.page;

            state.hidden = true;


            // No Results

            if (!data.results.length && page === 1) {

                showState(
                    "لا يوجد مستخدم مطابق للبحث.",
                    "bi-person-x"
                );

                return;

            }


            // Prevent Duplicate Search Results

            const existingIds = new Set(

                visibleUsers.map(
                    user => String(user.id)
                )

            );


            data.results.forEach((user) => {

                const id = String(user.id);

                if (!existingIds.has(id)) {

                    visibleUsers.push(user);

                    existingIds.add(id);

                }

            });


            // Render Results

            renderResults();


            // Pagination

            loadMore.hidden = !data.has_more;


        } catch (error) {

            if (
                error.name === "AbortError"
                || version !== requestVersion
            ) {

                return;

            }


            showState(
                "تعذر البحث. تحقق من الاتصال وحاول مرة أخرى.",
                "bi-exclamation-circle"
            );


            // Retry Search

            const retry = document.createElement("button");

            retry.type = "button";

            retry.className = "admin-btn secondary";

            retry.textContent = "إعادة المحاولة";

            retry.addEventListener("click", () => {

                searchUsers(page);

            });

            state.appendChild(retry);


        } finally {

            if (version === requestVersion) {

                loadMore.disabled = false;

            }

        }

    }


    // ==========================================
    // SEARCH INPUT
    // ==========================================

    searchInput.addEventListener("input", () => {

        cancelSearch();

        visibleUsers = [];

        renderResults();


        const query = normalizeQuery(
            searchInput.value
        );


        if (!isValidSearch(query)) {

            showSearchHint();

            return;

        }


        showState(
            "جاري البحث...",
            "bi-arrow-repeat"
        );


        // Debounce Search

        debounceTimer = setTimeout(() => {

            searchUsers(1);

        }, 350);

    });


    // ==========================================
    // ROLE FILTERS
    // ==========================================

    roleButtons.forEach((button) => {

        button.addEventListener("click", () => {

            cancelSearch();


            selectedRole =
                button.dataset.pickerRole;


            roleButtons.forEach((item) => {

                const active = item === button;

                item.classList.toggle(
                    "active",
                    active
                );

                item.setAttribute(
                    "aria-pressed",
                    String(active)
                );

            });


            searchUsers(1);

        });

    });


    // ==========================================
    // CLEAR ALL SELECTED USERS
    // ==========================================

    clearAll.addEventListener("click", () => {

        selectedUsers.clear();

        updateSelection();

        searchInput.focus();

    });


    // ==========================================
    // LOAD MORE RESULTS
    // ==========================================

    loadMore.addEventListener("click", () => {

        if (loadMore.disabled) return;

        searchUsers(
            currentPage + 1
        );

    });


    // ==========================================
    // AUDIENCE CHANGE
    // ==========================================

    audienceInputs.forEach((input) => {

        input.addEventListener("change", () => {

            updateAudience();

            invalidatePreview();

            if (isIndividualAudience()) {

                searchInput.focus();

                const query = normalizeQuery(
                    searchInput.value
                );

                if (isValidSearch(query)) {

                    searchUsers(1);

                } else {

                    showSearchHint();

                }

            }

        });

    });


    // ==========================================
    // SEARCH KEYBOARD NAVIGATION
    // ==========================================

    searchInput.addEventListener("keydown", (event) => {

        // Prevent Enter From Submitting Broadcast

        if (event.key === "Enter") {

            event.preventDefault();

            cancelSearch();

            searchUsers(1);

        }


        // Move Focus to First Result

        if (event.key === "ArrowDown") {

            const firstResult = results.querySelector(
                ".admin-picker-result"
            );

            if (firstResult) {

                event.preventDefault();

                firstResult.focus();

            }

        }

    });


    results.addEventListener("keydown", (event) => {

        const buttons = Array.from(
            results.querySelectorAll(
                ".admin-picker-result"
            )
        );

        const currentIndex = buttons.indexOf(
            document.activeElement
        );

        if (currentIndex === -1) return;


        // Next Result

        if (event.key === "ArrowDown") {

            event.preventDefault();

            buttons[currentIndex + 1]?.focus();

        }


        // Previous Result

        if (event.key === "ArrowUp") {

            event.preventDefault();

            if (currentIndex === 0) {

                searchInput.focus();

            } else {

                buttons[currentIndex - 1]?.focus();

            }

        }


        // Return to Search

        if (event.key === "Escape") {

            event.preventDefault();

            searchInput.focus();

        }

    });


    // ==========================================
    // INVALIDATE PREVIEW ON FORM CHANGES
    // ==========================================

    if (form) {

        const fields = form.querySelectorAll(

            '[name="title"], ' +
            '[name="message"], ' +
            '[name="notification_type"]'

        );

        fields.forEach((field) => {

            field.addEventListener(
                "input",
                invalidatePreview
            );

            field.addEventListener(
                "change",
                invalidatePreview
            );

        });

    }


    // ==========================================
    // INITIALIZE USER PICKER
    // ==========================================

    renderSelectedUsers();

    updateAudience();

    showSearchHint();

});