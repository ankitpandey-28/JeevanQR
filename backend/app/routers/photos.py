import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response

from app import storage
from app.config import settings
from app.database import get_user
from app.utils.helpers import generate_token

MAX_PHOTO_BYTES = 5 * 1024 * 1024

photo_upload_field = File(...)


def looks_like_photo(contents: bytes) -> bool:
    """Check the first bytes, because the type sent by the browser can be anything."""
    return (
        contents.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"))
        or (contents[:4] == b"RIFF" and contents[8:12] == b"WEBP")
    )


def get_photo_upload(photo: UploadFile = photo_upload_field) -> UploadFile:
    return photo

photo_upload_dependency = Depends(get_photo_upload)

router = APIRouter(tags=["Photos"])

@router.post('/api/upload-photo', summary="Upload emergency photo", description="Upload an emergency photo for a registered user. Returns a one-time secure view URL.")
async def upload_photo(
    request: Request,
    photo: UploadFile = photo_upload_dependency,
    token: str = Form(...),
    patientName: str = Form(default=''),
    timestamp: str = Form(default='')
):
    # Serverless hosts have no durable disk, so the photo could never be viewed
    if settings.is_serverless:
        return JSONResponse(content={'error': 'Photo storage is not configured on this server'}, status_code=503)

    # Validate user exists (database only, not token-decode, matching original)
    user = (await storage.find(token)).user if settings.uses_postgres else get_user(token)
    if not user:
        return JSONResponse(content={'error': 'User not found'}, status_code=404)
    
    if not photo:
        return JSONResponse(content={'error': 'No photo uploaded'}, status_code=400)
    
    # Check file is image
    if not photo.content_type or not photo.content_type.startswith('image/'):
        return JSONResponse(content={'error': 'Only image files are allowed'}, status_code=400)
    
    # Check file size (5MB limit)
    contents = await photo.read(MAX_PHOTO_BYTES + 1)
    if len(contents) > MAX_PHOTO_BYTES:
        return JSONResponse(content={'error': 'File too large. Maximum 5MB.'}, status_code=400)
    
    if not looks_like_photo(contents):
        return JSONResponse(content={'error': 'The file is not a JPEG, PNG or WebP photo'}, status_code=400)

    # The name must not be guessable: the file can be opened by anyone who has it
    filename = f"emergency-{secrets.token_hex(16)}.jpg"
    
    # Save file to uploads directory
    if not settings.is_serverless:
        settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        filepath = settings.UPLOADS_DIR / filename
        filepath.write_bytes(contents)
    
    # Generate secure view token
    view_token = generate_token()
    
    # Log photo upload
    stored = await storage.add_server_photo(token, {
        'filename': filename,
        'originalName': (photo.filename or '')[:100],
        'size': len(contents),
        'patientName': patientName[:100],
        'timestamp': timestamp[:40],
        'uploadedAt': datetime.now(timezone.utc).isoformat(),
        'viewToken': view_token
    })
    if not stored:
        (settings.UPLOADS_DIR / filename).unlink(missing_ok=True)
        return JSONResponse(content={'error': 'The photo could not be linked to this QR code'}, status_code=409)
    
    photo_url = f'/uploads/{filename}'
    protocol = request.url.scheme
    host = request.headers.get('host', 'localhost:3000')
    secure_url = f'{protocol}://{host}/photo/{view_token}'
    
    return {
        'success': True,
        'photoUrl': photo_url,
        'secureUrl': secure_url,
        'viewToken': view_token,
        'message': 'Photo uploaded successfully'
    }

@router.get('/photo/{view_token}', summary="View photo", description="View an uploaded photo using its one-time view token. The link expires once the photo has been opened.")
async def view_photo(view_token: str):
    photo_info = await storage.get_photo(view_token)
    if not photo_info:
        return Response(content='Photo not found or expired', status_code=404)
    
    if photo_info.get('viewed'):
        return Response(content='Photo link expired - one-time access only', status_code=410)
    
    # The page itself does not use up the link: chat apps fetch it for previews.
    # Its script calls the endpoint below, which does.
    return FileResponse(settings.FRONTEND_DIR / 'photo-view.html')


@router.post('/api/photos/{view_token}/view', summary="Open photo once", description="Return the photo details and expire the one-time link.")
async def open_photo(view_token: str):
    photo_info = await storage.open_photo(view_token)
    if not photo_info:
        return JSONResponse(content={'error': 'Photo not found or expired'}, status_code=404)
    if photo_info.get('viewed'):
        return JSONResponse(content={'error': 'Photo link expired - one-time access only'}, status_code=410)

    protected = photo_info.get('storage') == 'protected'
    return {
        'photoUrl': f'/api/photos/{view_token}/image' if protected else f"/uploads/{photo_info['filename']}",
        'oneTime': not protected,
        'patientName': photo_info.get('patientName', ''),
        'timestamp': photo_info.get('timestamp', ''),
        'uploadedAt': photo_info.get('uploadedAt', ''),
    }


@router.get('/api/photos/{view_token}/image', summary="Protected photo", description="The photo itself, fetched from Cloudinary by this server. Works until the link ends or the QR is deleted.")
async def photo_image(view_token: str):
    contents = await storage.read_protected_photo(view_token)
    if contents is None:
        return JSONResponse(content={'error': 'Photo not found or expired'}, status_code=404)
    return Response(content=contents, media_type='image/jpeg', headers={'Cache-Control': 'no-store'})
