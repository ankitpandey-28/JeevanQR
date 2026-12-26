"""QR Emergency Alert System - Validation Functions

Phone validation and cleaning utilities used during user registration.
"""

import re


def is_valid_indian_phone(phone: str) -> bool:
    """Validate an emergency contact's phone number (India only).

    Accepts a 3-digit short code such as 112, or a 10-digit Indian number with
    an optional +91, 91 or 0 in front. Matches the frontend check.

    Args:
        phone: Phone number string to validate.

    Returns:
        True if the number is well formed.
    """
    digits = _digits_if_well_formed(phone)
    if phone and phone.strip().startswith("+"):
        return re.fullmatch(r"91[1-9]\d{9}", digits) is not None
    return re.fullmatch(r"\d{3}|(91|0)?[1-9]\d{9}", digits) is not None


def is_valid_helpline_number(number: str) -> bool:
    """Validate a helpline: 3-13 digits, so 112, 1091 and 1800 numbers all pass.

    A number written with + must be Indian.
    """
    digits = _digits_if_well_formed(number)
    if number and number.strip().startswith("+"):
        return re.fullmatch(r"91\d{8,11}", digits) is not None
    return 3 <= len(digits) <= 13


def _digits_if_well_formed(phone: str) -> str:
    """Return the digits, or an empty string if other characters are present."""
    if not phone or not re.fullmatch(r"[0-9+()\-\s]+", phone):
        return ""
    return clean_phone_number(phone)


def clean_phone_number(phone: str) -> str:
    """Clean phone number to digits only.

    Args:
        phone: Phone number string to clean.

    Returns:
        String containing only digit characters.
    """
    return re.sub(r"\D", "", phone)
