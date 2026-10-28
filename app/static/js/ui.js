/* MoneyMates – kleine UI-Helfer ohne Framework: Theme-Umschalter, Kopieren, Passwort anzeigen. */
(function () {
  'use strict';

  var STORAGE_KEY = 'mm-theme';
  var root = document.documentElement;

  function storedTheme() {
    try { return localStorage.getItem(STORAGE_KEY); } catch (e) { return null; }
  }

  function applyTheme(theme) {
    root.setAttribute('data-bs-theme', theme);
    document.querySelectorAll('[data-theme-toggle]').forEach(function (button) {
      var dark = theme === 'dark';
      button.setAttribute('aria-pressed', dark ? 'true' : 'false');
      button.setAttribute('aria-label', dark ? 'Hellen Modus aktivieren' : 'Dunklen Modus aktivieren');
      button.setAttribute('title', dark ? 'Hellen Modus aktivieren' : 'Dunklen Modus aktivieren');
      var icon = button.querySelector('.bi');
      if (icon) icon.className = 'bi ' + (dark ? 'bi-sun' : 'bi-moon-stars');
    });
  }

  applyTheme(root.getAttribute('data-bs-theme') || 'light');

  document.addEventListener('click', function (event) {
    var toggle = event.target.closest('[data-theme-toggle]');
    if (toggle) {
      var next = root.getAttribute('data-bs-theme') === 'dark' ? 'light' : 'dark';
      applyTheme(next);
      try { localStorage.setItem(STORAGE_KEY, next); } catch (e) { /* Auswahl gilt dann nur für diese Seite */ }
      document.dispatchEvent(new CustomEvent('mm-theme-change', { detail: { theme: next } }));
      return;
    }

    var copy = event.target.closest('[data-copy]');
    if (copy) {
      var text = copy.getAttribute('data-copy');
      var label = copy.querySelector('[data-copy-label]');
      var done = function () {
        if (!label) return;
        var original = label.textContent;
        label.textContent = 'Kopiert';
        copy.classList.add('btn-success');
        setTimeout(function () { label.textContent = original; copy.classList.remove('btn-success'); }, 1600);
      };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(done, function () {});
      } else {
        var input = document.createElement('textarea');
        input.value = text; input.setAttribute('readonly', ''); input.style.position = 'absolute'; input.style.left = '-9999px';
        document.body.appendChild(input); input.select();
        try { document.execCommand('copy'); done(); } catch (e) { /* ignorieren */ }
        input.remove();
      }
      return;
    }

    var reveal = event.target.closest('[data-toggle-password]');
    if (reveal) {
      var field = document.getElementById(reveal.getAttribute('data-toggle-password'));
      if (!field) return;
      var show = field.type === 'password';
      field.type = show ? 'text' : 'password';
      reveal.setAttribute('aria-pressed', show ? 'true' : 'false');
      reveal.setAttribute('aria-label', show ? 'Passwort verbergen' : 'Passwort anzeigen');
      var eye = reveal.querySelector('.bi');
      if (eye) eye.className = 'bi ' + (show ? 'bi-eye-slash' : 'bi-eye');
    }
  });
})();
