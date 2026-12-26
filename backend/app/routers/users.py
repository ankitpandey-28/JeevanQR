import hashlib
import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import (
    delete_all_data,
    get_user,
    is_revoked,
    log_accident_location,
)
from app.schemas.users import LocationRequest
from app.services.user_lookup import find_user
from app.utils.helpers import encode_base64

router = APIRouter(tags=["Users"])

@router.get('/api/users/{token}/public', summary="Get public user info", description="Retrieve public user information including name, blood group, base64-encoded emergency contacts, and government helplines.")
async def get_public_user(token: str):
    if is_revoked(token):
        return JSONResponse(content={'error': 'The owner has deleted this QR code. इस QR कोड को इसके मालिक ने हटा दिया है।'}, status_code=410)
    user = find_user(token)
    if not user:
        return JSONResponse(content={'error': 'User not found'}, status_code=404)
    
    return {
        'fullName': user['fullName'],
        'bloodGroup': user['bloodGroup'],
        'emergencyContacts': [
            {'name': c['name'], 'phoneEncoded': encode_base64(c['phone'])}
            for c in user['emergencyContacts']
        ],
        'governmentHelplines': user.get('governmentHelplines', [])
    }

@router.post('/api/users/{token}/location', summary="Log accident location", description="Log an accident location report for the given user. All fields are optional.")
async def post_location(token: str, body: LocationRequest):
    user = find_user(token)
    if not user:
        return JSONResponse(content={'error': 'User not found'}, status_code=404)
    
    log_accident_location(token, {
        'userName': user['fullName'],
        'latitude': body.latitude,
        'longitude': body.longitude,
        'mapsUrl': body.mapsUrl,
        'reportedAt': datetime.now(timezone.utc).isoformat()
    })
    
    return {'ok': True}

@router.delete('/api/users/{token}', summary="Delete all data", description="Delete the details, locations and photos stored for a QR code and stop the QR from working. Needs the delete code given at registration.")
async def delete_user_data(token: str, x_manage_key: str = Header(default='')):
    if settings.is_serverless:
        # Memory is lost between requests here, so a deletion would not last
        return JSONResponse(content={'error': 'This server has no permanent storage, so it cannot switch off a QR code. Remove and destroy the printed QR. यह सर्वर QR कोड बंद नहीं कर सकता। छपा हुआ QR हटाकर नष्ट कर दें।'}, status_code=501)

    stored = (get_user(token) or {}).get('manageKeyHash', '')
    given = hashlib.sha256(x_manage_key.encode()).hexdigest()
    if not stored or not hmac.compare_digest(stored, given):
        return JSONResponse(content={'error': 'Wrong QR link or delete code. QR लिंक या डिलीट कोड गलत है।'}, status_code=403)

    deleted = delete_all_data(token)
    if deleted is None:
        return JSONResponse(content={'error': 'The data could not be deleted completely. Please try again. डेटा पूरी तरह नहीं हट सका। कृपया फिर कोशिश करें।'}, status_code=500)
    return {'deleted': True, **deleted}
