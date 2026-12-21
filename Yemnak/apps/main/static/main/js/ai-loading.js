document.addEventListener('submit', function (event) {
    var form = event.target;
    if (!form.matches || !form.matches('form[data-ym-post]')) {
        return;
    }
    var button = form.querySelector('.ym-ai-submit');
    if (button) {
        button.classList.add('is-loading');
        button.innerHTML = '<span class="ai-spin"></span> جاري تجهيز خطتك...';
    }
});