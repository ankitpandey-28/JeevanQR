import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from app import storage
from app.schemas.users import QRCodeRequest
from app.services.qr_service import generate_qr_png
from app.services.site_url import SiteUrlError, build_scan_url

logger = logging.getLogger(__name__)

router = APIRouter(tags=["QR Code"])

@router.get('/api/qr/{token}', summary="Generate QR code", description="Generate a QR code PNG image for the given user token. The QR code encodes the public scan URL.")
async def get_qr(token: str, request: Request):
    if (await storage.find(token)).status != "active":
        return Response(content='Unknown QR code', status_code=404)
    
    try:
        public_url = build_scan_url(token, str(request.base_url))
    except SiteUrlError as error:
        # No QR code is better than a printed one that nobody can open
        logger.error("Cannot create QR code: %s", error)
        return JSONResponse(content={'error': 'QR codes are unavailable because the permanent address of this site (SITE_URL) is not set up correctly. QR कोड अभी उपलब्ध नहीं है।'}, status_code=503)

    try:
        qr_buffer = generate_qr_png(public_url)
    except ValueError:  # More than the largest QR code can hold
        return JSONResponse(content={'error': 'Too many details for one QR code. एक QR कोड के लिए जानकारी ज़्यादा है।'}, status_code=400)
    return Response(
        content=qr_buffer,
        media_type='image/png',
        # Not cached: the address inside changes if SITE_URL does
        headers={'Cache-Control': 'no-store'}
    )


@router.post('/api/scan/qr', summary="Generate QR code", description="Like GET /api/qr/{token}, with the code of the QR in the body.")
async def scan_qr(body: QRCodeRequest, request: Request):
    return await get_qr(body.token, request)
