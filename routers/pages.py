from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory="app/templates")


@router.get("/register")
def register_page(request: Request):
    return templates.TemplateResponse(request, "register.html")


@router.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html")


@router.get("/account")
def account_page(request: Request):
    return templates.TemplateResponse(request, "account.html")

@router.get("/forgot-password")
def forgot_page(request: Request):
    return templates.TemplateResponse(request, "forgot.html")


@router.get("/reset-password")
def reset_page(request: Request):
    return templates.TemplateResponse(request, "reset.html")