document.addEventListener("DOMContentLoaded", () => {

    const navbar = document.getElementById("navbar");
    const menuToggle = document.getElementById("menu-toggle");
    const navLinks = document.getElementById("nav-links");

    if (!navbar || !menuToggle || !navLinks) {
        return;
    }

    const homeLink = navLinks.querySelector('a[href="/"]');
    const isHomePage = window.location.pathname === "/";

    function closeMenu() {
        navLinks.classList.remove("is-open");
        menuToggle.setAttribute("aria-expanded", "false");
    }

    function setActive(link) {

        navLinks.querySelectorAll("a").forEach(item => {
            item.classList.remove("is-active");
            item.removeAttribute("aria-current");
        });

        if (link) {
            link.classList.add("is-active");
            link.setAttribute("aria-current", "page");
        }

    }

    function onScroll() {

        navbar.classList.toggle("is-scrolled", window.scrollY > 20);

        if (isHomePage && window.scrollY < 200) {
            setActive(homeLink);
        }

    }

    menuToggle.addEventListener("click", () => {

        const isOpen = navLinks.classList.toggle("is-open");

        menuToggle.setAttribute(
            "aria-expanded",
            String(isOpen)
        );

    });

    navLinks.querySelectorAll("a").forEach(link => {

        link.addEventListener("click", closeMenu);

    });

    document.addEventListener("click", event => {

        if (!navbar.contains(event.target)) {
            closeMenu();
        }

    });

    document.addEventListener("keydown", event => {

        if (event.key === "Escape") {
            closeMenu();
        }

    });

    window.addEventListener("resize", () => {

        if (window.innerWidth > 1024) {
            closeMenu();
        }

    });

    window.addEventListener("scroll", onScroll, { passive: true });

    onScroll();

    if (isHomePage && "IntersectionObserver" in window) {

        const sections = new Map();

        navLinks.querySelectorAll('a[href^="/#"]').forEach(link => {

            const id = link.getAttribute("href").slice(2);
            const section = document.getElementById(id);

            if (section) {
                sections.set(section, link);
            }

        });

        const observer = new IntersectionObserver(entries => {

            entries.forEach(entry => {

                if (entry.isIntersecting) {
                    setActive(sections.get(entry.target));
                }

            });

        }, { rootMargin: "-45% 0px -50% 0px" });

        document.querySelectorAll("section[id]").forEach(section => {
            observer.observe(section);
        });

    }

});



