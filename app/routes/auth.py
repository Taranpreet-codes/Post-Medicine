import secrets
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.security import (
    SESSION_COOKIE_NAME,
    clear_session_cookie,
    decode_session_token,
    get_csrf_token,
    set_session_cookie,
    verify_csrf_token,
    verify_password,
)
from app.templating import templates

router = APIRouter(tags=["auth"])

ROLE_HOME = {
    "staff": "/staff",
    "doctor": "/doctor",
    "patient": "/patient",
}


@router.get("/", response_class=HTMLResponse)
def root(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        data = decode_session_token(token)
        if data:
            user = db.query(User).filter(User.id == data["uid"], User.is_active.is_(True)).first()
            if user and user.role in ROLE_HOME:
                return RedirectResponse(url=ROLE_HOME[user.role], status_code=status.HTTP_303_SEE_OTHER)
    return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(
        request,
        "login.html",
        {"csrf_token": get_csrf_token(request), "error": None},
    )


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    _: None = Depends(verify_csrf_token),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.username == username.strip(), User.is_active.is_(True)).first()
    if not user or not verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            request,
            "login.html",
            {"csrf_token": get_csrf_token(request), "error": "Invalid username or password."},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    target = ROLE_HOME.get(user.role, "/login")
    response = RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
    set_session_cookie(response, user.id, secrets.token_hex(32))
    return response


@router.post("/logout")
def logout_submit(_: None = Depends(verify_csrf_token)):
    response = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    clear_session_cookie(response)
    return response
