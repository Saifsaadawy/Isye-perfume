/* ISYE - product page: size selection, live price, WhatsApp link. */
(function () {
  'use strict';

  var dataEl = document.getElementById('product-data');
  var buy = document.getElementById('buy-now');
  var priceValue = document.getElementById('price-value');
  var priceSize = document.getElementById('price-size');
  var buttons = Array.prototype.slice.call(document.querySelectorAll('.size-btn'));
  if (!dataEl || !buy || !priceValue || !priceSize || !buttons.length) { return; }

  var product = JSON.parse(dataEl.textContent);

  function formatPrice(size) {
    return product.currency + ' ' + product.prices[size];
  }

  function buildMessage(size) {
    return 'Hello ISYE! I would like to order:\n\n' +
      'Perfume: ' + product.name + '\n' +
      'Size: ' + size + 'ml\n' +
      'Price: ' + formatPrice(size) + '\n\n' +
      'Please confirm availability.';
  }

  function whatsappUrl(size) {
    return 'https://wa.me/' + product.whatsappNumber + '?text=' + encodeURIComponent(buildMessage(size));
  }

  function select(size) {
    buttons.forEach(function (btn) {
      btn.setAttribute('aria-pressed', String(btn.getAttribute('data-size') === size));
    });
    priceSize.textContent = size + 'ml';
    priceValue.textContent = formatPrice(size);
    buy.setAttribute('href', whatsappUrl(size));
  }

  buttons.forEach(function (btn) {
    btn.addEventListener('click', function () { select(btn.getAttribute('data-size')); });
  });

  select('30'); /* default size */
})();
