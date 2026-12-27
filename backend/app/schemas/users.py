"""QR Emergency Alert System - User Endpoint Schemas

Pydantic models for user data retrieval and location logging.
"""

import re

from pydantic import BaseModel, Field, field_validator

from app.schemas.registration import GovernmentHelpline


class PublicEmergencyContact(BaseModel):
    """Emergency contact with base64-encoded phone number.

    The phone number is base64-encoded so that the frontend can
    decode it and create tel: links without exposing the number
    as visible text on the page.
    """
    name: str
    phoneEncoded: str


class PublicUserResponse(BaseModel):
    """Response body for GET /api/users/{token}/public."""
    fullName: str
    bloodGroup: str
    emergencyContacts: list[PublicEmergencyContact]
    governmentHelplines: list[GovernmentHelpline]


class LocationRequest(BaseModel):
    """Request body for POST /api/users/{token}/location.

    All fields are optional because the frontend sends whatever
    geolocation data is available.
    """
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    mapsUrl: str | None = Field(default=None, max_length=200)

    @field_validator("mapsUrl")
    @classmethod
    def only_google_maps(cls, value: str | None) -> str | None:
        """Do not store links to other sites."""
        if value and not re.match(r"https://maps\.google\.com(/|$)", value):
            raise ValueError("mapsUrl must be a Google Maps link")
        return value


class PhotoRecord(BaseModel):
    """What Cloudinary answered to an upload, so that the photo can be deleted later."""

    publicId: str = Field(min_length=1, max_length=255)
    version: int = Field(ge=0)
    signature: str = Field(min_length=40, max_length=64)


class QRCodeRequest(BaseModel):
    """The code of a QR in the body, so that it is in no address and no access log."""

    token: str = Field(max_length=4096)


class ScanLocationRequest(LocationRequest, QRCodeRequest):
    """Request body for POST /api/scan/location."""


class ScanPhotoRecord(PhotoRecord, QRCodeRequest):
    """Request body for POST /api/scan/photos."""


class LocationResponse(BaseModel):
    """Response body for POST /api/users/{token}/location."""
    ok: bool
