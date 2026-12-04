"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from .health import health
from analytics.decisions import ApplicationDecisionView
from analytics.disbursements import (
    ApplicationDisbursementView,
    DisbursementRetryView,
    PaymentWebhookView,
)
from analytics.audit import AuditLogView, DecisionReportView
from analytics.reporting import AnalyticsReportingView
from analytics.policy import PolicyView, ModelInfoView
from analytics.notifications import (
    NotificationView, MarkNotificationsReadView, UnreadNotificationCountView,
    MarkNotificationReadView, EmailNotificationPreferenceView,
)
from analytics.application_list import (
    ApplicationListView, ApplicationStatsView, SavedFilterView, ClaimApplicationView,
)
from analytics.memo_pdf import MemoPdfView
from analytics.application_detail import (
    ApplicationDetailView, ApplicationDocumentView, ApplicationNoteView, ApplicationScoreView,
)
from analytics.explanation_views import ExplanationView, LocalizedExplanationView, ExplanationAudioView
from analytics.job_views import JobDetailView
from analytics.consent_views import ConsentView
from analytics.policy_admin_views import (
    BankPolicyDetailView, BankPolicyView, PlatformPolicyDetailView, PlatformPolicyView,
)
from analytics.voice_views import VoiceApplicationExtractView, VoiceTranscribeView, VoiceApplicationExtractTextView
from analytics.owner_policy_views import OwnerVoiceTranscribeView
from analytics.officer_policy_views import PolicyAssistantView, ApplicationPolicyCheckView
from analytics.owner_policy_views import OwnerAssistantView
from analytics.info_request_views import (
    OwnerInfoRequestView, OwnerInfoRequestFulfillView, UnderwriterOpenRequestsView,
)

urlpatterns = [
    path('health', health),
    path('health/', health),
    path('admin/', admin.site.urls),
    path('api/documents/', include('documents.urls')),
    path('api/', include('authentication.urls')), # Points all 'api/' calls directly to your app
    path('api/analytics/', include('analytics.urls')),
    path('api/applications/<int:pk>/decision/', ApplicationDecisionView.as_view()),
    path('api/applications/<int:pk>/disburse/', ApplicationDisbursementView.as_view()),
    path('api/applications/<int:pk>/disburse/retry/', DisbursementRetryView.as_view()),
    path('api/webhooks/payments/', PaymentWebhookView.as_view()),
    path('api/audit-logs/', AuditLogView.as_view()),
    path('api/applications/<int:pk>/decision-report/', DecisionReportView.as_view()),
    path('api/analytics/reporting/', AnalyticsReportingView.as_view()),
    path('api/policy/', PolicyView.as_view()),
    path('api/model/info/', ModelInfoView.as_view()),
    path('api/notifications/', NotificationView.as_view()),
    path('api/notifications/unread-count/', UnreadNotificationCountView.as_view()),
    path('api/notifications/read-all/', MarkNotificationsReadView.as_view()),
    path('api/notifications/<int:pk>/read/', MarkNotificationReadView.as_view()),
    path('api/notifications/<int:pk>/', NotificationView.as_view()),
    path('api/profile/email-notifications/', EmailNotificationPreferenceView.as_view()),
    path('api/applications', ApplicationListView.as_view()),
    path('api/applications/', ApplicationListView.as_view()),
    path('api/applications/stats/', ApplicationStatsView.as_view()),
    path('api/saved-filters/', SavedFilterView.as_view()),
    path('api/applications/<int:pk>/claim/', ClaimApplicationView.as_view()),
    path('api/applications/<int:pk>/memo/pdf/', MemoPdfView.as_view()),
    path('api/applications/<int:pk>/', ApplicationDetailView.as_view()),
    path('api/applications/<int:pk>/score/', ApplicationScoreView.as_view()),
    path('api/applications/<int:pk>/documents/<int:document_id>/', ApplicationDocumentView.as_view()),
    path('api/applications/<int:pk>/notes/', ApplicationNoteView.as_view()),
    path('api/applications/<int:pk>/explanation', ExplanationView.as_view()),
    path('api/applications/<int:pk>/explanation/', ExplanationView.as_view()),
    path('api/applications/<int:pk>/explanation/localized', LocalizedExplanationView.as_view()),
    path('api/applications/<int:pk>/explanation/audio', ExplanationAudioView.as_view()),
    path('api/jobs/<int:pk>/', JobDetailView.as_view()),
    path('api/consent/', ConsentView.as_view()),
    path('api/bank/policies/', BankPolicyView.as_view()),
    path('api/bank/policies/<int:pk>/', BankPolicyDetailView.as_view()),
    path('api/platform/policies/', PlatformPolicyView.as_view()),
    path('api/platform/policies/<int:pk>/', PlatformPolicyDetailView.as_view()),
    path('api/voice/application/extract', VoiceApplicationExtractView.as_view()),
    path('api/voice/application/transcribe', VoiceTranscribeView.as_view()),
    path('api/voice/application/extract-text', VoiceApplicationExtractTextView.as_view()),
    path('api/owner/voice/transcribe', OwnerVoiceTranscribeView.as_view()),
    path('api/officer/policy-assistant', PolicyAssistantView.as_view()),
    path('api/officer/applications/<int:pk>/policy-check', ApplicationPolicyCheckView.as_view()),
    path('api/owner/assistant', OwnerAssistantView.as_view()),
    path('api/owner/info-requests/', OwnerInfoRequestView.as_view()),
    path('api/owner/info-requests/<int:pk>/fulfill/', OwnerInfoRequestFulfillView.as_view()),
    path('api/underwriter/info-requests/open/', UnderwriterOpenRequestsView.as_view()),
]
