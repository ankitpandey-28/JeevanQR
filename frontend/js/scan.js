/**
 * Emergency Scan Page JavaScript
 * Handles emergency contact calls, helplines, and location sharing
 */

(function () {
  'use strict';

  // ============================================
  // UTILITY FUNCTIONS
  // ============================================

  /**
   * Extract token from URL path
   * @returns {string}
   */
  function getTokenFromPath() {
    const parts = window.location.pathname.split('/');
    return parts[parts.length - 1] || '';
  }

  /**
   * Decode base64 encoded contact
   * @param {string} encoded - Base64 encoded string
   * @returns {string|null}
   */
  function decodeContact(encoded) {
    try {
      return atob(encoded);
    } catch (e) {
      return null;
    }
  }

  /**
   * Build a call button. Names come from the QR token, which is untrusted,
   * so they are only ever inserted as text, never as HTML.
   */
  function createCallButton(className, lines, onClick) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    lines.forEach((line, index) => {
      if (index > 0) button.appendChild(document.createElement('br'));
      button.appendChild(document.createTextNode(line));
    });
    button.addEventListener('click', onClick);
    return button;
  }

  // ============================================
  // DOM ELEMENTS
  // ============================================

  const personNameEl = document.getElementById('personName');
  const personBloodEl = document.getElementById('personBlood');
  const emergencyContactsListEl = document.getElementById('emergencyContactsList');
  const governmentHelplinesListEl = document.getElementById('governmentHelplinesList');
  const loadErrorEl = document.getElementById('loadError');
  const cameraBtn = document.getElementById('cameraBtn');
  const cameraStatus = document.getElementById('cameraStatus');
  const cameraPreview = document.getElementById('cameraPreview');
  const cameraVideo = document.getElementById('cameraVideo');
  const captureBtn = document.getElementById('captureBtn');
  const cancelCameraBtn = document.getElementById('cancelCameraBtn');
  const photoResult = document.getElementById('photoResult');
  const capturedPhoto = document.getElementById('capturedPhoto');
  const photoStatus = document.getElementById('photoStatus');
  const photoShareActions = document.getElementById('photoShareActions');
  const photoShareStartBtn = document.getElementById('photoShareStartBtn');
  const photoShareDashboard = document.getElementById('photoShareDashboard');
  const photoContactList = document.getElementById('photoContactList');
  const photoShareConfirmBtn = document.getElementById('photoShareConfirmBtn');
  const photoShareCancelBtn = document.getElementById('photoShareCancelBtn');
  const locationBtn = document.getElementById('locationBtn');
  const locationManualBtn = document.getElementById('locationManualBtn');
  const locationShareDashboard = document.getElementById('locationShareDashboard');
  const locationContactList = document.getElementById('locationContactList');
  const locationShareConfirmBtn = document.getElementById('locationShareConfirmBtn');
  const locationShareCancelBtn = document.getElementById('locationShareCancelBtn');
  const locationStatus = document.getElementById('locationStatus');
  const locationBox = document.getElementById('locationBox');
  const sharingProgress = document.getElementById('sharingProgress');
  const progressStatus = document.getElementById('progressStatus');
  const sharingResults = document.getElementById('sharingResults');
  const resultsList = document.getElementById('resultsList');
  const connectivityStatus = document.getElementById('connectivityStatus');

  // ============================================
  // STATE
  // ============================================

  const token = getTokenFromPath();
  let contactEncoded = null;
  let mapsUrl = null;
  let patientData = null;
  let locationService = null;
  let cameraService = null;
  let currentPhotoUpload = null;
  let currentLocationData = null;

  // ============================================
  // API FUNCTIONS
  // ============================================

  // API base (can be set by /js/config.js). Leave empty to use relative paths.
  const API_BASE = window.API_BASE || '';

  /**
   * Load public user data from API
   */
  async function loadPublicData() {
    try {
      console.log('Loading data for token:', token);
      console.log('API request URL:', API_BASE + '/api/users/' + encodeURIComponent(token) + '/public');
      
      const res = await fetch(API_BASE + '/api/users/' + encodeURIComponent(token) + '/public');
      
      console.log('Response status:', res.status);
      console.log('Response ok:', res.ok);
      
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}: ${res.statusText}`);
      }
      
      const data = await res.json();
      console.log('Received data:', data);
      patientData = data;

      personNameEl.textContent = data.fullName;
      personBloodEl.textContent = 'Blood Group: ' + data.bloodGroup;

      // Display emergency contacts
      emergencyContactsListEl.innerHTML = '';
      data.emergencyContacts.forEach((contact) => {
        const contactDiv = document.createElement('div');
        contactDiv.className = 'contact-item';
        contactDiv.appendChild(createCallButton(
          'btn-large btn-call',
          [`📞 Call ${contact.name}`, `📞 ${contact.name} को कॉल करें`],
          () => callContact(contact.phoneEncoded)
        ));
        emergencyContactsListEl.appendChild(contactDiv);
      });

      // Display government helplines
      governmentHelplinesListEl.innerHTML = '';
      data.governmentHelplines.forEach((helpline) => {
        const helplineDiv = document.createElement('div');
        helplineDiv.className = 'helpline-item';
        helplineDiv.appendChild(createCallButton(
          'btn-large btn-helpline',
          [`🚨 Call ${helpline.name}`, `🚨 ${helpline.name}: ${helpline.number}`],
          () => { window.location.href = 'tel:' + encodeURIComponent(helpline.number); }
        ));
        governmentHelplinesListEl.appendChild(helplineDiv);
      });

      // Initialize location sharing service
      locationService = new LocationSharingService();
      
      // Initialize camera service
      cameraService = new EmergencyCameraService();
      updateConnectivityStatus();

    } catch (err) {
      console.error('Failed to load user data:', err);
      console.error('Error details:', err.message);
      console.error('Token used:', token);
      
      personNameEl.textContent = 'QR not valid';
      personBloodEl.textContent = '';
      emergencyContactsListEl.innerHTML = '';
      governmentHelplinesListEl.innerHTML = '';
      loadErrorEl.textContent = `Unable to load details. ${err.message}`;
      loadErrorEl.classList.remove('hidden');
      locationBtn.disabled = true;
    }
  }

  /**
   * Log location to backend (non-blocking)
   * @param {number} latitude
   * @param {number} longitude
   * @param {string} mapsUrl
   */
  function logLocationToBackend(latitude, longitude, mapsUrl) {
    try {
      fetch(API_BASE + '/api/users/' + encodeURIComponent(token) + '/location', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ latitude, longitude, mapsUrl })
      }).catch(() => {}); // Offline: this is non-critical logging
    } catch (e) {
      // Ignore errors - this is non-critical logging
    }
  }

  // ============================================
  // CONTACT DASHBOARD HELPERS
  // ============================================

  function renderContactSelection(listEl, contacts) {
    listEl.innerHTML = '';
    if (!contacts || contacts.length === 0) {
      listEl.innerHTML = '<div class="info-text">No emergency contacts available.</div>';
      return;
    }

    contacts.forEach((contact, index) => {
      const row = document.createElement('label');
      row.className = 'contact-item contact-checkbox';
      row.style = 'display:block; margin-bottom:8px; cursor:pointer;';
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.value = String(index);
      checkbox.style.marginRight = '8px';
      row.append(checkbox, contact.name);
      listEl.appendChild(row);
    });
  }

  function getSelectedContacts(listEl) {
    const selected = [];
    listEl.querySelectorAll('input[type="checkbox"]:checked').forEach((input) => {
      const index = Number(input.value);
      const contact = patientData.emergencyContacts[index];
      if (contact) {
        const phone = decodeContact(contact.phoneEncoded);
        if (phone) {
          selected.push({ name: contact.name, phone });
        }
      }
    });
    return selected;
  }

  /**
   * List contacts that could not be messaged. Names are untrusted, so text only.
   */
  function showFailedContacts(containerEl, results) {
    (results || []).filter((result) => result.status === 'failed').forEach((result) => {
      const row = document.createElement('div');
      row.className = 'result-item';
      row.textContent = `❌ ${result.contact}: ${result.error}`;
      containerEl.appendChild(row);
    });
  }

  // Opening WhatsApp or SMS never proves that a message was sent, so no
  // message here may say that it was.
  const NOT_SENT = 'WhatsApp opened; message not yet sent. WhatsApp खुल गया है; संदेश अभी नहीं भेजा गया है।';
  const PICK_AND_SEND = 'Select a contact and press Send yourself. संपर्क चुनें और खुद Send दबाएं।';
  const PRESS_SEND = 'Press Send yourself in each chat. हर चैट में खुद Send दबाएं।';
  const TAP_TO_OPEN = 'WhatsApp did not open. Tap a button below, then press Send yourself. WhatsApp नहीं खुला। नीचे बटन दबाएं, फिर खुद Send दबाएं।';
  const TAP_FOR_SMS = 'Offline: tap a contact to send SMS. ऑफ़लाइन: SMS भेजने के लिए संपर्क पर टैप करें।';

  function showLocationUnavailable(error) {
    locationStatus.textContent = `❌ Location unavailable. लोकेशन उपलब्ध नहीं है। ${error.message} `
      + 'You can still call the contacts above. आप ऊपर दिए संपर्कों को कॉल कर सकते हैं।';
  }

  /**
   * Show a button for each contact, reusing the location already captured.
   * One tap opens one chat, so a blocked window never loses the other contacts.
   */
  function showShareResults(result) {
    const addButton = (lines, onClick) => {
      const button = createCallButton('btn-large btn-secondary', lines, onClick);
      button.style.marginBottom = '8px';
      resultsList.appendChild(button);
    };
    const openWhatsApp = (url, nextStep) => {
      if (!window.open(url, '_blank')) window.location.href = url;
      locationStatus.textContent = `📤 ${NOT_SENT} ${nextStep}`;
    };

    resultsList.innerHTML = '';
    sharingResults.classList.remove('hidden');
    if (result.method === 'SMS') {
      result.links.forEach((link) => {
        addButton([`Send SMS to ${link.name}`, `${link.name} को SMS भेजें`], () => { window.location.href = link.smsUrl; });
      });
      return;
    }
    if (result.pickerUrl && !result.opened) {
      addButton(['💬 Open WhatsApp', '💬 WhatsApp खोलें'], () => openWhatsApp(result.pickerUrl, PICK_AND_SEND));
    }
    result.results.filter((chat) => chat.url).forEach((chat) => {
      addButton(
        [`💬 Open WhatsApp for ${chat.contact}`, `💬 ${chat.contact} के लिए WhatsApp खोलें`],
        () => openWhatsApp(chat.url, PRESS_SEND)
      );
    });
    showFailedContacts(resultsList, result.results);
  }

  function hidePhotoShareDashboard() {
    photoShareDashboard.classList.add('hidden');
    photoShareActions.classList.add('hidden');
  }

  function hideLocationShareDashboard() {
    locationShareDashboard.classList.add('hidden');
  }

  // ============================================
  // EVENT HANDLERS
  // ============================================

  /**
   * Handle camera button click
   */
  async function handleCameraClick() {
    if (!cameraService) {
      cameraStatus.textContent = 'Camera service not available. कैमरा सेवा उपलब्ध नहीं है।';
      return;
    }

    // Check camera availability
    if (!cameraService.isCameraAvailable()) {
      cameraStatus.textContent = 'Camera not available on this device. इस डिवाइस पर कैमरा उपलब्ध नहीं है।';
      return;
    }

    // Request camera permission
    const permission = await cameraService.requestCameraPermission();
    if (!permission.success) {
      cameraStatus.textContent = `Camera permission denied: ${permission.error}`;
      return;
    }

    // Show camera preview
    cameraStatus.textContent = 'Camera ready! Position to capture accident scene. कैमरा तैयार! दुर्घटना दृश्य कैप्चर करने के लिए स्थित करें।';
    cameraPreview.classList.remove('hidden');
    cameraBtn.classList.add('hidden');

    // Start camera stream
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ 
        video: { 
          facingMode: 'environment',
          width: { ideal: 1280 },
          height: { ideal: 720 }
        } 
      });
      
      cameraVideo.srcObject = stream;
      cameraVideo.play();
      
    } catch (error) {
      console.error('Camera error:', error);
      cameraStatus.textContent = `Camera error: ${error.message}`;
      cameraPreview.classList.add('hidden');
      cameraBtn.classList.remove('hidden');
    }
  }

  /**
   * Handle photo capture
   */
  async function handleCapturePhoto() {
    if (!cameraService || !patientData) {
      cameraStatus.textContent = 'Service not ready. कृपया प्रतीक्षा करें।';
      return;
    }

    try {
      cameraStatus.textContent = 'Capturing photo... फोटो कैप्चर रही है...';
      captureBtn.disabled = true;

      // Capture photo
      const result = await cameraService.capturePhoto();
      if (!result.success) {
        throw new Error('Failed to capture photo');
      }

      // Show captured photo
      capturedPhoto.src = result.photoUrl;
      photoResult.classList.remove('hidden');
      cameraPreview.classList.add('hidden');

      // Upload photo only, then allow manual share
      cameraStatus.textContent = 'Uploading photo... फोटो अपलोड हो रहा है...';
      const uploadResult = await cameraService.uploadPhoto(token, patientData.fullName);
      if (!uploadResult.success) {
        throw new Error('Failed to upload photo');
      }

      currentPhotoUpload = uploadResult;
      photoStatus.innerHTML = `
        ✅ Photo uploaded successfully.<br>
        📤 Ready to share with emergency contacts.<br>
        ${uploadResult.oneTime ? '⚠️ One-time access only' : '⚠️ Anyone with the link can open this photo'}
      `;
      photoShareActions.classList.remove('hidden');
      cameraStatus.textContent = 'Photo is ready to share. Tap the button below.';

      if (cameraVideo.srcObject) {
        cameraVideo.srcObject.getTracks().forEach(track => track.stop());
      }

      cameraService.clearPhoto();

    } catch (error) {
      console.error('Photo capture error:', error);
      cameraStatus.textContent = `❌ Photo capture failed: ${error.message}`;
      
      if (cameraVideo.srcObject) {
        cameraVideo.srcObject.getTracks().forEach(track => track.stop());
      }
    } finally {
      captureBtn.disabled = false;
    }
  }

  /**
   * Handle camera cancel
   */
  function handleCancelCamera() {
    // Stop camera stream
    if (cameraVideo.srcObject) {
      cameraVideo.srcObject.getTracks().forEach(track => track.stop());
    }

    // Hide preview, show button
    cameraPreview.classList.add('hidden');
    cameraBtn.classList.remove('hidden');
    photoResult.classList.add('hidden');
    cameraStatus.textContent = '';
    photoShareActions.classList.add('hidden');
    photoShareDashboard.classList.add('hidden');
    currentPhotoUpload = null;

    // Clear camera service
    if (cameraService) {
      cameraService.clearPhoto();
    }
  }

  function handlePhotoShareStart() {
    if (!patientData || !currentPhotoUpload) {
      photoStatus.textContent = 'Photo is not ready yet. Please capture a photo first.';
      return;
    }

    renderContactSelection(photoContactList, patientData.emergencyContacts);
    photoShareDashboard.classList.remove('hidden');
    photoShareActions.classList.add('hidden');
    photoStatus.textContent = 'Choose contacts to share the photo with.';
  }

  async function handlePhotoShareConfirm() {
    if (!patientData || !currentPhotoUpload) {
      photoStatus.textContent = 'Photo is not ready yet. Please capture a photo first.';
      return;
    }

    const selectedContacts = getSelectedContacts(photoContactList);
    if (selectedContacts.length === 0) {
      photoStatus.textContent = 'Please select at least one emergency contact.';
      return;
    }

    photoStatus.textContent = 'Sharing photo...';

    try {
      const shareResult = await cameraService.sharePhotoToAllContacts(
        patientData.fullName,
        selectedContacts,
        currentPhotoUpload.photoUrl,
        currentPhotoUpload.secureUrl
      );

      photoStatus.innerHTML = `✅ Photo share opened.<br>${shareResult.message}`;
      showFailedContacts(photoStatus, shareResult.results);
      currentPhotoUpload = null;
      hidePhotoShareDashboard();
    } catch (error) {
      console.error('Photo share error:', error);
      photoStatus.textContent = `❌ Share failed: ${error.message}`;
    }
  }

  function handlePhotoShareCancel() {
    hidePhotoShareDashboard();
    if (currentPhotoUpload) {
      photoShareActions.classList.remove('hidden');
    }
  }

  async function handleLocationManual() {
    if (!locationService || !patientData) {
      locationStatus.textContent = 'Service not ready. कृपया प्रतीक्षा करें।';
      return;
    }

    locationStatus.textContent = 'Preparing manual location share...';
    sharingResults.classList.add('hidden');
    locationShareDashboard.classList.add('hidden');
    locationBox.classList.add('hidden');

    try {
      const location = await locationService.getCurrentLocation();
      const formattedLocation = locationService.getFormattedLocation();
      currentLocationData = location;

      locationBox.innerHTML = `
        <strong>📍 Location Found:</strong><br>
        Coordinates: ${formattedLocation.coordinates}<br>
        Accuracy: ${formattedLocation.accuracy}<br>
        Time: ${formattedLocation.time}
      `;
      locationBox.classList.remove('hidden');

      renderContactSelection(locationContactList, patientData.emergencyContacts);
      locationShareDashboard.classList.remove('hidden');
      locationStatus.textContent = 'Location captured. Select contacts and tap Share Location. लोकेशन मिल गई। संपर्क चुनें और Share Location दबाएं।';
    } catch (error) {
      console.error('Manual location error:', error);
      showLocationUnavailable(error);
    }
  }

  async function handleLocationShareConfirm() {
    if (!locationService || !patientData || !currentLocationData) {
      locationStatus.textContent = 'Location is not ready yet. Please try again.';
      return;
    }

    const selectedContacts = getSelectedContacts(locationContactList);
    if (selectedContacts.length === 0) {
      locationStatus.textContent = 'Please select at least one emergency contact.';
      return;
    }

    locationStatus.textContent = 'Sharing location...';

    try {
      const isOnline = locationService.checkConnectivity();
      if (isOnline) {
        const result = await locationService.shareLocationOnline(patientData.fullName, selectedContacts);
        showShareResults(result);
        locationStatus.textContent = result.opened ? `📤 ${NOT_SENT} ${PRESS_SEND}` : `📍 ${TAP_TO_OPEN}`;
      } else {
        showShareResults(locationService.shareLocationViaSMS(patientData.fullName, selectedContacts));
        locationStatus.textContent = TAP_FOR_SMS;
      }

      hideLocationShareDashboard();
      logLocationToBackend(currentLocationData.latitude, currentLocationData.longitude, currentLocationData.mapsUrl);
    } catch (error) {
      console.error('Location share error:', error);
      locationStatus.textContent = `❌ Share failed: ${error.message}`;
    }
  }

  function handleLocationShareCancel() {
    hideLocationShareDashboard();
  }

  /**
   * Handle emergency contact call button click
   * @param {string} encodedPhone - Base64 encoded phone number
   */
  function callContact(encodedPhone) {
    const number = decodeContact(encodedPhone);
    
    if (!number) {
      alert('Unable to use contact number. नंबर उपयोग नहीं हो सका।');
      return;
    }

    // Trigger phone dialer (number not shown on page)
    window.location.href = 'tel:' + encodeURIComponent(number);
  }

  /**
   * Update connectivity status display
   */
  function updateConnectivityStatus() {
    if (!locationService) return;
    
    const isOnline = locationService.checkConnectivity();
    connectivityStatus.textContent = isOnline 
      ? '🌐 Online - Internet available / इंटरनेट उपलब्ध'
      : '📱 Offline - No internet / इंटरनेट नहीं';
    connectivityStatus.className = isOnline ? 'info-text success-text' : 'info-text warning-text';
  }
  async function handleGetLocation() {
    if (!locationService || !patientData) {
      locationStatus.textContent = 'Service not ready. कृपया प्रतीक्षा करें।';
      return;
    }

    locationStatus.textContent = 'Getting GPS location... GPS लोकेशन ली जा रही है...';
    sharingProgress.classList.add('hidden');
    sharingResults.classList.add('hidden');
    locationBox.classList.add('hidden');

    // One GPS request per tap: everything below reuses this location
    locationBtn.disabled = true;
    sharingProgress.classList.remove('hidden');
    progressStatus.textContent = '📍 Acquiring GPS coordinates...';
    let location;
    try {
      location = await locationService.getCurrentLocation();
    } catch (error) {
      console.error('Location error:', error);
      showLocationUnavailable(error);
      return;
    } finally {
      sharingProgress.classList.add('hidden');
      locationBtn.disabled = false;
    }

    const formattedLocation = locationService.getFormattedLocation();
    locationBox.innerHTML = `
      <strong>📍 Location Found:</strong><br>
      Coordinates: ${formattedLocation.coordinates}<br>
      Accuracy: ${formattedLocation.accuracy}<br>
      Time: ${formattedLocation.time}
    `;
    locationBox.classList.remove('hidden');
    logLocationToBackend(location.latitude, location.longitude, location.mapsUrl);

    try {
      const contacts = patientData.emergencyContacts.map((contact) => (
        { name: contact.name, phone: decodeContact(contact.phoneEncoded) }
      ));
      const result = locationService.autoShareToAllContacts(patientData.fullName, contacts);
      showShareResults(result);
      const nextStep = result.method === 'SMS' ? TAP_FOR_SMS
        : result.opened ? `${NOT_SENT} ${PICK_AND_SEND}` : TAP_TO_OPEN;
      locationStatus.textContent = `📍 Location captured. लोकेशन मिल गई। ${nextStep}`;
    } catch (error) {
      console.error('Location share error:', error);
      locationStatus.textContent = `📍 Location captured. लोकेशन मिल गई। ❌ Share failed: ${error.message}`;
    }
  }

  /**
   * Handle SMS sharing
   */
  function handleShareSMS() {
    if (!locationService || !patientData) return;

    try {
      const result = locationService.shareLocationViaSMS(
        patientData.fullName, 
        patientData.emergencyContacts
      );
      
      // Display SMS links
      smsLinks.innerHTML = '';
      result.links.forEach(link => {
        const smsBtn = document.createElement('button');
        smsBtn.className = 'btn-large btn-secondary';
        smsBtn.textContent = `📱 Send SMS to ${link.name} / ${link.name} को SMS भेजें`;
        smsBtn.onclick = () => window.location.href = link.smsUrl;
        smsLinks.appendChild(smsBtn);
      });
      
      smsOptions.classList.remove('hidden');
      locationStatus.textContent = 'Click contacts to send SMS. संपर्कों पर क्लिक करके SMS भेजें।';

    } catch (error) {
      console.error('SMS sharing error:', error);
      alert(`SMS sharing failed: ${error.message}\nSMS साझाकरण विफल: ${error.message}`);
    }
  }

  // ============================================
  // INITIALIZE
  // ============================================

  // Make callContact globally accessible
  window.callContact = callContact;

  // Event listeners
  cameraBtn.addEventListener('click', handleCameraClick);
  captureBtn.addEventListener('click', handleCapturePhoto);
  cancelCameraBtn.addEventListener('click', handleCancelCamera);
  photoShareStartBtn.addEventListener('click', handlePhotoShareStart);
  photoShareConfirmBtn.addEventListener('click', handlePhotoShareConfirm);
  photoShareCancelBtn.addEventListener('click', handlePhotoShareCancel);
  locationBtn.addEventListener('click', handleGetLocation);
  locationManualBtn.addEventListener('click', handleLocationManual);
  locationShareConfirmBtn.addEventListener('click', handleLocationShareConfirm);
  locationShareCancelBtn.addEventListener('click', handleLocationShareCancel);

  // Listen for connectivity changes
  window.addEventListener('online', updateConnectivityStatus);
  window.addEventListener('offline', updateConnectivityStatus);

  // Load data on page load
  loadPublicData();
})();
