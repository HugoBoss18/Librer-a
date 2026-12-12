from allauth.mfa.models import Authenticator
from allauth.mfa.signals import (
    authenticator_added,
    authenticator_removed,
    authenticator_used,
)
from django.dispatch import receiver


STAFF_MFA_SESSION_KEY = "cuentas.staff_mfa_user_id"


@receiver(authenticator_added)
@receiver(authenticator_used)
def marcar_mfa_de_personal(request, user, authenticator, **_):
    if user.is_staff and authenticator.type == Authenticator.Type.TOTP:
        request.session[STAFF_MFA_SESSION_KEY] = str(user.pk)


@receiver(authenticator_removed)
def quitar_marca_mfa_de_personal(request, user, authenticator, **_):
    if user.is_staff and authenticator.type == Authenticator.Type.TOTP:
        request.session.pop(STAFF_MFA_SESSION_KEY, None)
