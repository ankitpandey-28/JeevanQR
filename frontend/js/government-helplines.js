/**
 * Government Helplines Page JavaScript
 * Handles adding unlimited government helplines and QR generation
 */

(function () {
  'use strict';

  // DOM Elements
  const helplinesList = document.getElementById('helplinesList');
  const addMoreBtn = document.getElementById('addMoreBtn');
  const backBtn = document.getElementById('backBtn');
  const privacyBtn = document.getElementById('privacyBtn');
  const generateBtn = document.getElementById('generateBtn');
  const messageEl = document.getElementById('message');
  const successEl = document.getElementById('success');
  const qrSection = document.getElementById('qrSection');

  // State
  let userData = {};

  // Common Indian helplines
  const commonHelplines = [
    { name: 'All-in-one Emergency', number: '112' },
    { name: 'Ambulance', number: '108' },
    { name: 'Fire', number: '101' },
    { name: 'Police', number: '100' },
    { name: 'Women Helpline', number: '1091' },
    { name: 'National Highway Helpline', number: '1033' }
  ];

  // API base (can be set by /js/config.js). Leave empty to use relative paths.
  const API_BASE = window.API_BASE || '';

  // Change this together with the text in privacy.html
  const NOTICE_VERSION = '2026-12-27.2';

  /**
   * Show error message
   * @param {string} msg - Error message to display
   */
  function showError(msg) {
    messageEl.textContent = msg;
    messageEl.classList.remove('hidden');
  }

  /**
   * Hide all messages
   */
  function hideMessages() {
    messageEl.classList.add('hidden');
    successEl.classList.add('hidden');
  }

  /**
   * Validate Indian phone number format
   * @param {string} phone - Phone number to validate
   * @returns {boolean}
   */
  function isValidIndianPhone(phone) {
    if (!/^[0-9+()\-\s]+$/.test(phone)) return false;
    // Helplines range from short codes (112, 1091) to toll-free numbers
    const digits = phone.replace(/\D/g, '');
    if (phone.trim().startsWith('+')) return /^91\d{8,11}$/.test(digits);
    return digits.length >= 3 && digits.length <= 13;
  }

  /**
   * Read saved form data. Damaged data counts as none, so the page still works.
   */
  function readSaved(key, empty) {
    try {
      const value = JSON.parse(sessionStorage.getItem(key));
      return value && Array.isArray(value) === Array.isArray(empty) ? value : empty;
    } catch (e) {
      return empty;
    }
  }

  /**
   * Initialize common helplines
   */
  function initializeCommonHelplines() {
    commonHelplines.forEach(helpline => {
      addHelplineFields(helpline.name, helpline.number, true);
    });
  }

  /**
   * Add helpline fields
   * @param {string} name - Helpline name (optional)
   * @param {string} number - Helpline number (optional)
   * @param {boolean} isCommon - Whether this is a common helpline
   */
  function addHelplineFields(name = '', number = '', isCommon = false) {
    const helplineItem = document.createElement('div');
    helplineItem.className = 'helpline-item';
    if (isCommon) helplineItem.dataset.common = 'true';
    helplineItem.innerHTML = `
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
        <h3 style="margin: 0; font-size: 1rem;"></h3>
        ${!isCommon ? `<button type="button" class="btn-remove" onclick="removeHelpline(this)">❌ Remove</button>` : ''}
      </div>
      <label>
        Helpline Name / हेल्पलाइन नाम
      </label>
      <input
        type="text"
        class="helpline-name"
        maxlength="80"
        placeholder="e.g. Medical Emergency"
        ${isCommon ? 'readonly' : 'required'}
      />

      <label>
        Helpline Number / हेल्पलाइन नंबर
      </label>
      <input
        type="tel"
        class="helpline-number"
        inputmode="tel"
        placeholder="e.g. 112"
        ${isCommon ? 'readonly' : 'required'}
      />
      <div class="info-text">
        ${number === '108' && isCommon
          ? 'Works in most states, not all. If it does not connect, call 112. हर राज्य में नहीं चलता; न लगे तो 112 पर कॉल करें।'
          : isCommon ? 'Public helpline' : 'Enter official helpline number'}
      </div>
    `;
    
    // Names are typed by the user, so they are never inserted as HTML
    helplineItem.querySelector('h3').textContent = name;
    helplineItem.querySelector('.helpline-name').value = name;
    helplineItem.querySelector('.helpline-number').value = number;

    helplinesList.appendChild(helplineItem);
    renumberCustomHelplines();
  }

  /**
   * Number the custom helplines 1, 2, 3... and leave the common ones alone
   */
  function renumberCustomHelplines() {
    helplinesList.querySelectorAll('.helpline-item:not([data-common])').forEach((item, index) => {
      item.querySelector('h3').textContent = `Custom Helpline ${index + 1}`;
    });
  }

  /**
   * Remove helpline fields
   * @param {HTMLElement} button - Remove button that was clicked
   */
  function removeHelpline(button) {
    const helplineItem = button.closest('.helpline-item');
    helplineItem.remove();
    renumberCustomHelplines();
  }

  /**
   * Collect all helpline data
   * @returns {Array} Array of helpline objects
   */
  function collectHelplines() {
    const helplines = [];
    const helplineItems = helplinesList.querySelectorAll('.helpline-item');
    
    helplineItems.forEach((item) => {
      const nameInput = item.querySelector('.helpline-name');
      const numberInput = item.querySelector('.helpline-number');
      
      const name = nameInput ? nameInput.value.trim() : '';
      const number = numberInput ? numberInput.value.trim() : '';
      
      if (name || number) {
        helplines.push({ name, number });
      }
    });
    
    return helplines;
  }

  /**
   * Validate all helplines
   * @returns {boolean} True if all helplines are valid
   */
  function validateHelplines() {
    const helplines = collectHelplines();
    
    if (helplines.length === 0) {
      showError('Please add at least one helpline. कृपया कम से कम एक हेल्पलाइन जोड़ें।');
      return false;
    }
    
    for (const helpline of helplines) {
      if (!helpline.name || !helpline.number) {
        showError('Please enter both a name and a number for each helpline. कृपया हर हेल्पलाइन का नाम और नंबर दोनों दें।');
        return false;
      }
      if (!isValidIndianPhone(helpline.number)) {
        showError(`Invalid helpline number for ${helpline.name}. कृपया सही नंबर दें।`);
        return false;
      }
    }
    
    return true;
  }

  /**
   * Generate QR code with all data
   */
  async function generateQR() {
    hideMessages();
    qrSection.classList.add('hidden');

    if (!validateHelplines()) {
      return;
    }

    if (!document.getElementById('consent').checked) {
      showError('Please read the privacy notice and tick the box first. कृपया पहले गोपनीयता सूचना पढ़ें और बॉक्स पर टिक करें।');
      return;
    }

    // Collect all data
    const emergencyContacts = readSaved('emergencyContacts', []);
    const governmentHelplines = collectHelplines();
    
    // Disable button during request
    generateBtn.disabled = true;
    generateBtn.textContent = 'Please wait... / कृपया प्रतीक्षा करें...';

    try {
      const res = await fetch(API_BASE + '/api/register', {
        method: 'POST',
        
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          ...userData,
          emergencyContacts,
          governmentHelplines,
          noticeVersion: NOTICE_VERSION
        })
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw Object.assign(new Error(data.error || 'Failed to register user'), { reason: data.error });
      }

      const data = await res.json();
      const { token, manageKey } = data;
      if (manageKey) saveDeleteCode(token, manageKey);

      successEl.textContent = 'Emergency QR generated successfully. आपातकालीन QR बन गया है।';
      successEl.classList.remove('hidden');

      // Clear session storage
      sessionStorage.removeItem('emergencyContacts');
      sessionStorage.removeItem('governmentHelplines');
      sessionStorage.removeItem('userData');

      window.location.href = '/qr.html?token=' + encodeURIComponent(token);

    } catch (err) {
      console.error('Registration error:', err);
      showError(err.reason || 'Unable to generate QR. कृपया बाद में पुनः प्रयास करें।');
    } finally {
      generateBtn.disabled = false;
      generateBtn.innerHTML = 'Generate Emergency QR<br />आपातकालीन QR बनाएं';
    }
  }

  /**
   * Remember the delete code in this browser, for the QR and privacy pages
   */
  function saveDeleteCode(token, manageKey) {
    try {
      const saved = JSON.parse(localStorage.getItem('myQRCodes') || '[]');
      saved.push({ token, manageKey });
      localStorage.setItem('myQRCodes', JSON.stringify(saved));
    } catch (e) {
      console.error('Could not save the delete code:', e);
    }
  }

  /**
   * Go back to emergency contacts page
   */
  function goBack() {
    // Save current helplines
    const helplines = collectHelplines();
    sessionStorage.setItem('governmentHelplines', JSON.stringify(helplines));
    
    window.location.href = '/emergency-contacts.html';
  }

  /**
   * Go to privacy settings page
   */
  function goToPrivacySettings() {
    // Save current helplines
    const helplines = collectHelplines();
    sessionStorage.setItem('governmentHelplines', JSON.stringify(helplines));
    
    window.location.href = '/privacy-settings.html';
  }

  // Make removeHelpline globally accessible
  window.removeHelpline = removeHelpline;

  // Event listeners
  addMoreBtn.addEventListener('click', () => addHelplineFields());
  backBtn.addEventListener('click', goBack);
  privacyBtn.addEventListener('click', goToPrivacySettings);
  generateBtn.addEventListener('click', generateQR);

  // Initialize page
  function initializePage() {
    // Load user data
    userData = readSaved('userData', {});
    
    if (!userData.fullName) {
      // If no user data, go back to registration
      window.location.href = '/';
      return;
    }

    // Initialize common helplines
    initializeCommonHelplines();

    // Load existing helplines if coming back from this page
    const helplines = readSaved('governmentHelplines', []);
    if (helplines.length) {
      // Clear existing fields
      helplinesList.innerHTML = '';
      
      // Add saved helplines
      helplines.forEach(helpline => {
        const isCommon = commonHelplines.some(common => common.name === helpline.name && common.number === helpline.number);
        addHelplineFields(helpline.name, helpline.number, isCommon);
      });
    }
  }

  initializePage();
})();
