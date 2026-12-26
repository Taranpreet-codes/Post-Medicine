import hashlib
import hmac
import secrets
from fastapi import Cookie, Depends, Form, HTTPException, Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User

SESSION_COOKIE_NAME = "pvb_session"
SESSION_MAX_AGE_SECONDS = 60 * 60 * 8  # 8 hours


def hash_password(password: str) -> str:
    """Hash a password using scrypt with a random 16-byte salt."""
    salt = secrets.token_hex(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1
    )
    return f"{salt}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash."""
    try:
        salt, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    derived = hashlib.scrypt(
        password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1
    )
    return hmac.compare_digest(derived.hex(), expected_hex)


def _serializer() -> URLSafeTimedSerializer:
    settings = get_settings()
    return URLSafeTimedSerializer(settings.secret_key, salt="pvb-session-v1")


def create_session_token(user_id: int, csrf_secret: str) -> str:
    """Create a signed session token containing user_id and per-session csrf_secret."""
    return _serializer().dumps({"uid": user_id, "csrf": csrf_secret})


def decode_session_token(token: str) -> dict | None:
    """Decode and validate a signed session token."""
    try:
        data = _serializer().loads(token, max_age=SESSION_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(data, dict) or "uid" not in data or "csrf" not in data:
        return None
    return data


def set_session_cookie(response: Response, user_id: int, csrf_secret: str) -> None:
    """Set HttpOnly, SameSite=Lax signed session cookie."""
    settings = get_settings()
    token = create_session_token(user_id, csrf_secret)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=settings.environment == "production",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, httponly=True, samesite="lax")


def get_csrf_token(request: Request) -> str:
    """Return the CSRF token for the current session or issue a login CSRF token."""
    session_cookie = request.cookies.get(SESSION_COOKIE_NAME)
    if session_cookie:
        data = decode_session_token(session_cookie)
        if data:
            return data["csrf"]
    # Pre-login fallback: deterministic HMAC of a fixed login context signed with secret_key
    settings = get_settings()
    return hmac.new(
        settings.secret_key.encode("utf-8"), b"pre-login-csrf", hashlib.sha256
    ).hexdigest()


def verify_csrf_token(request: Request, csrf_token: str = Form(...)) -> None:
    """Validate submitted CSRF token against the session's CSRF secret."""
    expected = get_csrf_token(request)
    if not csrf_token or not hmac.compare_digest(csrf_token, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )


def get_current_user(
    pvb_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> User:
    """Resolve authenticated active user from signed session cookie."""
    if not pvb_session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    data = decode_session_token(pvb_session)
    if not data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session.")
    user = db.query(User).filter(User.id == data["uid"], User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    return user


def require_role(*roles: str):
    """Dependency enforcing that the authenticated user has one of the allowed roles."""

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions.")
        return user

    return _checker
