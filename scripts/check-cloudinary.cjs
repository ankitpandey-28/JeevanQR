// Checks the Cloudinary settings with one REAL upload of a tiny test picture.
// Run from the project folder: node scripts/check-cloudinary.cjs
// It uses the site's own config.js and upload code, and needs no API secret.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const TEST_JPEG = '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABQODxIPDRQSEBIXFRQYHjIhHhwcHj0sLiQySUBMS0dARkVQWnNiUFVtVkVGZIhlbXd7gYKBTmCNl4x9lnN+gXz/2wBDARUXFx4aHjshITt8U0ZTfHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHx8fHz/wAARCAAwAEADASIAAhEBAxEB/8QAGAABAQEBAQAAAAAAAAAAAAAAAAUCAwb/xAAnEAABAgMHBAMAAAAAAAAAAAAAAgMBERUEUmSRotHhEjRzsRNRYf/EABoBAAMAAwEAAAAAAAAAAAAAAAAEBQEDBgL/xAAiEQACAAYBBQEAAAAAAAAAAAAAAQMEERQVUQIyUpGh0XH/2gAMAwEAAhEDEQA/AJoALROAK1ExGjkUTEaORDIy3d6fwYtouiSCtRMRo5FExGjkMjLd3p/AtouiSDTyPieW3OfSqKZ/cjI8mmqo0NUAAMmD1gAOELwAAAeYtfdv+RXs5HW192/5FezkdvC6OP4Q+XUwADYeS5WbPcdyhuKzZ7juUNyGCZi5fT8jN1ELlZs9x3KG4rNnuO5Q3IYDFy+n5C6iG31wcfcWmclKjGE/2JgAopLiKIXbq6n/2Q==';

async function main() {
  const window = {};
  const context = vm.createContext({ window, fetch, FormData, URL, AbortController, setTimeout, clearTimeout, console });
  for (const file of ['config', 'emergency-camera']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../frontend/js', `${file}.js`), 'utf8'), context);
  }
  const service = new window.EmergencyCameraService();
  const config = service.getCloudinaryConfig();
  if (!config) {
    throw new Error('BLOCKED: put your unsigned upload preset in frontend/js/config.js first. Nothing was uploaded.');
  }

  service.photoData = new Blob([Buffer.from(TEST_JPEG, 'base64')], { type: 'image/jpeg' });
  const { secureUrl } = await service.uploadPhotoToCloudinary(config);
  const photo = await fetch(secureUrl);
  const type = photo.headers.get('content-type') || '';
  if (!photo.ok || !type.startsWith('image/')) {
    throw new Error(`FAIL: uploaded, but the link does not open as a photo (${photo.status} ${type}): ${secureUrl}`);
  }
  console.log(`PASS: a real upload to "${config.cloudName}" worked and the link opens (${type}).`);
  console.log(secureUrl);
  console.log('Delete this test picture in the Cloudinary Media Library.');
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
