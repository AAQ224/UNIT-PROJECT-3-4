document.addEventListener("DOMContentLoaded", () => {

    const body = document.body;
    const root = document.documentElement;

    const menuToggle = document.getElementById(
        "admin-menu-toggle"
    );

    const overlay = document.getElementById(
        "admin-overlay"
    );

    const themeToggle = document.getElementById(
        "admin-theme-toggle"
    );

    const themeIcon = document.getElementById(
        "admin-theme-icon"
    );

    const mobile = window.matchMedia(
        "(max-width: 768px)"
    );

    const sidebarKey = body.classList.contains("provider-body")
        ? "yemnak-provider-sidebar" : "yemnak-admin-sidebar";
    const readPreference = key => { try { return localStorage.getItem(key); } catch (_) { return null; } };
    const savePreference = (key, value) => { try { localStorage.setItem(key, value); } catch (_) {} };

    // Sidebar

    function closeSidebar() {

        body.classList.remove("sidebar-open");

        menuToggle?.setAttribute(
            "aria-expanded",
            "false"
        );

    }

    function updateSidebar() {

        if (mobile.matches) {

            body.classList.remove(
                "sidebar-collapsed"
            );

            closeSidebar();

        } else {

            body.classList.remove("sidebar-open");

            const collapsed =
                readPreference(sidebarKey) === "collapsed";

            body.classList.toggle(
                "sidebar-collapsed",
                collapsed
            );

            menuToggle?.setAttribute(
                "aria-expanded",
                String(!collapsed)
            );
        }

    }

    updateSidebar();

    menuToggle?.addEventListener("click", () => {

        if (mobile.matches) {

            const opened = body.classList.toggle(
                "sidebar-open"
            );

            menuToggle.setAttribute(
                "aria-expanded",
                String(opened)
            );

        } else {

            const collapsed = body.classList.toggle(
                "sidebar-collapsed"
            );

            savePreference(
                sidebarKey,
                collapsed ? "collapsed" : "expanded"
            );

            menuToggle.setAttribute(
                "aria-expanded",
                String(!collapsed)
            );

        }

    });

    overlay?.addEventListener(
        "click",
        closeSidebar
    );

    mobile.addEventListener(
        "change",
        updateSidebar
    );

    document.addEventListener("keydown", (event) => {

        if (
            event.key === "Escape" &&
            body.classList.contains("sidebar-open")
        ) {

            closeSidebar();

            menuToggle?.focus();

        }

    });

    // Light / Dark theme

    function updateThemeIcon() {

        const dark = root.dataset.theme === "dark";

        if (themeIcon) {

            themeIcon.className = dark
                ? "bi bi-sun"
                : "bi bi-moon-stars";

        }

        themeToggle?.setAttribute(
            "aria-label",
            dark
                ? "تفعيل الوضع النهاري"
                : "تفعيل الوضع الليلي"
        );

    }

    updateThemeIcon();

    themeToggle?.addEventListener("click", () => {

        const newTheme =
            root.dataset.theme === "dark"
                ? "light"
                : "dark";

        root.dataset.theme = newTheme;

        savePreference(
            "yemnak-theme",
            newTheme
        );

        updateThemeIcon();

    });

});

/* Account Management Dialogs */

document.addEventListener("DOMContentLoaded", () => {

    const triggers = document.querySelectorAll(
        "[data-open-dialog]"
    );

    triggers.forEach((trigger) => {

        trigger.addEventListener("click", () => {

            const dialogId =
                trigger.dataset.openDialog;

            const dialog =
                document.getElementById(dialogId);

            if (
                dialog instanceof HTMLDialogElement
                && !dialog.open
            ) {
                dialog.showModal();
            }

        });

    });

    document.querySelectorAll(
        ".admin-dialog"
    ).forEach((dialog) => {

        dialog.addEventListener("click", (event) => {

            if (event.target === dialog) {

                const rect =
                    dialog.getBoundingClientRect();

                const outside =
                    event.clientX < rect.left ||
                    event.clientX > rect.right ||
                    event.clientY < rect.top ||
                    event.clientY > rect.bottom;

                if (outside) {
                    dialog.close();
                }

            }

        });

    });

});

/* =========================================
   NOTIFICATION DROPDOWN
========================================= */

document.addEventListener("DOMContentLoaded", () => {

    const wrapper = document.getElementById(
        "admin-notification-wrapper"
    );

    const toggle = document.getElementById(
        "admin-notification-toggle"
    );

    const dropdown = document.getElementById(
        "admin-notification-dropdown"
    );

    if (!wrapper || !toggle || !dropdown) {

        return;

    }

    function openNotifications() {

        dropdown.hidden = false;

        toggle.setAttribute(
            "aria-expanded",
            "true"
        );

    }

    function closeNotifications() {

        dropdown.hidden = true;

        toggle.setAttribute(
            "aria-expanded",
            "false"
        );

    }

    toggle.addEventListener("click", () => {

        if (dropdown.hidden) {

            openNotifications();

        } else {

            closeNotifications();

        }

    });

    // Close when clicking outside

    document.addEventListener("click", (event) => {

        if (!wrapper.contains(event.target)) {

            closeNotifications();

        }

    });

    // Close with Escape

    document.addEventListener("keydown", (event) => {

        if (
            event.key === "Escape"
            && !dropdown.hidden
        ) {

            closeNotifications();

            toggle.focus();

        }

    });

});

/* =========================================
   NOTIFICATION BROADCAST FORM
========================================= */

document.addEventListener("DOMContentLoaded", () => {

    const audienceInputs = document.querySelectorAll(
        'input[name="audience"]'
    );

    const targetField = document.getElementById(
        "broadcast-target-user"
    );

    const targetInput = document.getElementById(
        "id_target_user"
    );

    function updateTargetUser() {

        const selected = document.querySelector(
            'input[name="audience"]:checked'
        );

        const individual =
            selected?.value === "individual";

        if (targetField) {

            targetField.hidden = !individual;

        }

        if (targetInput) {

            targetInput.disabled = !individual;

        }

    }

    audienceInputs.forEach((input) => {

        input.addEventListener(
            "change",
            updateTargetUser
        );

    });

    updateTargetUser();


    // Close Dialogs

    document.querySelectorAll(
        "[data-close-dialog]"
    ).forEach((button) => {

        button.addEventListener("click", () => {

            button.closest("dialog")?.close();

        });

    });

});