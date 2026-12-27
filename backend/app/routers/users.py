import hashlib
import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse

from app import storage
from app.config import settings
from app.database import delete_all_data, get_user
from app.db.repository import PHOTO_LINK_DAYS
from app.schemas.users import LocationRequest, PhotoRecord, QRCodeRequest, ScanLocationRequest, ScanPhotoRecord
from app.services import cloudinary_service
from app.utils.helpers import encode_base64

router = APIRouter(tags=["Users"])

WRONG_CODE = 'Wrong QR link or delete code. QR लिंक या डिलीट कोड गलत है।'

@router.get('/api/users/{token}/public', summary="Get public user info", description="Retrieve public user information including name, blood group, base64-encoded emergency contacts, and government helplines.")
async def get_public_user(token: str):
    status, user, verified = await storage.find(token)
    if status == 'revoked':
        return JSONResponse(content={'error': 'The owner has deleted this QR code. इस QR कोड को इसके मालिक ने हटा दिया है।'}, status_code=410)
    if not user:
        return JSONResponse(content={'error': 'User not found'}, status_code=404)
    
    return {
        'fullName': user['fullName'],
        'bloodGroup': user['bloodGroup'],
        'emergencyContacts': [
            {'name': c['name'], 'phoneEncoded': encode_base64(c['phone'])}
            for c in user['emergencyContacts']
        ],
        'governmentHelplines': user.get('governmentHelplines', []),
        'verified': verified
    }

@router.post('/api/users/{token}/location', summary="Log accident location", description="Log an accident location report for the given user. All fields are optional.")
async def post_location(token: str, body: LocationRequest):
    user = (await storage.find(token)).user
    if not user:
        return JSONResponse(content={'error': 'User not found'}, status_code=404)
    
    await storage.add_location(token, {
        'userName': user['fullName'],
        'latitude': body.latitude,
        'longitude': body.longitude,
        'mapsUrl': body.mapsUrl,
        'reportedAt': datetime.now(timezone.utc).isoformat()
    })
    
    return {'ok': True}


@router.post('/api/users/{token}/photos/sign', summary="Allow a protected photo upload", description="Return a signed form for one upload to Cloudinary, and the link under which only this site shows the photo.")
async def sign_photo(token: str):
    if not settings.uses_postgres or not cloudinary_service.is_configured():
        return {'protected': False}
    if (await storage.find(token)).status != 'active':
        return JSONResponse(content={'error': 'User not found'}, status_code=404)
    started = await storage.start_protected_photo(token)
    if not started:  # An old QR that is not stored here, or too many photos
        return {'protected': False}
    view_token, form = started
    return {'protected': True, **form, 'viewPath': f'/photo/{view_token}', 'linkDays': PHOTO_LINK_DAYS}


@router.post('/api/users/{token}/photos', summary="Remember an uploaded photo", description="Link a Cloudinary photo to a QR code, so that it is deleted with it. Needs the signature from Cloudinary's upload answer.")
async def remember_photo(token: str, body: PhotoRecord):
    if not settings.uses_postgres or not cloudinary_service.is_configured():
        return {'recorded': False}  # This server could not delete it anyway
    if not cloudinary_service.is_genuine_upload(body.publicId, body.version, body.signature):
        return JSONResponse(content={'error': 'Not a photo uploaded to this site'}, status_code=400)
    return {'recorded': await storage.add_cloudinary_photo(token, body.publicId)}

@router.delete('/api/users/{token}', summary="Delete all data", description="Delete the details, locations and photos stored for a QR code and stop the QR from working. Needs the delete code given at registration.")
async def delete_user_data(token: str, x_manage_key: str = Header(default='')):
    if settings.uses_postgres:
        deleted = await storage.delete(token, x_manage_key)
        if deleted is None:
            return JSONResponse(content={'error': WRONG_CODE}, status_code=403)
        return {'deleted': True, **deleted}

    if settings.is_serverless:
        # Memory is lost between requests here, so a deletion would not last
        return JSONResponse(content={'error': 'This server has no permanent storage, so it cannot switch off a QR code. Remove and destroy the printed QR. यह सर्वर QR कोड बंद नहीं कर सकता। छपा हुआ QR हटाकर नष्ट कर दें।'}, status_code=501)

    stored = (get_user(token) or {}).get('manageKeyHash', '')
    given = hashlib.sha256(x_manage_key.encode()).hexdigest()
    if not stored or not hmac.compare_digest(stored, given):
        return JSONResponse(content={'error': WRONG_CODE}, status_code=403)

    deleted = delete_all_data(token)
    if deleted is None:
        return JSONResponse(content={'error': 'The data could not be deleted completely. Please try again. डेटा पूरी तरह नहीं हट सका। कृपया फिर कोशिश करें।'}, status_code=500)
    return {'deleted': True, **deleted}


# The same with the code in the body: an address, and with it the code, ends up in access logs.
# The site's own pages use only these. The ones above stay for pages that are still open or cached.

@router.post('/api/scan', summary="Get public user info", description="Like GET /api/users/{token}/public, with the code of the QR in the body.")
async def scan(body: QRCodeRequest):
    return await get_public_user(body.token)


@router.post('/api/scan/location', summary="Log accident location", description="Like POST /api/users/{token}/location, with the code of the QR in the body.")
async def scan_location(body: ScanLocationRequest):
    return await post_location(body.token, body)


@router.post('/api/scan/photos/sign', summary="Allow a protected photo upload", description="Like POST /api/users/{token}/photos/sign, with the code of the QR in the body.")
async def scan_sign_photo(body: QRCodeRequest):
    return await sign_photo(body.token)


@router.post('/api/scan/photos', summary="Remember an uploaded photo", description="Like POST /api/users/{token}/photos, with the code of the QR in the body.")
async def scan_remember_photo(body: ScanPhotoRecord):
    return await remember_photo(body.token, body)


@router.post('/api/scan/delete', summary="Delete all data", description="Like DELETE /api/users/{token}, with the code of the QR in the body. Needs the delete code.")
async def scan_delete(body: QRCodeRequest, x_manage_key: str = Header(default='')):
    return await delete_user_data(body.token, x_manage_key)
