(() => {
    "use strict";
    const form = document.getElementById("dv-form");
    if (!form) return;
    const radios = [...form.querySelectorAll('input[name="venue_id"]')];
    const field = document.getElementById("dv-quantity-field");
    const quantity = document.getElementById("venue-quantity");
    const label = document.getElementById("dv-quantity-label");
    const name = document.getElementById("dv-venue-name");
    const venueTotal = document.getElementById("dv-venue-total");
    const grandTotal = document.getElementById("dv-grand-total");
    const formatter = new Intl.NumberFormat("ar-SA", { numberingSystem: "latn", maximumFractionDigits: 0 });
    const money = cents => formatter.format(cents / 100n) + "." + String(cents % 100n).padStart(2, "0") + " ر.س";

    function update(reset = false) {
        const chosen = radios.find(radio => radio.checked);
        const kind = chosen?.dataset.kind;
        const manual = kind === "hour" || kind === "item";
        if (field) {
            field.hidden = !manual;
            quantity.disabled = !manual;
            quantity.required = manual;
            if (manual) {
                label.textContent = kind === "hour" ? "عدد الساعات" : "عدد القطع";
                quantity.max = chosen.dataset.limit;
                if (reset) quantity.value = "1";
            }
        }
        if (!chosen) return;
        name.textContent = chosen.dataset.name;
        let count = 1;
        if (kind === "guest") count = Number(form.dataset.guests);
        if (manual) {
            count = quantity.valueAsNumber;
            if (!quantity.validity.valid || !Number.isSafeInteger(count) || count < 1) {
                venueTotal.textContent = "أدخل كمية صحيحة";
                grandTotal.textContent = "—";
                return;
            }
        }
        const cents = BigInt(chosen.dataset.cents) * BigInt(count);
        venueTotal.textContent = money(cents);
        grandTotal.textContent = money(cents + BigInt(form.dataset.serviceCents));
    }
    radios.forEach(radio => radio.addEventListener("change", () => update(true)));
    quantity?.addEventListener("input", () => update());
    update();
})();
