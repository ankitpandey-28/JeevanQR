/**
 * Camera Service for Emergency Photo Capture
 * Handles photo capture, upload, and sharing
 */

// Cloudinary values come from frontend/js/config.js. They are public: an
// unsigned upload never needs the API secret, which must not be put here.
const CLOUDINARY_UPLOAD_PATTERN = /^https:\/\/api\.cloudinary\.com\/v1_1\/([A-Za-z0-9_-]+)\/(?:(?:image|auto)\/)?upload$/;
const CLOUDINARY_SETUP_ERROR = 'Photo upload is not set up on this site: the Cloudinary upload preset is missing in js/config.js. '
  + 'You can still call and share the location. इस साइट पर फोटो अपलोड चालू नहीं है। आप कॉल कर सकते हैं और लोकेशन भेज सकते हैं।';

const UPLOAD_TIMEOUT_MS = 45000;
const LOCATION_WAIT_MS = 12000;
const TICKET_WAIT_MS = 6000;
const CAMERA_WAIT_MS = 20000; // Includes the time to answer the phone's question about the camera
const PHOTO_WORK_MS = 15000;
const MAX_PHOTO_SIDE = 1600;

// Shown to the helper when the camera cannot be opened, by DOMException name
const CAMERA_ERRORS = {
  NotAllowedError: 'Camera permission was denied. Allow the camera in your browser settings and try again, or use the phone camera app below. कैमरे की अनुमति नहीं मिली। अनुमति दें या नीचे से फोन का कैमरा ऐप खोलें।',
  NotFoundError: 'No camera was found on this device. इस डिवाइस पर कैमरा नहीं मिला।',
  NotReadableError: 'The camera is being used by another app. Close it and try again. कैमरा दूसरे ऐप में चल रहा है। उसे बंद करके फिर कोशिश करें।',
  TimeoutError: 'The camera did not open in time. Tap to try again, and allow the camera if the phone asks. Or use the phone camera app below. कैमरा समय पर नहीं खुला। फिर कोशिश करें और पूछने पर अनुमति दें, या नीचे से फोन का कैमरा ऐप खोलें।',
  AbortError: 'The camera could not start. Please try again. कैमरा शुरू नहीं हुआ। कृपया फिर कोशिश करें।'
};
const CAMERA_STOPPED = 'The camera stopped. Please try again. कैमरा बंद हो गया। कृपया फिर कोशिश करें।';
const PHOTO_BLACK = 'The photo is completely black. Uncover the camera or move to some light, then try again. फोटो पूरी काली है। कैमरे से हाथ हटाएं या रोशनी में जाकर फिर कोशिश करें।';
const PHOTO_INVALID = 'The photo could not be read. Please take it again. फोटो सही नहीं है। कृपया फिर से लें।';

/**
 * The result of some work, or an error if it takes too long
 */
function within(ms, work, message) {
  let timer;
  const late = new Promise((resolve, reject) => { timer = setTimeout(() => reject(new Error(message)), ms); });
  return Promise.race([work, late]).finally(() => clearTimeout(timer));
}

class EmergencyCameraService {
  constructor() {
    this.stream = null;
    this.opening = null;
    this.clearPhoto();
  }

  // ============================================
  // CAMERA
  // ============================================

  /**
   * Check if a live camera preview is possible. Browsers allow it only on
   * https:// pages (and localhost).
   */
  isCameraAvailable() {
    return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
  }

  /**
   * Open the back camera and show it in a video element. Some browsers never
   * answer, so this ends after a while, and at once when it is cancelled.
   * @param {HTMLVideoElement} video
   * @param {Function} [onStopped] - Called if the phone takes the camera away
   */
  async openCamera(video, onStopped) {
    this.closeCamera(video);
    const opening = {};
    const ended = new Promise((resolve, reject) => { opening.end = reject; });
    ended.catch(() => {}); // Also ended after the camera was open, when nobody waits for it
    this.opening = opening;
    const timer = setTimeout(() => opening.end(Object.assign(new Error('Too slow'), { name: 'TimeoutError' })), CAMERA_WAIT_MS);
    try {
      const asked = navigator.mediaDevices.getUserMedia({
        audio: false,
        video: {
          facingMode: 'environment', // Prefer the back camera
          width: { ideal: 1280 },
          height: { ideal: 720 }
        }
      });
      // Allowed only after it was closed or given up: the camera must not stay on
      asked.then(late => {
        if (this.opening !== opening) late.getTracks().forEach(track => track.stop());
      }, () => {});
      const stream = await Promise.race([asked, ended]);
      if (this.opening !== opening) throw new Error('Cancelled');
      this.stream = stream;
      stream.getVideoTracks().forEach(track => {
        // Not fired by our own stop(): only when the camera is really lost
        track.addEventListener('ended', () => {
          if (this.stream === stream && onStopped) onStopped(new Error(CAMERA_STOPPED));
        });
      });
      video.muted = true;
      video.playsInline = true; // iPhones otherwise open it full screen
      video.srcObject = stream;
      await Promise.race([video.play(), ended]);
    } catch (error) {
      if (this.opening !== opening) {
        throw Object.assign(new Error('Cancelled'), { cancelled: true });
      }
      this.closeCamera(video);
      throw new Error(CAMERA_ERRORS[error.name] || `Camera error: ${error.message}`);
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * Turn the camera off
   */
  closeCamera(video) {
    const { stream, opening } = this;
    this.stream = null;
    this.opening = null;
    if (opening) opening.end(new Error('Cancelled'));
    if (stream) stream.getTracks().forEach(track => track.stop());
    if (video) video.srcObject = null;
  }

  /**
   * Request camera permission
   */
  async requestCameraPermission() {
    try {
      await this.openCamera(document.createElement('video'));
      return { success: true };
    } catch (error) {
      return { success: false, error: error.message };
    } finally {
      this.closeCamera();
    }
  }

  /**
   * Take the photo from the live preview. The earlier photo, if any, is
   * replaced only when the new one is good.
   * @param {HTMLVideoElement} [preview] - Playing preview; opened briefly if left out
   */
  async capturePhoto(preview) {
    if (!preview) {
      const video = document.createElement('video');
      try {
        await this.openCamera(video);
        return await this.capturePhoto(video);
      } finally {
        this.closeCamera(video);
      }
    }

    // A phone call or another app can take the camera away, leaving a black picture
    const live = !!preview.srcObject && preview.srcObject.getVideoTracks()
      .some(track => track.readyState === 'live' && !track.muted);
    if (!live || preview.readyState < 2 || !preview.videoWidth || !preview.videoHeight) {
      throw new Error(CAMERA_STOPPED);
    }
    return this.savePhoto(preview, preview.videoWidth, preview.videoHeight);
  }

  /**
   * Take the photo with the phone's own camera app. Works without the live
   * preview, so it is the way out when that is blocked. Call it from a tap.
   */
  pickPhoto() {
    return new Promise((resolve, reject) => {
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = 'image/*';
      input.setAttribute('capture', 'environment');
      input.style.display = 'none';
      document.body.appendChild(input);

      const finish = (settle, value) => {
        input.remove();
        settle(value);
      };
      input.addEventListener('cancel', () => finish(reject, new Error('No photo was taken. कोई फोटो नहीं ली गई।')));
      input.addEventListener('change', () => {
        const file = input.files && input.files[0];
        if (file) finish(resolve, this.readPhotoFile(file));
        else finish(reject, new Error('No photo was taken. कोई फोटो नहीं ली गई।'));
      });
      input.click();
    });
  }

  /**
   * Check a photo file by decoding it. Redrawing it also makes it smaller and
   * leaves out hidden details such as the phone model.
   */
  async readPhotoFile(file) {
    const url = URL.createObjectURL(file);
    try {
      const image = new Image();
      await within(PHOTO_WORK_MS, new Promise((resolve, reject) => {
        image.onload = resolve;
        image.onerror = () => reject(new Error(PHOTO_INVALID));
        image.src = url;
      }), PHOTO_INVALID);
      return await this.savePhoto(image, image.naturalWidth, image.naturalHeight);
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  /**
   * Turn a video frame or image into a checked JPEG
   */
  async savePhoto(source, width, height) {
    if (!width || !height) throw new Error(PHOTO_INVALID);

    const scale = Math.min(1, MAX_PHOTO_SIDE / Math.max(width, height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    canvas.getContext('2d').drawImage(source, 0, 0, canvas.width, canvas.height);
    if (this.isBlack(canvas)) throw new Error(PHOTO_BLACK);

    const blob = await within(PHOTO_WORK_MS, new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.85)), PHOTO_INVALID);
    if (!blob || !blob.size || blob.type !== 'image/jpeg') throw new Error(PHOTO_INVALID);

    this.photoData = blob;
    this.photoUrl = canvas.toDataURL('image/jpeg', 0.85);
    this.uploadResult = null;
    this.uploading = null;
    return { success: true, photoUrl: this.photoUrl, photoData: blob };
  }

  /**
   * True only if nothing at all is visible, so dark night scenes still pass
   */
  isBlack(canvas) {
    const { data } = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
    for (let i = 0; i < data.length; i += 4) {
      if (data[i] > 24 || data[i + 1] > 24 || data[i + 2] > 24) return false;
    }
    return true;
  }

  // ============================================
  // UPLOAD
  // ============================================

  /**
   * Cloudinary settings, or null while they are missing or still placeholders
   */
  getCloudinaryConfig() {
    const url = String(window.CLOUDINARY_UPLOAD_URL || '').trim();
    const preset = String(window.CLOUDINARY_UPLOAD_PRESET || '').trim();
    const match = url.match(CLOUDINARY_UPLOAD_PATTERN);
    if (!match || !preset || /[<>]/.test(preset)) return null;
    return { url, preset, cloudName: match[1] };
  }

  /**
   * Upload the photo and get its link. The photo is kept if this fails, so it
   * can be called again; a photo that is already uploaded is not sent twice.
   * A public link is used only with allowPublic, after the person agreed to it.
   */
  uploadPhoto(token, patientName, { allowPublic = false } = {}) {
    if (!this.photoData) return Promise.reject(new Error('No photo data to upload'));
    if (this.uploadResult) return Promise.resolve(this.uploadResult);
    if (this.uploading) return this.uploading;

    const config = this.getCloudinaryConfig();
    const photo = this.photoData;
    const uploading = (config
      ? (allowPublic ? this.uploadPhotoToCloudinary(config) : this.uploadProtected(token, config))
      : this.uploadPhotoToBackend(token, patientName)
    ).then(result => {
      if (this.photoData === photo) this.uploadResult = result;
      return result;
    }).finally(() => {
      if (this.uploading === uploading) this.uploading = null;
    });
    this.uploading = uploading;
    return uploading;
  }

  /**
   * Send a form, giving up after a while so that the page never hangs
   */
  async postForm(url, formData) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), UPLOAD_TIMEOUT_MS);
    try {
      const response = await fetch(url, { method: 'POST', body: formData, signal: controller.signal });
      return { response, result: await response.json().catch(() => ({})) };
    } catch (error) {
      throw new Error('Photo upload failed. Check the internet and tap Retry; your photo is kept. फोटो अपलोड नहीं हुई। इंटरनेट जांचें और फिर कोशिश करें; आपकी फोटो सुरक्षित है।');
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * Upload so that only this site can show the photo. The server allows each
   * upload; its secret never comes here.
   * If this site or Cloudinary does not offer it, the error has needsConsent:
   * the page then asks before the photo gets a public link.
   */
  async uploadProtected(token, { cloudName }) {
    const ticket = await this.getUploadTicket(token);
    if (!ticket || ticket.url !== `https://api.cloudinary.com/v1_1/${cloudName}/image/upload`) throw this.noProtection();

    const formData = new FormData();
    Object.entries(ticket.fields).forEach(([name, value]) => formData.append(name, value));
    formData.append('file', this.photoData, 'emergency.jpg');
    const { response, result } = await this.postForm(ticket.url, formData);
    if (!response.ok || result.public_id !== ticket.fields.public_id || result.type !== 'authenticated' || result.bytes === 0) {
      console.warn('Protected upload was refused:', response.status);
      throw this.noProtection();
    }
    const link = window.location.origin + ticket.viewPath;
    return { success: true, photoUrl: link, secureUrl: link, linkDays: ticket.linkDays };
  }

  noProtection() {
    const error = new Error('The photo was not sent: it cannot be protected right now. Try again, or send it with a public link. फोटो नहीं भेजी गई: अभी इसे सुरक्षित नहीं किया जा सकता। फिर कोशिश करें, या सार्वजनिक लिंक से भेजें।');
    error.needsConsent = true;
    return error;
  }

  async getUploadTicket(token) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), TICKET_WAIT_MS);
    try {
      const response = await window.QRLink.post('/api/scan/photos/sign', token, {}, { signal: controller.signal });
      const ticket = await response.json();
      return response.ok && ticket.protected === true ? ticket : null;
    } catch (error) {
      return null;
    } finally {
      clearTimeout(timer);
    }
  }

  async uploadPhotoToCloudinary({ url, preset, cloudName }) {
    const formData = new FormData();
    formData.append('file', this.photoData, `emergency-${Date.now()}.jpg`);
    formData.append('upload_preset', preset);

    const { response, result } = await this.postForm(url, formData);
    if (!response.ok) {
      const reason = (result.error && result.error.message) || `error ${response.status}`;
      throw new Error(`Photo upload failed: Cloudinary says "${reason}". Your photo is kept. फोटो अपलोड नहीं हुई; आपकी फोटो सुरक्षित है।`);
    }
    const isPhoto = (!result.resource_type || result.resource_type === 'image')
      && (!result.format || /^(jpe?g|png|webp|avif)$/.test(result.format))
      && result.bytes !== 0 && result.width !== 0 && result.height !== 0;
    if (!isPhoto || !this.isCloudinaryImageUrl(result.secure_url, cloudName)) {
      throw new Error('Photo upload failed: Cloudinary did not return a valid photo link. Your photo is kept. फोटो अपलोड नहीं हुई; आपकी फोटो सुरक्षित है।');
    }
    return {
      success: true,
      photoUrl: result.secure_url,
      secureUrl: result.secure_url,
      // Lets the server delete the photo when the owner deletes the QR
      record: result.signature && { publicId: result.public_id, version: result.version, signature: result.signature }
    };
  }

  /**
   * Only an https link to this site's own Cloudinary account may be shared
   */
  isCloudinaryImageUrl(value, cloudName) {
    try {
      const url = new URL(value);
      return url.protocol === 'https:' && url.host === 'res.cloudinary.com'
        && url.pathname.startsWith(`/${cloudName}/image/upload/`);
    } catch (error) {
      return false;
    }
  }

  /**
   * Upload photo to our own backend and get a link that opens once.
   * Used when Cloudinary is not configured; needs a host with a real disk.
   */
  async uploadPhotoToBackend(token, patientName) {
    const formData = new FormData();
    formData.append('photo', this.photoData, `emergency-${Date.now()}.jpg`);
    formData.append('token', token);
    formData.append('patientName', patientName || '');
    formData.append('timestamp', new Date().toISOString());

    const { response, result } = await this.postForm((window.API_BASE || '') + '/api/upload-photo', formData);
    if (response.status === 503) throw new Error(CLOUDINARY_SETUP_ERROR);
    if (!response.ok || !result.secureUrl) {
      throw new Error(`Photo upload failed: ${result.error || `error ${response.status}`}`);
    }
    return {
      success: true,
      oneTime: true,
      photoUrl: result.secureUrl,
      secureUrl: result.secureUrl
    };
  }

  // ============================================
  // SHARING
  // ============================================

  /**
   * Generate photo sharing message
   * @param {Object} [details] - bloodGroup and contactNames, when known.
   *   Phone numbers stay out: the scan page never reveals them.
   */
  generatePhotoMessage(patientName, photoUrl, mapsUrl, details = {}) {
    const lines = ['🚨 EMERGENCY - Accident Photo Alert', ''];
    if (patientName) lines.push(`Patient: ${patientName}`);
    if (details.bloodGroup) lines.push(`Blood Group: ${details.bloodGroup}`);
    if (details.contactNames && details.contactNames.length) {
      lines.push(`Emergency contacts: ${details.contactNames.join(', ')}`);
    }
    lines.push(`Time: ${new Date().toLocaleString()}`);
    lines.push('', 'Photo:', photoUrl, '', '📍 Location:', mapsUrl);
    return lines.join('\n');
  }

  /**
   * Get current location for photo sharing
   */
  async getLocationData() {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error('Geolocation not supported'));
        return;
      }

      navigator.geolocation.getCurrentPosition(
        (position) => {
          resolve({
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
            mapsUrl: `https://maps.google.com/?q=${position.coords.latitude},${position.coords.longitude}`
          });
        },
        (error) => {
          reject(error);
        },
        {
          enableHighAccuracy: true,
          timeout: 10000,
          maximumAge: 0
        }
      );
    });
  }

  /**
   * Prepare the photo message for each selected contact
   * @param {Object} [details] - See generatePhotoMessage. May also hold
   *   location, a promise from getLocationData() that was started earlier.
   */
  async sharePhotoToAllContacts(patientName, contacts, photoUrl, secureUrl, details = {}) {
    let mapsUrl = 'Location not available';
    let hasLocation = false;
    let locationErrorCode = null;

    try {
      // GPS has its own limit, but that does not run while the browser is
      // still asking for permission. The photo must not wait for an answer.
      const locationData = await Promise.race([
        details.location || this.getLocationData(),
        new Promise((resolve, reject) => setTimeout(() => reject(Object.assign(new Error('Location took too long'), { code: 3 })), LOCATION_WAIT_MS))
      ]);
      mapsUrl = locationData.mapsUrl;
      hasLocation = true;
    } catch (error) {
      console.warn('Unable to retrieve location for photo share:', error.message);
      locationErrorCode = error.code;
    }

    const message = this.generatePhotoMessage(patientName, secureUrl || photoUrl, mapsUrl, details);
    const result = navigator.onLine
      ? await this.sharePhotoOnline(patientName, contacts, message, photoUrl)
      : await this.sharePhotoSMS(patientName, contacts, message);
    return { ...result, hasLocation, locationErrorCode };
  }

  /**
   * Share photo via WhatsApp (online)
   */
  async sharePhotoOnline(patientName, contacts, message, photoUrl) {
    if (!contacts || contacts.length === 0) {
      throw new Error('No emergency contacts selected for photo share');
    }

    const { ready, failed } = window.prepareWhatsAppContacts(contacts);
    const chats = ready.map(contact => ({
      contact: contact.name,
      method: 'WhatsApp',
      status: 'ready',
      url: `https://wa.me/${contact.number}?text=${encodeURIComponent(message)}`
    }));
    for (let i = 0; i < chats.length; i++) {
      // Browsers often allow only one new window per tap. Chats that were
      // blocked stay 'ready', so the page can offer a button for each.
      if (!window.open(chats[i].url, '_blank')) break;
      chats[i].status = 'opened';
      if (i < chats.length - 1) {
        await new Promise(resolve => setTimeout(resolve, 500));
      }
    }

    const opened = chats.filter(chat => chat.status === 'opened').length;
    return {
      success: true,
      method: 'WhatsApp',
      results: chats.concat(failed),
      message: `Opened WhatsApp chat for ${opened} selected contact(s)`
    };
  }

  /**
   * Prepare an SMS for each contact (offline). The page shows a button for each.
   */
  async sharePhotoSMS(patientName, contacts, message) {
    return {
      success: true,
      method: 'SMS',
      results: contacts.map(contact => ({
        contact: contact.name,
        method: 'SMS',
        status: 'ready',
        url: `sms:${contact.phone}?body=${encodeURIComponent(message)}`
      })),
      message: 'Tap a contact to send the photo link by SMS'
    };
  }

  /**
   * Complete photo capture and sharing workflow
   */
  async captureAndSharePhoto(token, patientName, contacts) {
    try {
      await this.capturePhoto();
      const uploadResult = await this.uploadPhoto(token, patientName);
      const shareResult = await this.sharePhotoToAllContacts(
        patientName,
        contacts,
        uploadResult.photoUrl,
        uploadResult.secureUrl
      );

      return {
        success: true,
        photoUrl: uploadResult.photoUrl,
        secureUrl: uploadResult.secureUrl,
        viewToken: null,
        shareResult: shareResult
      };
    } catch (error) {
      throw new Error(`Photo capture and sharing failed: ${error.message}`);
    }
  }

  /**
   * Clear photo data
   */
  clearPhoto() {
    this.photoData = null;
    this.photoUrl = null;
    this.uploadResult = null;
    this.uploading = null;
  }
}

// Export for use in other files
window.EmergencyCameraService = EmergencyCameraService;
