'use strict';
(() => {
    const form = document.querySelector('[data-email-action]');
    if (!form) return;
    const status = form.querySelector('[data-link-status]');
    const token = new URLSearchParams(location.hash.slice(1)).get('token');
    if (!token || token.length > 2048) {
        status.textContent = 'رمز الرابط غير موجود. افتح الرابط الأصلي من البريد الإلكتروني.';
        return;
    }
    form.elements.token.value = token;
    form.querySelector('button[type=submit]').disabled = false;
    status.textContent = '';
    // Keep the token out of address-bar copies, history and referrers.
    try { history.replaceState(null, '', location.pathname); } catch (_) {}
})();
