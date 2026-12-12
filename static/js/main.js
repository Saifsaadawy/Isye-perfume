/* ISYE - site-wide behavior: mobile menu, search filter, reveal, image fallback. */
(function () {
  'use strict';

  /* Mobile navigation */
  var header = document.querySelector('.site-header');
  var toggle = document.querySelector('.nav-toggle');
  function setMenu(open) {
    header.classList.toggle('nav-open', open);
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
  }
  if (header && toggle) {
    toggle.addEventListener('click', function () {
      setMenu(!header.classList.contains('nav-open'));
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && header.classList.contains('nav-open')) {
        setMenu(false);
        toggle.focus();
      }
    });
    header.querySelectorAll('.site-nav a').forEach(function (link) {
      link.addEventListener('click', function () { setMenu(false); });
    });
  }

  /* Search: filters the cards already on the page */
  var search = document.querySelector('[data-search]');
  var grid = document.querySelector('[data-grid]');
  if (search && grid) {
    var cards = Array.prototype.slice.call(grid.querySelectorAll('.card'));
    var count = document.querySelector('[data-count]');
    var empty = document.querySelector('[data-empty]');
    search.addEventListener('input', function () {
      var q = search.value.trim().toLowerCase();
      var shown = 0;
      cards.forEach(function (card) {
        var match = card.getAttribute('data-name').indexOf(q) !== -1;
        card.hidden = !match;
        if (match) { shown += 1; }
      });
      if (count) { count.textContent = shown; }
      if (empty) { empty.hidden = shown !== 0; }
    });
  }

  /* Fade-in for section headings and text blocks */
  var items = document.querySelectorAll('.reveal');
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('in');
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.15 });
    items.forEach(function (el) { io.observe(el); });
  } else {
    items.forEach(function (el) { el.classList.add('in'); });
  }

  /* Missing image -> placeholder */
  var fallback = document.querySelector('link[rel="icon"]').href.replace('favicon.svg', 'placeholder.svg');
  function useFallback(img) {
    if (img.getAttribute('data-fallback')) { return; }
    img.setAttribute('data-fallback', '1');
    img.src = fallback;
  }
  document.querySelectorAll('.card-media img, .product-media img').forEach(function (img) {
    img.addEventListener('error', function () { useFallback(img); });
    if (img.complete && img.naturalWidth === 0) { useFallback(img); }
  });
})();
