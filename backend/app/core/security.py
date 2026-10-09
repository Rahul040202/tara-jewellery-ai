"""Security dependencies for protected endpoints."""

from fastapi import HTTPException, status


def require_admin_token(provided_token: str | None, expected_token: str | None) -> None:
    if not expected_token or provided_token != expected_token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
