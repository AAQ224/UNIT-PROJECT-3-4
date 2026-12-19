(() => {
    const form = document.getElementById('direct-form');
    if (!form) return;
    const newFields = document.getElementById('direct-new');
    const privateFields = document.getElementById('direct-private');
    const eventSelect = form.querySelector('[name="event"]');
    function toggle(container, hidden) {
        if (!container) return;
        container.hidden = hidden;
        container.querySelectorAll('input, select, textarea').forEach(field => {
            field.disabled = hidden;
        });
    }
    function sync() {
        const existing = Boolean(eventSelect?.value);
        toggle(newFields, existing);
        const choice = form.querySelector('[name="venue_choice"]:checked')?.value;
        toggle(privateFields, existing || choice !== 'private');
    }
    form.addEventListener('change', sync);
    sync();
})();
