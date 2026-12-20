document.documentElement.classList.add("js-reveal");

const revealItems = document.querySelectorAll(".reveal");
if (window.location.hash) {
    revealItems.forEach(item => item.classList.add("is-visible"));
}

if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
        (entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("is-visible");
                    observer.unobserve(entry.target);
                }
            });
        },
        { threshold: 0.15 }
    );

    revealItems.forEach((item) => observer.observe(item));
} else {
    revealItems.forEach((item) => item.classList.add("is-visible"));
}

document.querySelectorAll(".occasion-img").forEach((img) => {
    if (img.complete && img.naturalWidth > 0) {
        img.classList.add("is-loaded");
    } else {
        img.addEventListener("load", () => img.classList.add("is-loaded"));
    }
});

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const hasHover = window.matchMedia("(hover: hover)").matches;

if (hasHover && !reduceMotion) {
    document.querySelectorAll(".occasion-card").forEach((card) => {
        card.addEventListener("mousemove", (event) => {
            const rect = card.getBoundingClientRect();
            const x = (event.clientX - rect.left) / rect.width - 0.5;
            const y = (event.clientY - rect.top) / rect.height - 0.5;
            card.style.setProperty("--ry", `${x * 10}deg`);
            card.style.setProperty("--rx", `${-y * 10}deg`);
        });

        card.addEventListener("mouseleave", () => {
            card.style.setProperty("--rx", "0deg");
            card.style.setProperty("--ry", "0deg");
        });
    });
}

const heroBackground = document.querySelector(".hero-background");

if (heroBackground && !reduceMotion) {
    let ticking = false;

    window.addEventListener("scroll", () => {
        if (ticking) {
            return;
        }

        ticking = true;

        window.requestAnimationFrame(() => {
            heroBackground.style.translate = `0 ${window.scrollY * 0.25}px`;
            ticking = false;
        });
    });
}