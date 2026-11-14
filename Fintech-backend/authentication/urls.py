from django.urls import path
from .new_auth_views import (
    BankAdminLoginView,
    ChangePasswordView,
    LogoutView,
    MeView,
    OwnerGoogleLoginView,
    OwnerLoginView,
    OwnerSignupView,
    PlatformAdminLoginView,
    RefreshView,
    UnderwriterLoginView,
)
from .views import UserProfileView
from .portal_admin_views import (
    BankSettingsView,
    BankStaffDetailView,
    BankStaffListCreateView,
    BankStaffResendView,
    PlatformBankAdminDetailView,
    PlatformBankAdminListCreateView,
    PlatformBankAdminResendView,
    PlatformBankDetailView,
    PlatformBankListCreateView,
    PublicBankListView,
)


urlpatterns = [
    path('platform/banks/', PlatformBankListCreateView.as_view(), name='platform_banks'),
    path('platform/banks/<int:pk>/', PlatformBankDetailView.as_view(), name='platform_bank_detail'),
    path('platform/banks/<int:pk>/admins/', PlatformBankAdminListCreateView.as_view(), name='platform_bank_admins'),
    path('platform/admins/<int:pk>/', PlatformBankAdminDetailView.as_view(), name='platform_admin_detail'),
    path('platform/admins/<int:pk>/resend-credentials/', PlatformBankAdminResendView.as_view(), name='platform_admin_resend'),
    path('bank/staff/', BankStaffListCreateView.as_view(), name='bank_staff'),
    path('bank/settings/', BankSettingsView.as_view(), name='bank_settings'),
    path('bank/staff/<int:pk>/', BankStaffDetailView.as_view(), name='bank_staff_detail'),
    path('bank/staff/<int:pk>/resend-credentials/', BankStaffResendView.as_view(), name='bank_staff_resend'),
    path('banks/public/', PublicBankListView.as_view(), name='banks_public'),
    path('auth/owner/signup/', OwnerSignupView.as_view(), name='owner_signup'),
    path('auth/owner/login/', OwnerLoginView.as_view(), name='owner_login'),
    path('auth/underwriter/login/', UnderwriterLoginView.as_view(), name='underwriter_login'),
    path('auth/bank-admin/login/', BankAdminLoginView.as_view(), name='bank_admin_login'),
    path('auth/platform-admin/login/', PlatformAdminLoginView.as_view(), name='platform_admin_login'),
    path('auth/owner/google/', OwnerGoogleLoginView.as_view(), name='owner_google_login'),
    path('auth/refresh/', RefreshView.as_view(), name='auth_refresh'),
    path('auth/logout/', LogoutView.as_view(), name='auth_logout'),
    path('auth/me/', MeView.as_view(), name='auth_me'),
    path('auth/change-password/', ChangePasswordView.as_view(), name='auth_change_password'),
    path('user/profile/', UserProfileView.as_view(), name='user_profile'),
]