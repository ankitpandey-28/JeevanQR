/**
 * WhatsApp numbers
 * wa.me links need the full international number: digits only, starting with 91.
 * Stored contact numbers are never changed; they are converted only for the link.
 */

(function () {
  'use strict';

  /**
   * Convert an Indian mobile number to the form wa.me expects
   * @param {string} phone - e.g. 9876543210, 09876543210, 919876543210 or +91 98765-43210
   * @returns {string} e.g. 919876543210
   * @throws {Error} If it is not an Indian mobile number
   */
  function toWhatsAppNumber(phone) {
    const text = String(phone ?? '').trim();
    if (/^\+?[0-9()\-\s]+$/.test(text)) {
      const digits = text.replace(/\D/g, '');
      // Indian mobile numbers have 10 digits and start with 6-9
      const match = text.startsWith('+')
        ? digits.match(/^91([6-9]\d{9})$/)
        : digits.match(/^(?:91|0)?([6-9]\d{9})$/);
      if (match) return '91' + match[1];
    }
    // The number itself is left out: the scan page never shows contact numbers
    throw new Error('Not a valid Indian mobile number for WhatsApp. WhatsApp के लिए सही भारतीय मोबाइल नंबर नहीं है।');
  }

  /**
   * Split contacts into those WhatsApp can open and those it cannot, so that
   * one bad number does not stop the others from being alerted
   * @param {Array} contacts - Contacts with a name and phone
   * @param {boolean} requireOne - Throw if none of the contacts can be used
   * @returns {{ready: Array, failed: Array}}
   */
  function prepareWhatsAppContacts(contacts, requireOne = true) {
    const ready = [];
    const failed = [];
    contacts.filter(contact => contact.phone).forEach(contact => {
      try {
        ready.push({ name: contact.name, number: toWhatsAppNumber(contact.phone) });
      } catch (error) {
        failed.push({ contact: contact.name, method: 'WhatsApp', status: 'failed', error: error.message });
      }
    });
    if (requireOne && ready.length === 0 && failed.length > 0) {
      throw new Error(failed.map(result => `${result.contact}: ${result.error}`).join(' '));
    }
    return { ready, failed };
  }

  // Export for use in other files
  window.toWhatsAppNumber = toWhatsAppNumber;
  window.prepareWhatsAppContacts = prepareWhatsAppContacts;
})();
