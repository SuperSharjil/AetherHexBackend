"""Aether Hex — Profile API routes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.schemas import UserOut

router = APIRouter()


@router.get("/me", response_model=UserOut)
def my_profile(current_user: User = Depends(get_current_user)):
    """Get the authenticated user's profile."""
    return current_user


@router.get("/{user_id}", response_model=UserOut)
def get_profile(
    user_id: int,
    db: Session = Depends(get_db),
):
    """Get a user's public profile."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user
