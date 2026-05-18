"""
Standardised API response helpers.
All endpoints return: {"success": bool, "message": str, "data": any}
"""
from typing import Any


def success_response(data: Any = None, message: str = "Success") -> dict:
    return {"success": True, "message": message, "data": data}


def error_response(message: str = "Error", data: Any = None) -> dict:
    return {"success": False, "message": message, "data": data}
