(() => {
    const form = document.querySelector("[data-ai-accept]");
    if (!form) return;
    const choices = [...form.querySelectorAll("[data-ai-choice]")];
    const budget = Number(form.dataset.budgetCents);
    const button = form.querySelector("[data-ai-submit]");
    const warning = form.querySelector("[data-ai-warning]");
    const remaining = document.querySelector("[data-ai-remaining]");
    const totalDisplay = document.querySelector("[data-ai-total]");
    const money = cents => new Intl.NumberFormat("en-US", {minimumFractionDigits:2, maximumFractionDigits:2}).format(cents/100) + " ر.س";
    function update() {
        const total = choices.reduce((sum, choice) => sum + Number(choice.selectedOptions[0]?.dataset.cents || 0), 0);
        const venue = form.querySelector("[data-ai-venue]");
        const noVenue = form.querySelector("[data-ai-missing-venue]") || (venue && !venue.value);
        const empty = !choices.some(choice => choice.value);
        const msg = total > budget ? "الاختيارات تتجاوز الميزانية." :
            noVenue ? "اختر قاعة أو أعد التخطيط بموقع خاص." :
            empty ? "اختر خدمة واحدة على الأقل." : "";
        totalDisplay.textContent = money(total);
        remaining.textContent = money(budget-total);
        remaining.classList.toggle("ym-ai-over", total > budget);
        warning.hidden = !msg;
        warning.textContent = msg;
        button.disabled = Boolean(msg);
        return !msg;
    }
    choices.forEach(choice => choice.addEventListener("change", update));
    form.addEventListener("submit", event => {
        if (!update()) { event.preventDefault(); return; }
        button.disabled = true;
        button.textContent = "جاري حفظ الخطة...";
    });
    update();
})();
