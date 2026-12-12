from urllib.parse import urlsplit

from allauth.mfa.models import Authenticator
from allauth.mfa.utils import is_mfa_enabled
from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect
from django.urls import Resolver404, resolve, reverse

from .signals import STAFF_MFA_SESSION_KEY


URLS_PERMITIDAS_SIN_TOTP = {
    "account_confirm_email",
    "account_email",
    "account_email_verification_sent",
    "account_logout",
    "account_reauthenticate",
    "mfa_activate_totp",
    "mfa_reauthenticate",
}


class StaffMFAMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if not user.is_authenticated or not user.is_staff:
            return self.get_response(request)

        url_name = self._url_name(request.path_info)
        if self._is_static_or_media(request.path_info):
            return self.get_response(request)

        tiene_totp = is_mfa_enabled(user, [Authenticator.Type.TOTP])
        if not tiene_totp:
            if url_name in URLS_PERMITIDAS_SIN_TOTP:
                return self.get_response(request)
            return redirect("mfa_activate_totp")

        if url_name == "account_logout":
            return self.get_response(request)

        if request.session.get(STAFF_MFA_SESSION_KEY) != str(user.pk):
            next_url = request.get_full_path()
            logout(request)
            return redirect_to_login(
                next_url,
                login_url=reverse("account_login"),
            )

        return self.get_response(request)

    @staticmethod
    def _url_name(path):
        try:
            return resolve(path).url_name
        except Resolver404:
            return None

    @staticmethod
    def _is_static_or_media(path):
        for url in (settings.STATIC_URL, settings.MEDIA_URL):
            prefix = urlsplit(url).path
            if prefix:
                prefix = "/" + prefix.lstrip("/")
                if prefix != "/" and path.startswith(prefix):
                    return True
        return False
