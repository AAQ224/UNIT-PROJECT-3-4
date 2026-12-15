document.addEventListener("DOMContentLoaded", () => {

    const notification = document.getElementById(
        "public-notification"
    );

    const toggle = document.getElementById(
        "public-notification-toggle"
    );

    const dropdown = document.getElementById(
        "public-notification-dropdown"
    );

    const closeButton = document.getElementById(
        "public-notification-close"
    );

    const navbar = document.querySelector(".navbar");

    const menuToggle = document.getElementById(
        "menu-toggle"
    );

    const navLinks = document.getElementById(
        "nav-links"
    );

    if (!notification || !toggle || !dropdown) {
        return;
    }

    // ==========================================
    // CHECK DROPDOWN STATE
    // ==========================================

    function isOpen() {

        return !dropdown.hidden;

    }

    // ==========================================
    // POSITION DROPDOWN
    // ==========================================

    function updatePosition() {

        if (!navbar) {
            return;
        }

        const navbarRect = navbar.getBoundingClientRect();

        dropdown.style.setProperty(
            "--public-notification-top",
            `${navbarRect.bottom + 10}px`
        );

        dropdown.style.removeProperty("transform");

        if (window.innerWidth <= 600) {
            return;
        }

        const rect = dropdown.getBoundingClientRect();

        const margin = 12;

        let offset = 0;

        if (rect.left < margin) {

            offset = margin - rect.left;

        } else if (rect.right > window.innerWidth - margin) {

            offset = window.innerWidth - margin - rect.right;

        }

        if (offset !== 0) {

            dropdown.style.transform =
                `translateX(${offset}px)`;

        }

    }

    // ==========================================
    // OPEN DROPDOWN
    // ==========================================

    function openDropdown() {

        if (navLinks && menuToggle) {

            navLinks.classList.remove("is-open");

            menuToggle.setAttribute(
                "aria-expanded",
                "false"
            );

        }

        dropdown.hidden = false;

        toggle.setAttribute(
            "aria-expanded",
            "true"
        );

        updatePosition();

    }

    // ==========================================
    // CLOSE DROPDOWN
    // ==========================================

    function closeDropdown(restoreFocus = false) {

        if (!isOpen()) {
            return;
        }

        dropdown.hidden = true;

        toggle.setAttribute(
            "aria-expanded",
            "false"
        );

        if (restoreFocus) {

            toggle.focus();

        }

    }

    // ==========================================
    // TOGGLE BUTTON
    // ==========================================

    toggle.addEventListener("click", () => {

        if (isOpen()) {

            closeDropdown();

        } else {

            openDropdown();

        }

    });

    // ==========================================
    // CLOSE BUTTON
    // ==========================================

    if (closeButton) {

        closeButton.addEventListener("click", () => {

            closeDropdown(true);

        });

    }

    // ==========================================
    // CLOSE ON OUTSIDE CLICK
    // ==========================================

    document.addEventListener("click", event => {

        if (!isOpen()) {
            return;
        }

        if (!notification.contains(event.target)) {

            closeDropdown();

        }

    });

    // ==========================================
    // KEYBOARD ACCESSIBILITY
    // ==========================================

    document.addEventListener("keydown", event => {

        if (event.key === "Escape" && isOpen()) {

            closeDropdown(
                notification.contains(
                    document.activeElement
                )
            );

        }

    });

    toggle.addEventListener("keydown", event => {

        if (event.key !== "ArrowDown") {
            return;
        }

        event.preventDefault();

        if (!isOpen()) {

            openDropdown();

        }

        const firstControl = dropdown.querySelector(
            ".public-notification-item, " +
            ".public-notification-footer a"
        );

        if (firstControl) {

            firstControl.focus();

        }

    });

    // ==========================================
    // CLOSE WHEN FOCUS LEAVES
    // ==========================================

    notification.addEventListener("focusout", event => {

        if (!isOpen() || !event.relatedTarget) {
            return;
        }

        if (!notification.contains(event.relatedTarget)) {

            closeDropdown();

        }

    });

    // ==========================================
    // MOBILE MENU
    // ==========================================

    if (menuToggle) {

        menuToggle.addEventListener("click", () => {

            closeDropdown();

        });

    }

    // ==========================================
    // RESPONSIVE POSITION
    // ==========================================

    window.addEventListener("resize", () => {

        if (isOpen()) {

            updatePosition();

        }

    });

});