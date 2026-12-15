
(function () {
    var select = document.getElementById("id_category");
    var sections = document.querySelectorAll("[data-category-section]");
    var hint = document.querySelector("[data-category-hint]");
    if (!select || !sections.length) { return; }

    function update() {
        sections.forEach(function (section) {
            var active = section.dataset.categorySection === select.value;
            section.hidden = !active;
            section.querySelectorAll("input, select, textarea").forEach(function (el) {
                el.disabled = !active;
            });
        });
        if (hint) { hint.hidden = Boolean(select.value); }
    }

    select.addEventListener("change", update);
    update();
})();
