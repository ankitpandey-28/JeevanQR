/**
 * Location Sharing Service
 * Handles location sharing via internet and SMS fallback
 */

// Shown to the helper when GPS fails, by GeolocationPositionError code
const LOCATION_ERRORS = {
  1: 'Location permission was denied. Allow location access and try again. लोकेशन की अनुमति नहीं मिली। अनुमति दें और फिर कोशिश करें।',
  2: 'Your position could not be found. Turn on GPS and try again. आपकी स्थिति नहीं मिली। GPS चालू करें और फिर कोशिश करें।',
  3: 'GPS took too long. Move to an open area and try again. GPS में बहुत समय लगा। खुली जगह पर जाकर फिर कोशिश करें।'
};

// The browser's own GPS limit does not run while it is asking for permission
const LOCATION_ANSWER_MS = 30000;

class LocationSharingService {
  constructor() {
    this.isOnline = navigator.onLine;
    this.locationData = null;
  }

  /**
   * Check if device is online
   */
  checkConnectivity() {
    this.isOnline = navigator.onLine;
    return this.isOnline;
  }

  /**
   * Get current GPS location
   */
  async getCurrentLocation() {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error('This device does not support location. यह डिवाइस लोकेशन की सुविधा नहीं देता।'));
        return;
      }

      navigator.geolocation.getCurrentPosition(
        (position) => {
          const { latitude, longitude } = position.coords;
          this.locationData = {
            latitude,
            longitude,
            accuracy: position.coords.accuracy,
            timestamp: new Date().toISOString(),
            mapsUrl: `https://maps.google.com/?q=${latitude},${longitude}`,
            coordinates: `${latitude},${longitude}`
          };
          resolve(this.locationData);
        },
        (error) => {
          reject(new Error(LOCATION_ERRORS[error.code] || error.message));
        },
        {
          enableHighAccuracy: true,
          timeout: 10000,
          maximumAge: 0
        }
      );
      setTimeout(() => reject(new Error(LOCATION_ERRORS[3])), LOCATION_ANSWER_MS);
    });
  }

  /**
   * Generate location message for sharing
   */
  generateLocationMessage(patientName, includeMapsUrl = true) {
    if (!this.locationData) {
      throw new Error('Location data not available');
    }

    let message = `🚨 EMERGENCY ALERT 🚨\n\n`;
    message += `Patient: ${patientName}\n\n`;

    if (includeMapsUrl && this.locationData.mapsUrl) {
      message += `📍 Live Location:\n${this.locationData.mapsUrl}\n\n`;
    }

    message += `Accuracy: ±${Math.round(this.locationData.accuracy)}m\n`;
    message += `Time: ${new Date(this.locationData.timestamp).toLocaleString()}`;

    return message;
  }

  /**
   * Share location via internet using WhatsApp link
   */
  async shareLocationOnline(patientName, contacts) {
    try {
      const message = this.generateLocationMessage(patientName);
      const results = [];

      if (contacts && contacts.length > 0) {
        const { ready, failed } = window.prepareWhatsAppContacts(contacts);
        const chats = this.whatsAppChats(ready, message);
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
          opened: opened > 0,
          results: chats.concat(failed),
          message: `Opened WhatsApp chat for ${opened} selected contact(s)`
        };
      }

      const whatsappUrl = `https://wa.me/?text=${encodeURIComponent(message)}`;
      const opened = window.open(whatsappUrl, '_blank');
      if (!opened) {
        window.location.href = whatsappUrl;
      }

      return {
        success: true,
        method: 'WhatsApp',
        message: 'Opened WhatsApp share window. Select the recipient manually.'
      };
    } catch (error) {
      throw new Error(`Online sharing failed: ${error.message}`);
    }
  }

  /**
   * Describe one WhatsApp chat per contact, all with the same message
   */
  whatsAppChats(ready, message) {
    return ready.map(contact => ({
      contact: contact.name,
      method: 'WhatsApp',
      status: 'ready',
      url: `https://wa.me/${contact.number}?text=${encodeURIComponent(message)}`
    }));
  }

  /**
   * Generate SMS links for offline sharing
   */
  generateSMSLinks(patientName, contacts) {
    if (!this.locationData) {
      throw new Error('Location data not available');
    }

    const message = this.generateLocationMessage(patientName);
    const smsLinks = [];

    contacts.forEach(contact => {
      if (contact.phone) {
        // Create SMS link with URL encoding
        const smsUrl = `sms:${contact.phone}?body=${encodeURIComponent(message)}`;
        smsLinks.push({
          name: contact.name,
          phone: contact.phone,
          smsUrl: smsUrl
        });
      }
    });

    return smsLinks;
  }

  /**
   * Share location via SMS (offline fallback)
   */
  shareLocationViaSMS(patientName, contacts) {
    try {
      const smsLinks = this.generateSMSLinks(patientName, contacts);
      
      if (smsLinks.length === 0) {
        throw new Error('No valid contacts for SMS');
      }

      return {
        success: true,
        method: 'SMS',
        links: smsLinks,
        message: 'Click on contacts to send location via SMS'
      };
    } catch (error) {
      throw new Error(`SMS sharing failed: ${error.message}`);
    }
  }

  /**
   * Hand the captured location to WhatsApp, or to SMS when offline.
   * Call getCurrentLocation() first: this never asks for GPS again, and
   * nothing is sent until the helper presses Send.
   */
  autoShareToAllContacts(patientName, contacts) {
    if (!this.checkConnectivity()) {
      return this.shareLocationViaSMS(patientName, contacts);
    }

    const message = this.generateLocationMessage(patientName);
    const { ready, failed } = window.prepareWhatsAppContacts(contacts, false);
    const pickerUrl = `https://wa.me/?text=${encodeURIComponent(message)}`;
    return {
      success: true,
      method: 'WhatsApp',
      opened: !!window.open(pickerUrl, '_blank'),
      pickerUrl: pickerUrl,
      results: this.whatsAppChats(ready, message).concat(failed)
    };
  }

  /**
   * Get formatted location for display
   */
  getFormattedLocation() {
    if (!this.locationData) return null;
    
    return {
      coordinates: this.locationData.coordinates,
      accuracy: `±${Math.round(this.locationData.accuracy)}m`,
      time: new Date(this.locationData.timestamp).toLocaleTimeString(),
      mapsUrl: this.locationData.mapsUrl
    };
  }
}

// Export for use in other files
window.LocationSharingService = LocationSharingService;
