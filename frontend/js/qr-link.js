/**
 * The code of a QR: where it is in a link, and how it goes to the server.
 *
 * New links are /scan#CODE. Browsers never send the part after # to a server, so
 * the code reaches no access log. Printed links such as /scan/CODE keep working.
 * The code itself goes to the server only inside a request, never in an address.
 */

(function () {
  'use strict';

  const CODE = /^[A-Za-z0-9._=+-]{1,4096}$/;

  /**
   * @param {string} link - A scan link, a link of the QR page, or only the code
   * @returns {string} The code, or '' if there is none that could be valid
   */
  function parse(link) {
    const found = link.match(/\/scan\/([^/?#]+)/) // printed before the change
      || link.match(/[?&]token=([^&#]+)/)
      || link.match(/#([^?&#/]+)/);
    // Without any of these it is either the code alone or a link without a code
    const text = found ? found[1] : link;
    try {
      const code = decodeURIComponent(text).trim();
      return CODE.test(code) ? code : '';
    } catch (e) {
      return '';
    }
  }

  function current() {
    const { pathname = '', search = '', hash = '' } = window.location;
    return parse(pathname + search + hash);
  }

  /**
   * After a change behind # the browser keeps the page, and with it the details of
   * the person before. So load it again.
   */
  function reloadOnChange() {
    const shown = current();
    window.addEventListener('hashchange', () => {
      if (current() !== shown) window.location.reload();
    });
  }

  function post(path, code, body = {}, options = {}) {
    return fetch((window.API_BASE || '') + path, {
      ...options,
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...options.headers },
      body: JSON.stringify({ ...body, token: code })
    });
  }

  window.QRLink = { parse, current, reloadOnChange, post };
})();
