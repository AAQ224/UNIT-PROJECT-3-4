document.addEventListener("DOMContentLoaded", () => {

    const root = document.documentElement;
    const toggle = document.getElementById("theme-toggle");
    const icon = document.getElementById("theme-icon");

    function updateIcon() {

        const isDark = root.dataset.theme === "dark";

        if (icon) {
            icon.className = isDark
                ? "bi bi-sun"
                : "bi bi-moon-stars";
        }

        if (toggle) {
            toggle.setAttribute(
                "aria-label",
                isDark
                    ? "تفعيل الوضع النهاري"
                    : "تفعيل الوضع الليلي"
            );
        }
    }

    updateIcon();

    toggle?.addEventListener("click", () => {

        const newTheme = root.dataset.theme === "dark"
            ? "light"
            : "dark";

        root.dataset.theme = newTheme;

        try {
            localStorage.setItem("yemnak-theme", newTheme);
        } catch (error) {
            // Theme still works without localStorage.
        }

        updateIcon();

    });

});