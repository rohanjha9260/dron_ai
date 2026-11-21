"""
Common Helper Functions

Shared utility functions used across multiple modules.
"""

from typing import Any, Optional
from flask import jsonify


def success_response(data: Any, status_code: int = 200):
    """Create a standardized success JSON response."""
    return jsonify({"status": "success", "data": data, "success": True}), status_code


def error_response(message: str, status_code: int = 400, details: Optional[Any] = None):
    """
    Create a standardized error JSON response adhering to the Dron-AI API contract.

    Returns:
        {
            "success": false,
            "error": {
                "code": <status_code>,
                "message": <message>,
                "details": <details>  (optional)
            }
        }
    """
    err_dict = {
        "code": status_code,
        "message": message,
    }
    if details is not None:
        err_dict["details"] = details

    return jsonify({
        "success": False,
        "error": err_dict,
    }), status_code


def standardized_error(status_code: int, message: str, details: Optional[Any] = None):
    """Alias for error_response for error handlers."""
    return error_response(message=message, status_code=status_code, details=details)


def validate_required_fields(data: dict, required_fields: list) -> list:
    """
    Check if all required fields are present in the data dict.

    Args:
        data: The input dictionary to validate
        required_fields: List of required field names

    Returns:
        List of missing field names (empty if all present)
    """
    if not data:
        return required_fields
    return [field for field in required_fields if field not in data or data[field] is None]
