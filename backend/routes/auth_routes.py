"""
Authentication API routes.

Handles user registration, login, logout, and token verification.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status

from backend.config import settings
from backend.auth.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.models.database import create_user, find_user_by_email
from backend.models.documents import create_user_document
from backend.schemas.api_schemas import (
    AuthResponse,
    LoginRequest,
    SignUpRequest,
    UserResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])

COOKIE_NAME = "access_token"
COOKIE_MAX_AGE = 86400


def set_auth_cookie(response: Response, token: str) -> None:
    """Set the HTTP-only authentication cookie."""
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        max_age=COOKIE_MAX_AGE,
        samesite="none" if settings.is_production else "lax",
        secure=settings.is_production,
    )


@router.post(
    "/signup",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
async def signup(request: SignUpRequest, response: Response):
    """Register a new user account."""

    try:
        existing = await find_user_by_email(request.email)

        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists",
            )

        hashed_pw = hash_password(request.password)

        user_doc = create_user_document(
            full_name=request.full_name,
            email=request.email,
            hashed_password=hashed_pw,
        )

        user_id = await create_user(user_doc)
        user_id = str(user_id)

        token = create_access_token(
            user_id=user_id,
            email=request.email,
        )

        set_auth_cookie(response, token)

        return AuthResponse(
            access_token=token,
            user=UserResponse(
                id=user_id,
                full_name=request.full_name,
                email=request.email,
                created_at=user_doc["created_at"],
            ),
        )

    except HTTPException:
        raise

    except Exception:
        logger.exception("Unexpected error during signup")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during signup",
        )


@router.post("/login", response_model=AuthResponse)
async def login(request: LoginRequest, response: Response):
    """Authenticate a user and return a token."""

    try:
        user = await find_user_by_email(request.email)

        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )

        hashed_password = user.get("hashed_password")

        if not hashed_password or not verify_password(
            request.password,
            hashed_password,
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )

        if not user.get("is_active", True):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is disabled",
            )

        user_id = str(user["_id"])
        email = user["email"]

        token = create_access_token(
            user_id=user_id,
            email=email,
        )

        set_auth_cookie(response, token)

        return AuthResponse(
            access_token=token,
            user=UserResponse(
                id=user_id,
                full_name=user["full_name"],
                email=email,
                created_at=user.get("created_at"),
            ),
        )

    except HTTPException:
        raise

    except Exception:
        logger.exception("Unexpected error during login")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during login",
        )


@router.post("/logout")
async def logout(response: Response):
    """Log out the current user by clearing the authentication cookie."""

    response.delete_cookie(
        key=COOKIE_NAME,
        httponly=True,
        samesite="none" if settings.is_production else "lax",
        secure=settings.is_production,
    )

    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: dict = Depends(get_current_user),
):
    """Get the current authenticated user's profile."""

    return UserResponse(
        id=str(current_user["_id"]),
        full_name=current_user["full_name"],
        email=current_user["email"],
        created_at=current_user.get("created_at"),
    )


@router.get("/verify")
async def verify_token(
    current_user: dict = Depends(get_current_user),
):
    """Verify the current authentication token."""

    return {
        "valid": True,
        "user_id": str(current_user["_id"]),
    }
