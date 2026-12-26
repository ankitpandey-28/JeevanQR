/**
 * Privacy Settings Page JavaScript
 * Handles privacy preferences for emergency contacts
 */

(function () {
  'use strict';

  // DOM Elements
  const privacyForm = document.getElementById('privacyForm');
  const messageEl = document.getElementById('message');
  const successEl = document.getElementById('success');
  const deleteBtn = document.getElementById('deleteDataBtn');
  const API_BASE = window.API_BASE || '';

  // State
  let userData = {};
  let privacySettings = {
    hidePhoneNumbers: true,           // Always hide phone numbers
    requireLocationConsent: true,     // Ask for location sharing consent
    anonymizeCaller: false,           // Hide rescuer's identity
    notifyWhenContacted: true,        // Send notification when contact is made
    dataRetentionDays: 365            // How long to keep data
  };

  /**
   * Show error message
   */
  function showError(msg) {
    messageEl.textContent = msg;
    messageEl.classList.remove('hidden');
    successEl.classList.add('hidden');
  }

  /**
   * Show success message
   */
  function showSuccess(msg) {
    successEl.textContent = msg;
    successEl.classList.remove('hidden');
    messageEl.classList.add('hidden');
  }

  /**
   * Hide all messages
   */
  function hideMessages() {
    messageEl.classList.add('hidden');
    successEl.classList.add('hidden');
  }

  /**
   * Load user data and privacy settings
   */
  function loadUserData() {
    userData = JSON.parse(sessionStorage.getItem('userData') || '{}');
    const saved = localStorage.getItem('privacySettings');
    
    if (saved) {
      privacySettings = { ...privacySettings, ...JSON.parse(saved) };
    }
    
    // Update form with current settings
    updateForm();
  }

  /**
   * Update form with current privacy settings
   */
  function updateForm() {
    document.getElementById('hidePhoneNumbers').checked = privacySettings.hidePhoneNumbers;
    document.getElementById('requireLocationConsent').checked = privacySettings.requireLocationConsent;
    document.getElementById('anonymizeCaller').checked = privacySettings.anonymizeCaller;
    document.getElementById('notifyWhenContacted').checked = privacySettings.notifyWhenContacted;
    document.getElementById('dataRetentionDays').value = privacySettings.dataRetentionDays;
  }

  /**
   * Save privacy settings
   */
  function savePrivacySettings() {
    hideMessages();

    // Collect form data
    privacySettings.hidePhoneNumbers = document.getElementById('hidePhoneNumbers').checked;
    privacySettings.requireLocationConsent = document.getElementById('requireLocationConsent').checked;
    privacySettings.anonymizeCaller = document.getElementById('anonymizeCaller').checked;
    privacySettings.notifyWhenContacted = document.getElementById('notifyWhenContacted').checked;
    privacySettings.dataRetentionDays = parseInt(document.getElementById('dataRetentionDays').value) || 365;

    // Save to localStorage
    localStorage.setItem('privacySettings', JSON.stringify(privacySettings));

    showSuccess('Privacy settings saved successfully! गोपनीयता सेटिंग्स सहेजी गई!');
  }

  /**
   * Go back to previous page
   */
  function goBack() {
    window.history.back();
  }

  function savedQRCodes() {
    try {
      const saved = JSON.parse(localStorage.getItem('myQRCodes') || '[]');
      return Array.isArray(saved) ? saved : [];
    } catch (e) {
      return [];
    }
  }

  /**
   * The QR and code typed by the owner, for a QR made in another browser
   */
  function typedQRCode() {
    const link = document.getElementById('deleteLink').value.trim();
    const manageKey = document.getElementById('deleteCode').value.trim();
    if (!link && !manageKey) return null;
    if (!link || !manageKey) {
      throw new Error('Enter both the QR link and the delete code. QR लिंक और डिलीट कोड दोनों दें।');
    }
    // Accept a scan link, a QR page link or only the token
    const token = link.replace(/^.*(?:\/scan\/|[?&]token=)/, '').replace(/[?#&].*$/, '');
    return { token, manageKey };
  }

  /**
   * Delete on the server. Resolves only if the server confirms it.
   */
  async function deleteOnServer({ token, manageKey }) {
    let response;
    try {
      response = await fetch(API_BASE + '/api/users/' + encodeURIComponent(token), {
        method: 'DELETE',
        headers: { 'X-Manage-Key': manageKey }
      });
    } catch (e) {
      throw new Error('Could not reach the server. Check the internet and try again. सर्वर से संपर्क नहीं हुआ।');
    }
    const result = await response.json().catch(() => ({}));
    if (!response.ok || result.deleted !== true) {
      throw new Error(result.error || `Deletion failed (error ${response.status}).`);
    }
    return result.photosPending || 0;
  }

  /**
   * Delete all user data (privacy request)
   */
  async function deleteAllData() {
    hideMessages();
    let targets;
    try {
      const typed = typedQRCode();
      targets = savedQRCodes().filter((qr) => !typed || qr.token !== typed.token);
      if (typed) targets.push(typed);
    } catch (error) {
      showError(error.message);
      return;
    }

    if (!confirm('Are you sure you want to delete all your emergency data? This action cannot be undone.\n\nक्या आप वाकई अपना सभी आपातकालीन डेटा हटाना चाहते हैं? यह कार्रवाई पूर्ववत नहीं की जा सकती।')) {
      return;
    }

    deleteBtn.disabled = true;
    const failed = [];
    const waiting = []; // Switched off, but some photos are still on Cloudinary
    for (const target of targets) {
      try {
        if (await deleteOnServer(target) > 0) waiting.push(target);
      } catch (error) {
        failed.push({ target, message: error.message });
      }
    }
    deleteBtn.disabled = false;

    sessionStorage.clear();
    localStorage.removeItem('privacySettings');
    // Keep the codes that did not work, so that the owner can try again
    const remaining = [...failed.map(({ target }) => target), ...waiting];
    if (remaining.length) localStorage.setItem('myQRCodes', JSON.stringify(remaining));
    else localStorage.removeItem('myQRCodes');

    const deleted = targets.length - failed.length;
    if (failed.length) {
      showError(`Deleted ${deleted} of ${targets.length} QR codes from the server. ${failed[0].message}`);
    } else if (waiting.length) {
      showError('Your details are deleted and the QR no longer works, but some photos could not be deleted yet. Tap Delete again later, or contact the site owner. आपकी जानकारी हट गई और QR बंद हो गया, लेकिन कुछ फोटो अभी नहीं हटीं। बाद में फिर कोशिश करें।');
    } else if (deleted) {
      showSuccess(`Deleted from the server: ${deleted} QR code(s). They no longer work. Photos already shared with others, or not linked to the QR, may remain. सर्वर से डेटा हट गया और QR बंद हो गया।`);
    } else {
      showError('Only this browser was cleared. No QR code was deleted: enter its link and delete code below. केवल यह ब्राउज़र साफ हुआ है, कोई QR नहीं हटा।');
    }
  }

  // Event listeners
  privacyForm.addEventListener('submit', (e) => {
    e.preventDefault();
    savePrivacySettings();
  });

  document.getElementById('backBtn').addEventListener('click', goBack);
  deleteBtn.addEventListener('click', deleteAllData);

  // Initialize
  loadUserData();
})();
