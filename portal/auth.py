
from functools import wraps

from django.contrib.auth import login, logout, get_user_model
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode

from .models import PortalProfile

HOME = {
    "student": "student_dashboard",
    "registrar": "registrar_dashboard",
    "admin": "admin:index",
}


def role_for_user(user):
    if user.is_superuser or user.is_staff or user.groups.filter(name="Admin").exists():
        return "admin"
    if user.groups.filter(name__in=["Student", "Students"]).exists():
        return "student"
    if user.groups.filter(name__in=["Staff", "Registrar"]).exists():
        return "registrar"
    return None


class PortalUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user

        request.me = None

        if user.is_authenticated:
            profile = PortalProfile.objects.filter(user=user).first()
            role = profile.role if profile else role_for_user(user)
            if role:
                if profile is None:
                    profile = PortalProfile.objects.create(
                        user=user,
                        role=role,
                        name=user.get_full_name() or user.username,
                        school_id=user.username,
                        kind={"student": "Student", "registrar": "Staff", "admin": "Admin"}[role],
                        email=user.email,
                    )
                request.me = profile.as_dict()

        return self.get_response(request)


def sign_in(request, user):
    User = get_user_model()
    django_user = User.objects.get(pk=user["id"])
    login(request, django_user)


def sign_out(request):
    logout(request)


def home_for(user):
    return reverse(HOME[user["role"]])


def safe_next(request, user):
    nxt = request.POST.get("next") or request.GET.get("next") or ""

    prefix = "/student/" if user["role"] == "student" else "/registrar/"

    if nxt.startswith(prefix) and url_has_allowed_host_and_scheme(
        nxt, {request.get_host()}
    ):
        return nxt

    return home_for(user)


def role_required(role):
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.me:
                return redirect(
                    f"{reverse('login')}?{urlencode({'next': request.get_full_path()})}"
                )

            if request.me["role"] != role:
                from .views import error_403
                return error_403(request)

            return view(request, *args, **kwargs)

        return wrapper

    return deco


student_required = role_required("student")
registrar_required = role_required("registrar")


def login_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.me:
            return redirect(
                f"{reverse('login')}?{urlencode({'next': request.get_full_path()})}"
            )

        return view(request, *args, **kwargs)

    return wrapper
