import base64
import hashlib
import logging
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app import storage
from app.config import settings
from app.database import save_user
from app.schemas.registration import RegisterRequest
from app.services.qr_service import generate_qr_png
from app.services.site_url import SiteUrlError, build_scan_url, scan_path
from app.services.token_service import encode_user_token
from app.services.validation import (
    clean_phone_number,
    is_valid_helpline_number,
    is_valid_indian_phone,
)

router = APIRouter(tags=["Registration"])
logger = logging.getLogger(__name__)

BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"}
MAX_NAME_LENGTH = 80
MAX_ENTRIES = 20
# Everything is stored inside the QR. Beyond this it is too dense to scan, and
# past about 2300 characters no QR can be made at all.
MAX_TOKEN_LENGTH = 1800
NO_DATABASE = 'New QR codes cannot be made right now. Please try again later. अभी नया QR कोड नहीं बन सकता। कृपया बाद में कोशिश करें।'
TOO_LONG = 'Too many details for one QR code. Use fewer contacts or shorter names. एक QR कोड के लिए जानकारी ज़्यादा है। कम संपर्क या छोटे नाम रखें।'

@router.post('/api/register', summary="Register a new user", description="Register a new user with emergency contacts and government helplines. Returns a self-contained token, a public scan URL, and the QR code image as a data: URL.")
async def register(request: RegisterRequest, http: Request):
    # Validate required fields
    if not request.fullName.strip() or not request.bloodGroup.strip():
        return JSONResponse(content={'error': 'Missing required fields. सभी जानकारी आवश्यक है।'}, status_code=400)
    
    # Validate emergency contacts (must be non-empty list)
    if not request.emergencyContacts or len(request.emergencyContacts) == 0:
        return JSONResponse(content={'error': 'At least one emergency contact is required. कम से कम एक आपातकालीन संपर्क आवश्यक है।'}, status_code=400)
    
    # Validate government helplines (must be non-empty list)
    if not request.governmentHelplines or len(request.governmentHelplines) == 0:
        return JSONResponse(content={'error': 'At least one government helpline is required. कम से कम एक सरकारी हेल्पलाइन आवश्यक है।'}, status_code=400)
    
    if request.bloodGroup.strip().upper() not in BLOOD_GROUPS:
        return JSONResponse(content={'error': 'Unknown blood group. अमान्य ब्लड ग्रुप।'}, status_code=400)

    names = [request.fullName, *(c.name for c in request.emergencyContacts), *(h.name for h in request.governmentHelplines)]
    if max(len(request.emergencyContacts), len(request.governmentHelplines)) > MAX_ENTRIES or max(map(len, names)) > MAX_NAME_LENGTH:
        return JSONResponse(content={'error': TOO_LONG}, status_code=400)

    # Validate each emergency contact
    for contact in request.emergencyContacts:
        if not contact.name.strip() or not contact.phone or not is_valid_indian_phone(contact.phone):
            return JSONResponse(content={'error': 'Invalid emergency contact information. अमान्य आपातकालीन संपर्क जानकारी।'}, status_code=400)
    
    # Validate each government helpline
    for helpline in request.governmentHelplines:
        if not helpline.name.strip() or not helpline.number or not is_valid_helpline_number(helpline.number):
            return JSONResponse(content={'error': 'Invalid government helpline information. अमान्य सरकारी हेल्पलाइन जानकारी।'}, status_code=400)
    
    # Create user record
    user = {
        'fullName': request.fullName.strip(),
        'bloodGroup': request.bloodGroup.strip().upper(),
        'emergencyContacts': [{'name': c.name.strip(), 'phone': clean_phone_number(c.phone)} for c in request.emergencyContacts],
        'governmentHelplines': [{'name': h.name.strip(), 'number': clean_phone_number(h.number)} for h in request.governmentHelplines],
        'createdAt': datetime.now(timezone.utc).isoformat()
    }
    
    if settings.uses_postgres:
        token, manage_key = await storage.create({**user, 'noticeVersion': request.noticeVersion.strip()})
        return _answer(token, manage_key, http)

    # Without a database the QR holds the details themselves. That is only for
    # development: a public site must not print them into anybody's QR.
    if settings.is_public_site:
        logger.error('Registration refused: DATABASE_URL is not set')
        return JSONResponse(content={'error': NO_DATABASE}, status_code=503)

    token = encode_user_token(user)
    if len(token) > MAX_TOKEN_LENGTH:
        return JSONResponse(content={'error': TOO_LONG}, status_code=400)

    # Only the owner gets this code; the QR does not contain it. Without
    # permanent storage nothing can be deleted later, so none is given.
    manage_key = None if settings.is_serverless else secrets.token_urlsafe(12)
    if manage_key:
        user['manageKeyHash'] = hashlib.sha256(manage_key.encode()).hexdigest()
    if not save_user(token, user):
        manage_key = None  # It would stop working at the next restart
    
    return _answer(token, manage_key, http)


def _answer(token: str, manage_key: str | None, http: Request) -> dict:
    return {'token': token, 'publicUrl': scan_path(token), 'qrImageUrl': _picture(token, http), 'manageKey': manage_key}


def _picture(token: str, http: Request) -> str | None:
    """The picture itself. An address to fetch it from would hold the code and put it into access logs.

    The person is already stored here, so a failure must not lose the answer with the delete code.
    """
    try:
        picture = generate_qr_png(build_scan_url(token, str(http.base_url)))
    except (SiteUrlError, ValueError):
        return None  # POST /api/scan/qr tells the reason
    return f'data:image/png;base64,{base64.b64encode(picture).decode()}'
