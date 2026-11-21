"""
Input Sanitizer & Validation Utilities

Provides functions to sanitize and validate user inputs to prevent:
    - Cross-Site Scripting (XSS) attacks
    - Malicious HTML / script injection
    - Out-of-bounds numeric parameters (CGPA, attendance, skill scores)
    - Malformed URLs and platform handles

All user-facing inputs should pass through these functions
before being stored in the database or processed by ML models.
"""

import re
import html
from typing import Any, Optional

HTML_TAG_REGEX = re.compile(r"<[^>]+>", re.IGNORECASE)
SCRIPT_TAG_REGEX = re.compile(r"<\s*script[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL)


def strip_html_tags(value: str) -> str:
    """Strip script tags and general HTML tags from input text."""
    if not isinstance(value, str):
        return value
    cleaned = SCRIPT_TAG_REGEX.sub("", value)
    cleaned = HTML_TAG_REGEX.sub("", cleaned)
    return cleaned.strip()


def sanitize_string(value: str, strip_tags: bool = True) -> str:
    """
    Sanitize a string input by stripping HTML tags and escaping entities.

    Args:
        value: Raw string input from the user
        strip_tags: If True, strip HTML/script tags before escaping

    Returns:
        Sanitized string safe for storage and display
    """
    if not isinstance(value, str):
        return value
    text = strip_html_tags(value) if strip_tags else value.strip()
    return html.escape(text)


def sanitize_url(url: str) -> str:
    """
    Validate and sanitize a URL input.

    Args:
        url: Raw URL string

    Returns:
        Validated URL string

    Raises:
        ValueError: If URL format is invalid
    """
    if not url:
        return ""
    url = url.strip()
    url_pattern = re.compile(
        r"^https?://"
        r"(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|"
        r"localhost|"
        r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"
        r"(?::\d+)?"
        r"(?:/?|[/?]\S+)$",
        re.IGNORECASE,
    )
    if not url_pattern.match(url):
        raise ValueError(f"Invalid URL format: {url}")
    return url


def sanitize_username(username: str) -> str:
    """
    Validate and sanitize a platform username (GitHub/LeetCode).

    Only allows alphanumeric characters, hyphens, and underscores.

    Args:
        username: Raw username string

    Returns:
        Sanitized username

    Raises:
        ValueError: If username contains invalid characters
    """
    if not username:
        return ""
    username = username.strip()
    if not re.match(r"^[a-zA-Z0-9_-]+$", username):
        raise ValueError(f"Invalid username format: {username}")
    return username


def validate_numeric_bounds(
    value: Any,
    min_val: float,
    max_val: float,
    field_name: str = "Value",
) -> Optional[float]:
    """
    Validate that a numeric value lies within [min_val, max_val].

    Args:
        value: The value to validate (can be float, int, or numeric str)
        min_val: Minimum acceptable value
        max_val: Maximum acceptable value
        field_name: Name of field for error reporting

    Returns:
        Float value or None if value was None

    Raises:
        ValueError: If value cannot be parsed or is out of bounds
    """
    if value is None:
        return None
    try:
        fval = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} must be a valid number")
    if fval < min_val or fval > max_val:
        raise ValueError(f"{field_name} must be between {min_val} and {max_val}")
    return fval


def validate_integer_bounds(
    value: Any,
    min_val: int = 0,
    max_val: Optional[int] = None,
    field_name: str = "Value",
) -> Optional[int]:
    """
    Validate that an integer value lies within [min_val, max_val].

    Args:
        value: The value to validate
        min_val: Minimum acceptable value
        max_val: Optional maximum acceptable value
        field_name: Name of field for error reporting

    Returns:
        Integer value or None if value was None

    Raises:
        ValueError: If value cannot be parsed as int or is out of bounds
    """
    if value is None:
        return None
    try:
        ival = int(value)
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} must be a valid integer")
    if ival < min_val:
        raise ValueError(f"{field_name} must be greater than or equal to {min_val}")
    if max_val is not None and ival > max_val:
        raise ValueError(f"{field_name} must be less than or equal to {max_val}")
    return ival


def sanitize_cgpa(cgpa: Any) -> Optional[float]:
    """Validate cumulative GPA within standard 0.0 to 10.0 scale."""
    return validate_numeric_bounds(cgpa, 0.0, 10.0, "cgpa")


def sanitize_attendance(attendance: Any) -> Optional[float]:
    """Validate attendance percentage within standard 0.0 to 100.0 scale."""
    return validate_numeric_bounds(attendance, 0.0, 100.0, "attendance_pct")


def sanitize_skill_score(score: Any, skill_name: str = "skill_score") -> Optional[float]:
    """Validate skill proficiency score within 0.0 to 100.0 scale."""
    return validate_numeric_bounds(score, 0.0, 100.0, skill_name)
