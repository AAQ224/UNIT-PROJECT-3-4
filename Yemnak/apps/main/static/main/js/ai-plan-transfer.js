(() => {
    function bind() {
        const form = document.querySelector("[data-ai-accept]");
        if (!form || form.dataset.aiBound) return;
        form.dataset.aiBound = "1";
        const choices = [...form.querySelectorAll("[data-ai-choice]")];
        const budget = Number(form.dataset.budgetCents);
        const button = form.querySelector("[data-ai-submit]");
        const warning = form.querySelector("[data-ai-warning]");
        const remaining = document.querySelector("[data-ai-remaining]");
        const totalDisplay = document.querySelector("[data-ai-total]");
        const money = cents => new Intl.NumberFormat("en-US", {minimumFractionDigits:2, maximumFractionDigits:2}).format(cents/100) + " ر.س";
        const cost = choice => Number(choice.selectedOptions[0]?.dataset.cents || 0);
        const totalCost = () => choices.reduce((sum, choice) => sum + cost(choice), 0);
        const refreshers = [];
        function update() {
            const total = totalCost();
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
            refreshers.forEach(refresh => refresh(total));
            return !msg;
        }
        choices.forEach(choice => {
            choice.addEventListener("change", update);
            const group = choice.closest(".ym-ai-option-picker");
            const dialog = group?.querySelector("[data-ai-dialog]");
            const summary = group?.querySelector("[data-ai-picked]");
            if (!dialog || !summary || typeof dialog.showModal !== "function") return;
            const open = summary.querySelector("[data-ai-open]");
            const media = summary.querySelector("[data-ai-picked-media]");
            const fallback = media.firstElementChild.cloneNode(true);
            const cards = [...dialog.querySelectorAll("[data-ai-card]")];
            const optionCosts = new Map([...choice.options].map(o => [o.value, Number(o.dataset.cents || 0)]));
            function refresh(total) {
                const current = cards.find(card => card.dataset.id === choice.value);
                const text = (key, value) => { summary.querySelector(key).textContent = value; };
                text("[data-ai-picked-name]", current?.querySelector("[data-ai-card-name]").textContent || (choice.required ? "لم يتم اختيار موقع" : "لم يتم اختيار خدمة"));
                text("[data-ai-picked-provider]", current?.querySelector("[data-ai-card-provider]").textContent || "");
                text("[data-ai-picked-price]", current ? money(cost(choice)) : "");
                text("[data-ai-open-label]", current ? "تغيير الخدمة" : "اختر خدمة");
                if (summary.dataset.shownId !== choice.value) {
                    const img = current?.querySelector("img");
                    const visual = img ? img.cloneNode(true) : fallback.cloneNode(true);
                    if (img) visual.loading = "eager";
                    media.replaceChildren(visual);
                    summary.dataset.shownId = choice.value;
                }
                dialog.querySelector("[data-ai-dialog-remaining]").textContent = money(budget-total);
                cards.forEach(card => {
                    const selected = card.dataset.id === choice.value;
                    const delta = optionCosts.get(card.dataset.id) - cost(choice);
                    const after = budget-total-delta;
                    const change = card.querySelector("[data-ai-delta]");
                    change.textContent = (selected ? "ضمن خطتك الحالية" : delta === 0 ? "نفس التكلفة" : delta > 0 ? "+" + money(delta) : "توفير " + money(-delta)) +
                        (after < 0 ? " · تتجاوز الميزانية بـ " + money(-after) : "");
                    change.classList.toggle("ym-ai-over", after < 0);
                    card.classList.toggle("is-selected", selected);
                    const control = card.querySelector("[data-ai-select]");
                    control.setAttribute("aria-pressed", String(selected));
                    control.textContent = selected ? "مختارة حالياً" : "اختيار الخدمة";
                });
            }
            refreshers.push(refresh);
            open.addEventListener("click", () => {
                refresh(totalCost());
                if (!dialog.open) dialog.showModal();
            });
            dialog.addEventListener("click", event => {
                if (event.target === dialog || event.target.closest("[data-ai-close]")) { dialog.close(); return; }
                const select = event.target.closest("[data-ai-select]");
                if (!select) return;
                const value = select.dataset.aiSelect;
                if (!optionCosts.has(value) || (choice.required && !value)) return;
                choice.value = value;
                choice.dispatchEvent(new Event("change", {bubbles:true}));
                dialog.close();
            });
            dialog.addEventListener("close", () => open.focus({preventScroll:true}));
            choice.hidden = true;
            group.querySelector(".ym-ai-fallback-label").hidden = true;
            summary.hidden = false;
        });
        form.addEventListener("submit", event => {
            if (!update()) { event.preventDefault(); return; }
            button.disabled = true;
            button.textContent = "جاري حفظ الخطة...";
        });
        update();
    }
    bind();
    document.addEventListener("ym:updated", bind);
})();
