from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication

# Paths a user with a pending password change is still allowed to reach.
PASSWORD_CHANGE_WHITELIST = {
    '/api/auth/me/',
    '/api/auth/change-password/',
    '/api/auth/logout/',
}


class PortalJWTAuthentication(JWTAuthentication):
    """JWT auth that blocks pending-password-change users everywhere else.

    Views that override ``authentication_classes`` are unaffected; this gate
    covers every view that relies on the project's default authentication.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, _ = result
        profile = getattr(user, 'profile', None)
        if (
            profile is not None
            and profile.must_change_password
            and request.path not in PASSWORD_CHANGE_WHITELIST
        ):
            raise PermissionDenied({
                'error': 'Password change required',
                'code': 'PASSWORD_CHANGE_REQUIRED',
            })
        return result
