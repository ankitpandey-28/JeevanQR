"""QR Emergency Alert System - Validation Functions

Phone validation and cleaning utilities used during user registration.
"""

import re


def is_valid_indian_phone(phone: str) -> bool:
    """Validate an emergency contact's phone number.

    Accepts a 3-digit short code or a 10-13 digit number, optionally written
    with +, spaces, hyphens or brackets. Matches the frontend check.

    Args:
        phone: Phone number string to validate.

    Returns:
        True if the number is well formed.
    """
    digits = _digits_if_well_formed(phone)
    return len(digits) == 3 or 10 <= len(digits) <= 13


def is_valid_helpline_number(number: str) -> bool:
    """Validate a helpline: 3-13 digits, so 112, 1091 and 1800 numbers all pass."""
    return 3 <= len(_digits_if_well_formed(number)) <= 13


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
