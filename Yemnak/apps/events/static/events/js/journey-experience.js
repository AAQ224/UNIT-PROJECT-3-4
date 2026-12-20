(() => {
    const form = document.querySelector("[data-venue-form]");
    if (!form) return;
    const privateFields = form.querySelector("[data-venue-private]");
    const platform = form.querySelector("[data-venue-platform]");
    const later = form.querySelector("[data-venue-later]");
    const radios = Array.from(form.querySelectorAll('input[name="venue_choice"]'));
    function sync() {
        const selected = radios.find(radio => radio.checked)?.value;
        const isPrivate = selected === "private";
        privateFields.hidden = !isPrivate;
        privateFields.querySelectorAll("input, textarea, select").forEach(field => {
            field.disabled = !isPrivate;
        });
        platform.hidden = selected !== "platform";
        later.hidden = selected !== "later";
    }
    radios.forEach(radio => radio.addEventListener("change", sync));
    sync();
})();
