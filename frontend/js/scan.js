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
   * Decode base64 encoded contact. Numbers saved as 91XXXXXXXXXX get their +
   * back: without it an Indian phone would dial a wrong number.
   * @param {string} encoded - Base64 encoded string
   * @returns {string|null}
   */
  function decodeContact(encoded) {
    try {
      return atob(encoded).replace(/^91(?=[1-9]\d{9}$)/, '+91');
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
  const nativeCameraBtn = document.getElementById('nativeCameraBtn');
  const cameraStatus = document.getElementById('cameraStatus');
  const cameraPreview = document.getElementById('cameraPreview');
  const cameraVideo = document.getElementById('cameraVideo');
  const captureBtn = document.getElementById('captureBtn');
  const cancelCameraBtn = document.getElementById('cancelCameraBtn');
  const photoResult = document.getElementById('photoResult');
  const capturedPhoto = document.getElementById('capturedPhoto');
  const photoStatus = document.getElementById('photoStatus');
  const photoRetryBtn = document.getElementById('photoRetryBtn');
  const photoPublicBtn = document.getElementById('photoPublicBtn');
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

  const token = window.QRLink.current();
  window.QRLink.reloadOnChange();
  let contactEncoded = null;
  let mapsUrl = null;
  let patientData = null;
  let locationService = null;
  let cameraService = null;
  let currentPhotoUpload = null;
  let photoLocation = null;
  let currentLocationData = null;
  let rememberedPhoto = null;
  let loadRetries = 3;
  let loading = null; // Ends the request that is running, if any
  const LOAD_WAIT_MS = 15000;
  const RECONNECTED_WAIT_MS = 4000;
  const CAMERA_SLOW_MS = 5000;
  const PLEASE_WAIT = 'Loading the details. The camera will be ready in a moment. जानकारी लोड हो रही है। कैमरा थोड़ी देर में तैयार होगा।';

  // ============================================
  // API FUNCTIONS
  // ============================================

  /**
   * Load public user data from API. Only one at a time: a second one that fails
   * would remove the contacts, and one that works would replace the camera.
   */
  async function loadPublicData() {
    if (patientData || loading) return;
    cameraBtn.disabled = true; // A photo can only be sent to the contacts in the details
    cameraStatus.textContent = PLEASE_WAIT;
    const controller = new AbortController();
    loading = controller;
    const timer = setTimeout(() => controller.abort(), LOAD_WAIT_MS);
    try {
      if (!token) {
        throw Object.assign(new Error('This link has no QR code in it. Scan the printed QR again. इस लिंक में QR कोड नहीं है। छपा हुआ QR फिर स्कैन करें।'), { invalid: true });
      }
      const res = await window.QRLink.post('/api/scan', token, {}, { signal: controller.signal });

      if (!res.ok) {
        const { error } = await res.json().catch(() => ({}));
        throw Object.assign(new Error(error || `HTTP ${res.status}`), { invalid: res.status < 500 });
      }
      
      const data = await res.json();
      patientData = data;
      loadErrorEl.classList.add('hidden');
      locationBtn.disabled = false;
      if (data.verified === false) document.getElementById('olderQr').classList.remove('hidden');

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
          () => { window.location.href = 'tel:' + helpline.number.replace(/[^\d+]/g, ''); }
        ));
        governmentHelplinesListEl.appendChild(helplineDiv);
      });

      // Initialize location sharing service
      locationService = new LocationSharingService();
      
      // Initialize camera service
      cameraService = new EmergencyCameraService();
      cameraBtn.disabled = false;
      cameraStatus.textContent = '';
      updateConnectivityStatus();

    } catch (err) {
      console.error('Failed to load user data:', err);
      
      // A bad connection must not make a good QR look broken
      personNameEl.textContent = err.invalid ? 'QR not valid' : 'Details not loaded / जानकारी लोड नहीं हुई';
      personBloodEl.textContent = '';
      emergencyContactsListEl.innerHTML = '';
      governmentHelplinesListEl.innerHTML = '';
      const reason = err.invalid ? err.message
        : 'Check the internet and reload this page. इंटरनेट जांचें और पेज फिर खोलें।';
      loadErrorEl.textContent = `Unable to load details. जानकारी नहीं मिली। ${reason} `
        + 'In an emergency call 112 now. आपातकाल में अभी 112 पर कॉल करें।';
      loadErrorEl.classList.remove('hidden');
      locationBtn.disabled = true;
      // The database may only be waking up, so try again without being asked
      const again = !err.invalid && loadRetries-- > 0;
      if (again) setTimeout(loadPublicData, 3000);
      cameraStatus.textContent = again
        ? 'The details are not loaded yet. Trying again... जानकारी अभी लोड नहीं हुई। फिर कोशिश हो रही है...'
        : 'The camera works here only after the details have loaded. कैमरा यहां जानकारी लोड होने के बाद ही चलेगा।';
    } finally {
      clearTimeout(timer);
      loading = null;
    }
  }

  /**
   * Back online. A request from before may never be answered, so it gets only a
   * few more seconds, and then the next try follows.
   */
  function loadAfterReconnect() {
    if (patientData) return;
    loadRetries = 3;
    const running = loading;
    if (running) setTimeout(() => running.abort(), RECONNECTED_WAIT_MS);
    else loadPublicData();
  }

  /**
   * Log location to backend (non-blocking)
   * @param {number} latitude
   * @param {number} longitude
   * @param {string} mapsUrl
   */
  function logLocationToBackend(latitude, longitude, mapsUrl) {
    try {
      window.QRLink.post('/api/scan/location', token, { latitude, longitude, mapsUrl }).catch(() => {}); // Offline: this is non-critical logging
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

  function closeCameraPreview() {
    if (cameraService) cameraService.closeCamera(cameraVideo);
    cameraPreview.classList.add('hidden');
    cameraBtn.classList.remove('hidden');
  }

  /**
   * Handle camera button click
   */
  async function handleCameraClick() {
    if (!cameraService) {
      cameraStatus.textContent = PLEASE_WAIT;
      return;
    }

    if (!cameraService.isCameraAvailable()) {
      cameraStatus.textContent = 'Live camera is not available here (it needs an https:// page). Use the phone camera app below. '
        + 'यहां लाइव कैमरा उपलब्ध नहीं है। नीचे से फोन का कैमरा ऐप खोलें।';
      nativeCameraBtn.classList.remove('hidden');
      return;
    }

    cameraBtn.disabled = true;
    cameraStatus.textContent = 'Opening camera... Allow it if asked. कैमरा खुल रहा है... पूछने पर अनुमति दें।';
    // Shown before opening: some browsers do not play a hidden video
    cameraPreview.classList.remove('hidden');
    const slow = setTimeout(() => {
      nativeCameraBtn.classList.remove('hidden');
      cameraStatus.textContent = 'The camera is still opening. Allow it if the phone asks, or use the phone camera app. '
        + 'कैमरा अभी खुल रहा है। पूछने पर अनुमति दें, या फोन का कैमरा ऐप खोलें।';
    }, CAMERA_SLOW_MS);
    try {
      await cameraService.openCamera(cameraVideo, (error) => {
        closeCameraPreview();
        cameraStatus.textContent = `❌ ${error.message}`;
      });
      cameraBtn.classList.add('hidden');
      nativeCameraBtn.classList.add('hidden');
      cameraStatus.textContent = 'Camera ready! Position to capture accident scene. कैमरा तैयार! दुर्घटना दृश्य कैप्चर करने के लिए स्थित करें।';
    } catch (error) {
      if (error.cancelled) return; // The preview is already closed
      console.error('Camera error:', error);
      closeCameraPreview();
      cameraStatus.textContent = `❌ ${error.message}`;
      nativeCameraBtn.classList.remove('hidden');
    } finally {
      clearTimeout(slow);
      cameraBtn.disabled = false;
    }
  }

  /**
   * Handle photo capture. An earlier photo stays usable until a new one is taken.
   */
  async function handleCapturePhoto() {
    if (!cameraService || !patientData) {
      cameraStatus.textContent = 'Service not ready. कृपया प्रतीक्षा करें।';
      return;
    }

    captureBtn.disabled = true;
    cameraStatus.textContent = 'Capturing photo... फोटो कैप्चर रही है...';
    try {
      const photo = await cameraService.capturePhoto(cameraVideo);
      closeCameraPreview();
      showNewPhoto(photo);
    } catch (error) {
      console.error('Photo capture error:', error);
      cameraStatus.textContent = `❌ ${error.message}`;
      // Leave a working preview open so that the next try is one tap away
      const stream = cameraVideo.srcObject;
      if (!stream || !stream.getVideoTracks().some((track) => track.readyState === 'live')) {
        closeCameraPreview();
      }
      return;
    } finally {
      captureBtn.disabled = false;
    }
    await uploadCurrentPhoto();
  }

  /**
   * Take the photo with the phone's camera app instead of the live preview
   */
  async function handleNativeCamera() {
    if (!cameraService || !patientData) {
      cameraStatus.textContent = 'Service not ready. कृपया प्रतीक्षा करें।';
      return;
    }
    closeCameraPreview(); // It may still be opening, and only one app can use the camera
    cameraStatus.textContent = '';
    try {
      showNewPhoto(await cameraService.pickPhoto());
    } catch (error) {
      cameraStatus.textContent = `❌ ${error.message}`;
      return;
    }
    await uploadCurrentPhoto();
  }

  function showNewPhoto(photo) {
    // Forget the earlier upload so that it cannot be shared in place of this photo
    currentPhotoUpload = null;
    hidePhotoShareDashboard();
    photoStatus.textContent = '';
    capturedPhoto.src = photo.photoUrl;
    photoResult.classList.remove('hidden');
  }

  /**
   * Tell the server which photo belongs to this QR, so that it is deleted with
   * it. Sharing never waits for this.
   */
  function rememberPhoto(record) {
    if (!record || record === rememberedPhoto) return;
    rememberedPhoto = record;
    window.QRLink.post('/api/scan/photos', token, record).catch(() => {});
  }

  /**
   * Upload the captured photo. If it fails the photo stays, with a Retry button.
   * A public link is made only after a tap on the button that says so.
   */
  async function uploadCurrentPhoto({ allowPublic = false } = {}) {
    const photo = cameraService.photoData;
    photoRetryBtn.classList.add('hidden');
    photoPublicBtn.classList.add('hidden');
    cameraStatus.textContent = 'Uploading photo... फोटो अपलोड हो रहा है...';
    try {
      const uploadResult = await cameraService.uploadPhoto(token, patientData.fullName, { allowPublic });
      rememberPhoto(uploadResult.record);
      if (cameraService.photoData !== photo) return; // A newer photo replaced this one

      currentPhotoUpload = uploadResult;
      photoStatus.textContent = '✅ Photo uploaded. फोटो अपलोड हो गई। '
        + (uploadResult.oneTime
          ? '⚠️ The link opens only once, so share it with one contact. लिंक केवल एक बार खुलेगा।'
          : uploadResult.linkDays
            ? `🔒 Only people with the link can open it, for ${uploadResult.linkDays} days. केवल लिंक वाले लोग इसे ${uploadResult.linkDays} दिन तक देख सकते हैं।`
            : '⚠️ Anyone who has the link can open this photo. जिसके पास लिंक है वह यह फोटो देख सकता है।');
      photoShareActions.classList.remove('hidden');
      cameraStatus.textContent = 'Photo is ready to share. Tap the button below. फोटो भेजने के लिए तैयार है।';
    } catch (error) {
      if (cameraService.photoData !== photo) return;
      console.error('Photo upload error:', error);
      cameraStatus.textContent = `❌ ${error.message}`;
      photoRetryBtn.classList.remove('hidden');
      if (error.needsConsent || allowPublic) photoPublicBtn.classList.remove('hidden');
    }
  }

  /**
   * Handle camera cancel
   */
  function handleCancelCamera() {
    closeCameraPreview();
    cameraStatus.textContent = '';
  }

  /**
   * Phones stop the camera when the page goes to the background; turn it off
   * properly so that it is never left on
   */
  function handlePageHidden() {
    if (cameraPreview.classList.contains('hidden') || (!cameraVideo.srcObject && !cameraBtn.disabled)) return;
    closeCameraPreview();
    cameraStatus.textContent = 'The camera was turned off. Tap to open it again. कैमरा बंद कर दिया गया। फिर खोलने के लिए बटन दबाएं।';
  }

  function handlePhotoShareStart() {
    if (!patientData || !currentPhotoUpload) {
      photoStatus.textContent = 'Photo is not ready yet. Please capture a photo first.';
      return;
    }

    // Start GPS now: if it is slow after the next tap, browsers block WhatsApp
    photoLocation = cameraService.getLocationData();
    photoLocation.catch(() => {}); // Reported when sharing
    renderContactSelection(photoContactList, patientData.emergencyContacts);
    photoShareDashboard.classList.remove('hidden');
    photoShareActions.classList.add('hidden');
    photoStatus.textContent = 'Choose contacts to share the photo with. फोटो भेजने के लिए संपर्क चुनें।';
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

    photoStatus.textContent = 'Getting location and preparing messages... लोकेशन ली जा रही है...';
    photoShareConfirmBtn.disabled = true;

    try {
      const shareResult = await cameraService.sharePhotoToAllContacts(
        patientData.fullName,
        selectedContacts,
        currentPhotoUpload.photoUrl,
        currentPhotoUpload.secureUrl,
        {
          bloodGroup: patientData.bloodGroup,
          contactNames: patientData.emergencyContacts.map((contact) => contact.name),
          location: photoLocation
        }
      );
      showPhotoShareResults(shareResult);
      hidePhotoShareDashboard();
      photoShareActions.classList.remove('hidden'); // To share with someone else
    } catch (error) {
      console.error('Photo share error:', error);
      photoStatus.textContent = `❌ Share failed: ${error.message}`;
    } finally {
      photoShareConfirmBtn.disabled = false;
    }
  }

  /**
   * Show one button per contact: one tap opens one chat, so a blocked window
   * never loses the other contacts
   */
  function showPhotoShareResults(result) {
    const chats = result.results.filter((chat) => chat.url);
    const isSMS = result.method === 'SMS';
    const nextStep = isSMS ? TAP_FOR_SMS
      : chats.some((chat) => chat.status === 'opened') ? `📤 ${NOT_SENT} ${PRESS_SEND}` : TAP_TO_OPEN;
    photoStatus.textContent = nextStep + (result.hasLocation ? ''
      : ` ⚠️ Location was not available, so the message has only the photo. लोकेशन नहीं मिली। ${LOCATION_ERRORS[result.locationErrorCode] || ''}`);
    chats.forEach((chat) => {
      const button = createCallButton(
        'btn-large btn-secondary',
        isSMS
          ? [`Send SMS to ${chat.contact}`, `${chat.contact} को SMS भेजें`]
          : [`💬 Open WhatsApp for ${chat.contact}`, `💬 ${chat.contact} के लिए WhatsApp खोलें`],
        () => { if (isSMS || !window.open(chat.url, '_blank')) window.location.href = chat.url; }
      );
      button.style.marginTop = '8px';
      photoStatus.appendChild(button);
    });
    showFailedContacts(photoStatus, result.results);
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
    window.location.href = 'tel:' + number.replace(/[^\d+]/g, '');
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

  // ============================================
  // INITIALIZE
  // ============================================

  // Make callContact globally accessible
  window.callContact = callContact;

  // Event listeners
  cameraBtn.addEventListener('click', handleCameraClick);
  captureBtn.addEventListener('click', handleCapturePhoto);
  cancelCameraBtn.addEventListener('click', handleCancelCamera);
  nativeCameraBtn.addEventListener('click', handleNativeCamera);
  photoRetryBtn.addEventListener('click', () => uploadCurrentPhoto());
  photoPublicBtn.addEventListener('click', () => uploadCurrentPhoto({ allowPublic: true }));
  photoShareStartBtn.addEventListener('click', handlePhotoShareStart);
  photoShareConfirmBtn.addEventListener('click', handlePhotoShareConfirm);
  photoShareCancelBtn.addEventListener('click', handlePhotoShareCancel);
  locationBtn.addEventListener('click', handleGetLocation);
  locationManualBtn.addEventListener('click', handleLocationManual);
  locationShareConfirmBtn.addEventListener('click', handleLocationShareConfirm);
  locationShareCancelBtn.addEventListener('click', handleLocationShareCancel);

  window.addEventListener('pagehide', handlePageHidden);
  window.addEventListener('visibilitychange', () => {
    if (document.hidden) handlePageHidden();
  });

  // Listen for connectivity changes
  window.addEventListener('online', () => {
    updateConnectivityStatus();
    loadAfterReconnect();
  });
  window.addEventListener('offline', updateConnectivityStatus);

  // Load data on page load
  loadPublicData();
})();
